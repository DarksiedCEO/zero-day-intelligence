"""Strict laboratory forecast freezing; hashes and role objects are not attestations."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationInfo,
    field_validator,
    model_validator,
)

from zero_day.contracts import Identifier, StrictModel
from zero_day.evaluation import EvaluationCase, EvaluationSummary, evaluate
from zero_day.ledger import canonical
from zero_day.temporal import instant_microseconds

MAX_CASES = 4096
MAX_CANDIDATES = 8
MAX_BUNDLE_BYTES = 4 * 1024 * 1024
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_JSON_DATETIME = TypeAdapter(AwareDatetime)


class ForecastBookDenied(ValueError):
    """The laboratory forecast operation lacks valid inputs or authority."""


class ForecastBookConflict(ForecastBookDenied):
    """A scoped identity already binds different immutable content."""


class ForecastBookMissing(ForecastBookDenied):
    """No forecast exists; other denials must never be treated as absence."""


class SubmissionAuthority:
    __slots__ = ()


class ResolutionAuthority:
    __slots__ = ()


class ScoringAuthority:
    __slots__ = ()


class _Contract(StrictModel):
    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)


class _Versioned(_Contract):
    format_version: Literal[2] = 2

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 2:
            raise ValueError("unsupported forecast format")
        return value


class CaseProbability(_Contract):
    case_id: Identifier
    probability: Annotated[float, Field(ge=0.0, le=1.0)]


def _ordered_unique(values: tuple[str, ...]) -> None:
    if values != tuple(sorted(set(values))):
        raise ValueError("case identifiers must be unique and sorted")


def _utc_timestamp(value: datetime) -> datetime:
    # Pydantic JSON offsets are minute-granular; historical/fixed offsets may
    # contain seconds. Normalize before serialization instead of losing them.
    try:
        if value.utcoffset() is None:
            raise ValueError
        return value.astimezone(UTC)
    except Exception:  # Caller-supplied tzinfo may raise any ordinary exception.
        raise ValueError("timestamp cannot be represented exactly in UTC") from None


def _canonical_timestamp_input(value: object, *, json_mode: bool) -> object:
    # Pydantic's datetime parser can include a tzinfo exception's text in its
    # ValidationError before an after-validator gets control.
    if isinstance(value, datetime):
        return _utc_timestamp(value)
    if json_mode and isinstance(value, str):
        return _utc_timestamp(_JSON_DATETIME.validate_json(json.dumps(value), strict=True))
    return value


class CandidateForecast(_Contract):
    candidate_id: Identifier
    predictions: Annotated[tuple[CaseProbability, ...], Field(min_length=1, max_length=MAX_CASES)]

    @model_validator(mode="after")
    def ordered_predictions(self) -> Self:
        _ordered_unique(tuple(p.case_id for p in self.predictions))
        return self


class FrozenForecastBundle(_Versioned):
    tenant_id: Identifier
    mission_id: Identifier
    cutoff: AwareDatetime
    forecast_at: AwareDatetime
    dataset_sha256: Digest
    baseline_name: Identifier
    baseline: Annotated[tuple[CaseProbability, ...], Field(min_length=1, max_length=MAX_CASES)]
    candidates: Annotated[
        tuple[CandidateForecast, ...], Field(min_length=1, max_length=MAX_CANDIDATES)
    ]

    @field_validator("cutoff", "forecast_at", mode="before")
    @classmethod
    def canonical_input_instants(cls, value: object, info: ValidationInfo) -> object:
        return _canonical_timestamp_input(value, json_mode=info.mode == "json")

    @field_validator("cutoff", "forecast_at")
    @classmethod
    def canonical_instants(cls, value: datetime) -> datetime:
        return _utc_timestamp(value)

    @model_validator(mode="after")
    def common_sample(self) -> Self:
        identifiers = tuple(p.case_id for p in self.baseline)
        _ordered_unique(identifiers)
        if len({c.candidate_id for c in self.candidates}) != len(self.candidates):
            raise ValueError("candidate identities must be unique")
        if any(tuple(p.case_id for p in c.predictions) != identifiers for c in self.candidates):
            raise ValueError("every candidate must cover the frozen baseline sample")
        if instant_microseconds(self.forecast_at) > instant_microseconds(self.cutoff):
            raise ValueError("forecasts must precede the cutoff")
        return self


class ResolvedOutcome(_Contract):
    case_id: Identifier
    outcome: Annotated[int, Field(ge=0, le=1)]
    resolved_at: AwareDatetime

    @field_validator("resolved_at", mode="before")
    @classmethod
    def canonical_resolution_input(cls, value: object, info: ValidationInfo) -> object:
        return _canonical_timestamp_input(value, json_mode=info.mode == "json")

    @field_validator("resolved_at")
    @classmethod
    def canonical_resolution_instant(cls, value: datetime) -> datetime:
        return _utc_timestamp(value)

    @field_validator("outcome", mode="before")
    @classmethod
    def exact_binary(cls, value: object) -> object:
        if type(value) is not int or value not in (0, 1):
            raise ValueError("exact binary integer required")
        return value


class OutcomeBundle(_Versioned):
    tenant_id: Identifier
    mission_id: Identifier
    forecast_sha256: Digest
    outcomes: Annotated[tuple[ResolvedOutcome, ...], Field(min_length=1, max_length=MAX_CASES)]

    @model_validator(mode="after")
    def ordered_outcomes(self) -> Self:
        _ordered_unique(tuple(p.case_id for p in self.outcomes))
        return self


class CandidateScore(_Contract):
    candidate_id: Identifier
    summary: EvaluationSummary


class LaboratoryScoreReceipt(_Versioned):
    tenant_id: Identifier
    mission_id: Identifier
    forecast_sha256: Digest
    outcomes_sha256: Digest
    baseline_name: Identifier
    scores: Annotated[tuple[CandidateScore, ...], Field(min_length=1, max_length=MAX_CANDIDATES)]
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"


def _freeze_snapshot(bundle: FrozenForecastBundle) -> FrozenForecastBundle:
    if not isinstance(bundle, FrozenForecastBundle):
        raise ForecastBookDenied("typed frozen forecast bundle required")
    try:
        value = FrozenForecastBundle.model_validate(bundle)
        if len(canonical(value.model_dump(mode="json")).encode()) > MAX_BUNDLE_BYTES:
            raise ValueError
        return value
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise ForecastBookDenied("invalid frozen forecast contract") from None


def _outcome_snapshot(bundle: OutcomeBundle) -> OutcomeBundle:
    if not isinstance(bundle, OutcomeBundle):
        raise ForecastBookDenied("typed outcome bundle required")
    try:
        value = OutcomeBundle.model_validate(bundle)
        if len(canonical(value.model_dump(mode="json")).encode()) > MAX_BUNDLE_BYTES:
            raise ValueError
        return value
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise ForecastBookDenied("invalid resolved outcome contract") from None


def _instant(now: datetime) -> int:
    try:
        if not isinstance(now, datetime) or now.utcoffset() is None:
            raise ValueError
        return instant_microseconds(now)
    except Exception:  # The controller clock can carry caller-supplied tzinfo.
        raise ForecastBookDenied("aware controller clock required") from None


def forecast_digest(bundle: FrozenForecastBundle) -> str:
    frozen = _freeze_snapshot(bundle)
    return hashlib.sha256(canonical(frozen.model_dump(mode="json")).encode()).hexdigest()


def outcome_digest(bundle: OutcomeBundle) -> str:
    outcomes = _outcome_snapshot(bundle)
    return hashlib.sha256(canonical(outcomes.model_dump(mode="json")).encode()).hexdigest()


def validate_freeze(bundle: FrozenForecastBundle, *, now: datetime) -> None:
    frozen = _freeze_snapshot(bundle)
    if (
        not instant_microseconds(frozen.forecast_at)
        <= _instant(now)
        <= instant_microseconds(frozen.cutoff)
    ):
        raise ForecastBookDenied("forecast submission outside its frozen window")


def _matched(
    frozen: FrozenForecastBundle, outcomes: OutcomeBundle
) -> tuple[FrozenForecastBundle, OutcomeBundle]:
    forecast = _freeze_snapshot(frozen)
    resolved = _outcome_snapshot(outcomes)
    if (
        (forecast.tenant_id, forecast.mission_id) != (resolved.tenant_id, resolved.mission_id)
        or resolved.forecast_sha256 != forecast_digest(forecast)
        or tuple(p.case_id for p in forecast.baseline)
        != tuple(p.case_id for p in resolved.outcomes)
        or any(
            instant_microseconds(p.resolved_at) <= instant_microseconds(forecast.cutoff)
            for p in resolved.outcomes
        )
    ):
        raise ForecastBookDenied("resolved outcomes do not match the frozen holdout")
    return forecast, resolved


def validate_resolution(
    frozen: FrozenForecastBundle, outcomes: OutcomeBundle, *, now: datetime
) -> None:
    forecast, resolved = _matched(frozen, outcomes)
    clock = _instant(now)
    if clock <= instant_microseconds(forecast.cutoff) or any(
        instant_microseconds(p.resolved_at) > clock for p in resolved.outcomes
    ):
        raise ForecastBookDenied("outcomes are not yet resolved at the controller clock")


def score_frozen(frozen: FrozenForecastBundle, outcomes: OutcomeBundle) -> LaboratoryScoreReceipt:
    forecast, resolved = _matched(frozen, outcomes)
    scores = []
    for candidate in forecast.candidates:
        cases = tuple(
            EvaluationCase(
                case_id=baseline.case_id,
                forecast_at=forecast.forecast_at,
                resolved_at=outcome.resolved_at,
                probability=prediction.probability,
                baseline_probability=baseline.probability,
                outcome=outcome.outcome,
            )
            for baseline, prediction, outcome in zip(
                forecast.baseline, candidate.predictions, resolved.outcomes, strict=True
            )
        )
        scores.append(
            CandidateScore(
                candidate_id=candidate.candidate_id, summary=evaluate(cases, cutoff=forecast.cutoff)
            )
        )
    return LaboratoryScoreReceipt(
        tenant_id=forecast.tenant_id,
        mission_id=forecast.mission_id,
        forecast_sha256=forecast_digest(forecast),
        outcomes_sha256=outcome_digest(resolved),
        baseline_name=forecast.baseline_name,
        scores=tuple(scores),
    )
