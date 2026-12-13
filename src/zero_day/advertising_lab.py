"""Closed synthetic advertising response calibration, without a lift claim.

All inputs are caller supplied laboratory fixtures. Hashes bind bytes and
typed contracts; they do not authenticate data custody or randomized exposure.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, field_validator, model_validator

from zero_day.contracts import Identifier, Probability, StrictModel
from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    Digest,
    FrozenForecastBundle,
    LaboratoryScoreReceipt,
    OutcomeBundle,
    ResolvedOutcome,
    forecast_digest,
    outcome_digest,
    score_frozen,
)
from zero_day.ledger import canonical
from zero_day.temporal import LosslessAwareDatetime, instant_microseconds

MAX_AD_CASES = 64
MAX_AD_CANDIDATES = 8


class AdvertisingLabDenied(ValueError):
    """The synthetic advertising input is inconsistent or out of order."""


class _Contract(StrictModel):
    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)


def _utc(value: datetime) -> datetime:
    try:
        if not isinstance(value, datetime) or value.utcoffset() is None:
            raise ValueError
        return value.astimezone(UTC)
    except Exception:
        raise ValueError("advertising timestamp must be representable in UTC") from None


class SyntheticAdCase(_Contract):
    case_id: Identifier
    exposure_at: LosslessAwareDatetime
    baseline_probability: Probability
    source_sha256: Digest

    @field_validator("exposure_at")
    @classmethod
    def canonical_exposure(cls, value: datetime) -> datetime:
        return _utc(value)


class SyntheticAdSample(_Contract):
    format_version: Literal[1] = 1
    tenant_id: Identifier
    mission_id: Identifier
    forecast_at: LosslessAwareDatetime
    cutoff: LosslessAwareDatetime
    cases: Annotated[tuple[SyntheticAdCase, ...], Field(min_length=1, max_length=MAX_AD_CASES)]
    synthetic: Literal[True] = True

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("synthetic advertising version 1 required")
        return value

    @field_validator("synthetic", mode="before")
    @classmethod
    def exact_synthetic(cls, value: object) -> object:
        if value is not True:
            raise ValueError("synthetic advertising sample required")
        return value

    @field_validator("forecast_at", "cutoff")
    @classmethod
    def canonical_instant(cls, value: datetime) -> datetime:
        return _utc(value)

    @model_validator(mode="after")
    def pre_exposure_forecast(self) -> Self:
        identifiers = tuple(case.case_id for case in self.cases)
        if identifiers != tuple(sorted(set(identifiers))):
            raise ValueError("unique sorted synthetic advertising cases required")
        forecast = instant_microseconds(self.forecast_at)
        cutoff = instant_microseconds(self.cutoff)
        if forecast > cutoff or any(
            instant_microseconds(case.exposure_at) <= cutoff for case in self.cases
        ):
            raise ValueError("forecast and cutoff must precede every exposure")
        return self

    def sha256(self) -> str:
        value = SyntheticAdSample.model_validate(self)
        return hashlib.sha256(canonical({
            "domain": "zero-day.synthetic-ad-response.v1",
            "sample": value.model_dump(mode="json"),
        }).encode()).hexdigest()


class SyntheticAdResult(_Contract):
    case_id: Identifier
    outcome: Annotated[int, Field(ge=0, le=1)]
    resolved_at: LosslessAwareDatetime

    @field_validator("outcome", mode="before")
    @classmethod
    def exact_binary(cls, value: object) -> object:
        if type(value) is not int or value not in (0, 1):
            raise ValueError("exact binary response required")
        return value

    @field_validator("resolved_at")
    @classmethod
    def canonical_resolution(cls, value: datetime) -> datetime:
        return _utc(value)


class SyntheticAdOutcomes(_Contract):
    format_version: Literal[1] = 1
    forecast_sha256: Digest
    outcomes: Annotated[
        tuple[SyntheticAdResult, ...], Field(min_length=1, max_length=MAX_AD_CASES)
    ]
    synthetic: Literal[True] = True

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("synthetic advertising result version 1 required")
        return value

    @field_validator("synthetic", mode="before")
    @classmethod
    def exact_synthetic(cls, value: object) -> object:
        if value is not True:
            raise ValueError("synthetic advertising results required")
        return value

    @model_validator(mode="after")
    def ordered(self) -> Self:
        identifiers = tuple(result.case_id for result in self.outcomes)
        if identifiers != tuple(sorted(set(identifiers))):
            raise ValueError("unique sorted synthetic advertising outcomes required")
        return self


class AdvertisingLabReceipt(_Contract):
    sample: SyntheticAdSample
    sample_sha256: Digest
    forecast_sha256: Digest
    outcomes_sha256: Digest
    forecast: FrozenForecastBundle
    outcomes: OutcomeBundle
    score: LaboratoryScoreReceipt
    interpretation: Literal["DESCRIPTIVE_CALIBRATION_ONLY"] = "DESCRIPTIVE_CALIBRATION_ONLY"
    causal_lift: Literal["NOT_ESTIMATED"] = "NOT_ESTIMATED"
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @model_validator(mode="after")
    def score_identity(self) -> Self:
        expected_results = SyntheticAdOutcomes(
            forecast_sha256=self.forecast_sha256,
            outcomes=tuple(
                SyntheticAdResult(
                    case_id=result.case_id,
                    outcome=result.outcome,
                    resolved_at=result.resolved_at,
                )
                for result in self.outcomes.outcomes
            ),
        )
        resolved_again = resolve_advertising(
            self.sample,
            self.forecast,
            expected_results,
            now=max(result.resolved_at for result in self.outcomes.outcomes),
        )
        if (self.sample.sha256() != self.sample_sha256
                or self.forecast.dataset_sha256 != self.sample_sha256
                or resolved_again != self.outcomes
                or forecast_digest(self.forecast) != self.forecast_sha256
                or outcome_digest(self.outcomes) != self.outcomes_sha256
                or score_frozen(self.forecast, self.outcomes) != self.score
                or self.score.forecast_sha256 != self.forecast_sha256
                or self.score.outcomes_sha256 != self.outcomes_sha256
                or self.score.baseline_name != "synthetic-ad-baseline-v1"):
            raise ValueError("advertising score identity differs")
        return self


def freeze_advertising(
    sample: SyntheticAdSample, candidates: tuple[CandidateForecast, ...]
) -> FrozenForecastBundle:
    """Freeze label-free candidate probabilities before claimed exposure."""
    if type(sample) is not SyntheticAdSample or type(candidates) is not tuple:
        raise AdvertisingLabDenied("typed synthetic forecast inputs required")
    try:
        checked = SyntheticAdSample.model_validate(sample)
        if not 1 <= len(candidates) <= MAX_AD_CANDIDATES or any(
            type(candidate) is not CandidateForecast for candidate in candidates
        ):
            raise ValueError("bounded typed candidate forecasts required")
        baseline = tuple(CaseProbability(
            case_id=case.case_id, probability=case.baseline_probability
        ) for case in checked.cases)
        return FrozenForecastBundle(
            tenant_id=checked.tenant_id, mission_id=checked.mission_id,
            forecast_at=checked.forecast_at, cutoff=checked.cutoff,
            dataset_sha256=checked.sha256(), baseline_name="synthetic-ad-baseline-v1",
            baseline=baseline, candidates=candidates,
        )
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise AdvertisingLabDenied("invalid synthetic advertising forecast") from None


def resolve_advertising(
    sample: SyntheticAdSample, forecast: FrozenForecastBundle,
    results: SyntheticAdOutcomes, *, now: datetime,
) -> OutcomeBundle:
    """Bind later binary responses to the exact frozen synthetic sample."""
    if (type(sample) is not SyntheticAdSample or type(forecast) is not FrozenForecastBundle
            or type(results) is not SyntheticAdOutcomes):
        raise AdvertisingLabDenied("typed synthetic advertising inputs required")
    try:
        checked = SyntheticAdSample.model_validate(sample)
        frozen = FrozenForecastBundle.model_validate(forecast)
        resolved = SyntheticAdOutcomes.model_validate(results)
        expected = freeze_advertising(checked, frozen.candidates)
        current = instant_microseconds(_utc(now))
        if (frozen.model_dump_json() != expected.model_dump_json()
                or resolved.forecast_sha256 != forecast_digest(frozen)
                or tuple(case.case_id for case in checked.cases)
                != tuple(result.case_id for result in resolved.outcomes)
                or any(
                    instant_microseconds(result.resolved_at)
                    <= instant_microseconds(case.exposure_at)
                    or instant_microseconds(result.resolved_at) > current
                    for case, result in zip(checked.cases, resolved.outcomes, strict=True)
                )):
            raise ValueError("results differ from frozen synthetic sample")
        return OutcomeBundle(
            tenant_id=checked.tenant_id, mission_id=checked.mission_id,
            forecast_sha256=resolved.forecast_sha256,
            outcomes=tuple(ResolvedOutcome(
                case_id=result.case_id, outcome=result.outcome, resolved_at=result.resolved_at
            ) for result in resolved.outcomes),
        )
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise AdvertisingLabDenied("invalid synthetic advertising resolution") from None


def compare_advertising(
    sample: SyntheticAdSample, forecast: FrozenForecastBundle,
    results: SyntheticAdOutcomes, *, now: datetime,
) -> AdvertisingLabReceipt:
    """Return held descriptive scores, never a treatment-effect estimate."""
    resolved = resolve_advertising(sample, forecast, results, now=now)
    try:
        score = score_frozen(forecast, resolved)
        return AdvertisingLabReceipt(
            sample=sample,
            sample_sha256=sample.sha256(), forecast_sha256=forecast_digest(forecast),
            outcomes_sha256=outcome_digest(resolved), forecast=forecast,
            outcomes=resolved, score=score,
        )
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise AdvertisingLabDenied("synthetic advertising comparison unavailable") from None
