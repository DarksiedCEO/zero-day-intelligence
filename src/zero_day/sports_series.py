"""Bounded, public-synthetic chronological sports comparator.

The first resolved round supplies history. Later rounds are scored against a
predeclared Laplace-smoothed constant baseline, using only earlier labels.
Nothing here establishes data custody, predictive skill, or certification.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, model_validator

from zero_day.contracts import Identifier, StrictModel
from zero_day.evaluation import EvaluationCase, evaluate
from zero_day.forecast_book import (
    CandidateScore,
    FrozenForecastBundle,
    OutcomeBundle,
    forecast_digest,
    outcome_digest,
)
from zero_day.sports import SportsForecastSample, SportsOutcomeSample, resolve_sports
from zero_day.temporal import instant_microseconds

MAX_SERIES_ROUNDS = 32
MAX_SERIES_CASES = 4096


class SportsSeriesDenied(ValueError):
    """Synthetic rounds cannot form a leakage-free chronological comparison."""


class _Contract(StrictModel):
    model_config = ConfigDict(revalidate_instances="always")


class SyntheticRound(_Contract):
    sample: SportsForecastSample
    frozen: FrozenForecastBundle
    results: SportsOutcomeSample


class SeriesRoundScore(_Contract):
    mission_id: Identifier
    forecast_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    outcomes_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    historical_case_count: int = Field(ge=1, le=MAX_SERIES_CASES)
    climatology_probability: float = Field(ge=0.0, le=1.0)
    scores: Annotated[tuple[CandidateScore, ...], Field(min_length=1, max_length=8)]


class SeriesRoundInput(_Contract):
    mission_id: Identifier
    forecast_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    outcomes_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class SportsSeriesReceipt(_Contract):
    baseline_name: Literal["synthetic-prior-laplace-climatology-v1"] = (
        "synthetic-prior-laplace-climatology-v1"
    )
    round_count: int = Field(ge=1, le=MAX_SERIES_ROUNDS)
    rounds: Annotated[
        tuple[SyntheticRound, ...], Field(min_length=1, max_length=MAX_SERIES_ROUNDS)
    ]
    inputs: Annotated[
        tuple[SeriesRoundInput, ...], Field(min_length=1, max_length=MAX_SERIES_ROUNDS)
    ]
    evaluated: tuple[SeriesRoundScore, ...]
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @model_validator(mode="after")
    def consistent_rounds(self) -> Self:
        if (
            len(self.inputs) != self.round_count
            or len(self.rounds) != self.round_count
            or len(self.evaluated) != self.round_count - 1
            or len({item.mission_id for item in self.inputs}) != self.round_count
        ):
            raise ValueError("series receipt round inventory differs")
        for source, scored in zip(self.inputs[1:], self.evaluated, strict=True):
            if (
                source.mission_id != scored.mission_id
                or source.forecast_sha256 != scored.forecast_sha256
                or source.outcomes_sha256 != scored.outcomes_sha256
            ):
                raise ValueError("series receipt scored identity differs")
        expected_inputs, expected_scores = _calculate(self.rounds)
        if self.inputs != expected_inputs or self.evaluated != expected_scores:
            raise ValueError("series receipt scores differ from supplied rounds")
        return self


def _calculate(
    rounds: tuple[SyntheticRound, ...],
) -> tuple[tuple[SeriesRoundInput, ...], tuple[SeriesRoundScore, ...]]:
    """Calculate identities and scores without constructing a receipt.

    The fixed baseline is (prior positive outcomes + 1) / (prior case count + 2).
    All rounds must already be resolved, even the first history-only round.
    This is an offline laboratory comparison and never a skill determination.
    """
    if type(rounds) is not tuple or not 1 <= len(rounds) <= MAX_SERIES_ROUNDS:
        raise SportsSeriesDenied("one to 32 exact synthetic rounds required")
    history_count = 0
    history_positive = 0
    prior_cutoff: int | None = None
    prior_latest_resolution: int | None = None
    tenant_id: str | None = None
    seen_cases: set[str] = set()
    seen_missions: set[str] = set()
    evaluated: list[SeriesRoundScore] = []
    inputs: list[SeriesRoundInput] = []
    for supplied in rounds:
        if type(supplied) is not SyntheticRound:
            raise SportsSeriesDenied("typed synthetic round required")
        try:
            item = SyntheticRound.model_validate(supplied)
            sample, frozen = item.sample, item.frozen
            cutoff = instant_microseconds(sample.cutoff)
            forecast_at = instant_microseconds(sample.forecast_at)
            case_ids = {case.case_id for case in sample.cases}
            if (tenant_id is not None and sample.tenant_id != tenant_id
                    or sample.mission_id in seen_missions
                    or seen_cases.intersection(case_ids)
                    or prior_cutoff is not None and cutoff <= prior_cutoff
                    or prior_latest_resolution is not None
                    and prior_latest_resolution >= forecast_at
                    or history_count + len(case_ids) > MAX_SERIES_CASES):
                raise SportsSeriesDenied("series identity, capacity or chronology violated")
            now: datetime = max(r.resolved_at for r in item.results.outcomes)
            resolved: OutcomeBundle = resolve_sports(sample, frozen, item.results, now=now)
            input_identity = SeriesRoundInput(
                mission_id=sample.mission_id,
                forecast_sha256=forecast_digest(frozen),
                outcomes_sha256=outcome_digest(resolved),
            )
            inputs.append(input_identity)
            if history_count:
                # Construct before examining this round's labels. The constant
                # rule and its smoothing parameters are fixed by this module.
                climatology = (history_positive + 1) / (history_count + 2)
                scores: list[CandidateScore] = []
                outcomes_by_id = {result.case_id: result for result in resolved.outcomes}
                for candidate in frozen.candidates:
                    if {p.case_id for p in candidate.predictions} != set(outcomes_by_id):
                        raise SportsSeriesDenied("candidate and outcome case sets differ")
                    cases = tuple(
                        EvaluationCase(
                            case_id=prediction.case_id,
                            forecast_at=frozen.forecast_at,
                            resolved_at=outcomes_by_id[prediction.case_id].resolved_at,
                            probability=prediction.probability,
                            baseline_probability=climatology,
                            outcome=outcomes_by_id[prediction.case_id].outcome,
                        )
                        for prediction in candidate.predictions
                    )
                    scores.append(CandidateScore(
                        candidate_id=candidate.candidate_id,
                        summary=evaluate(cases, cutoff=frozen.cutoff),
                    ))
                evaluated.append(SeriesRoundScore(
                    mission_id=sample.mission_id,
                    forecast_sha256=input_identity.forecast_sha256,
                    outcomes_sha256=input_identity.outcomes_sha256,
                    historical_case_count=history_count,
                    climatology_probability=climatology,
                    scores=tuple(scores),
                ))
            history_count += len(case_ids)
            history_positive += sum(result.outcome for result in resolved.outcomes)
            prior_latest_resolution = max(
                instant_microseconds(result.resolved_at) for result in resolved.outcomes
            )
            prior_cutoff = cutoff
            tenant_id = sample.tenant_id
            seen_cases.update(case_ids)
            seen_missions.add(sample.mission_id)
        except SportsSeriesDenied:
            raise
        except (ValueError, TypeError, OverflowError, RecursionError) as exc:
            raise SportsSeriesDenied("invalid synthetic series round") from exc
    return tuple(inputs), tuple(evaluated)


def compare_synthetic_rounds(rounds: tuple[SyntheticRound, ...]) -> SportsSeriesReceipt:
    """Score later rounds using only labels resolved before their forecasts."""
    inputs, evaluated = _calculate(rounds)
    return SportsSeriesReceipt(
        round_count=len(rounds), rounds=rounds, inputs=inputs, evaluated=evaluated
    )
