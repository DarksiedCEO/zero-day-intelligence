"""Public synthetic sports forecast intake; no data-rights or skill authority."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, ValidationError, field_validator, model_validator

from zero_day.contracts import Identifier, Probability, StrictModel
from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    Digest,
    FrozenForecastBundle,
    OutcomeBundle,
    ResolvedOutcome,
    forecast_digest,
)
from zero_day.ledger import canonical
from zero_day.temporal import LosslessAwareDatetime, instant_microseconds

MAX_SPORTS_CASES = 64  # Matches the currently owned source-manifest limit.
MAX_SPORTS_SOURCE_BYTES = 16_384
MAX_SPORTS_SOURCE_TOTAL_BYTES = 1_048_576


class SportsIntakeDenied(ValueError):
    """A synthetic sports sample violates identity, chronology or scope."""


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise SportsIntakeDenied("duplicate sports source JSON key")
        value[key] = item
    return value


def _reject_constant(_: str) -> object:
    raise SportsIntakeDenied("nonfinite sports source value")


def _utc(value: datetime) -> datetime:
    try:
        if not isinstance(value, datetime) or value.utcoffset() is None:
            raise ValueError
        return value.astimezone(UTC)
    except Exception:  # Caller-supplied tzinfo may raise any ordinary exception.
        raise ValueError("sports timestamp cannot be represented in UTC") from None


class _Contract(StrictModel):
    model_config = ConfigDict(revalidate_instances="always")


class SportsForecastCase(_Contract):
    case_id: Identifier
    event_start: LosslessAwareDatetime
    quote_at: LosslessAwareDatetime
    baseline_probability: Probability
    source_sha256: Digest

    @field_validator("event_start", "quote_at")
    @classmethod
    def canonical_instants(cls, value: datetime) -> datetime:
        return _utc(value)

    @model_validator(mode="after")
    def quote_precedes_event(self) -> Self:
        if instant_microseconds(self.quote_at) >= instant_microseconds(self.event_start):
            raise ValueError("baseline quote must precede the event")
        return self


class SportsForecastSample(_Contract):
    format_version: Literal[1] = 1
    tenant_id: Identifier
    mission_id: Identifier
    cutoff: LosslessAwareDatetime
    forecast_at: LosslessAwareDatetime
    cases: Annotated[
        tuple[SportsForecastCase, ...], Field(min_length=1, max_length=MAX_SPORTS_CASES)
    ]
    synthetic: Literal[True] = True
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"

    @field_validator("cutoff", "forecast_at")
    @classmethod
    def canonical_instants(cls, value: datetime) -> datetime:
        return _utc(value)

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("sports intake version 1 required")
        return value

    @field_validator("synthetic", mode="before")
    @classmethod
    def exact_synthetic(cls, value: object) -> object:
        if value is not True:
            raise ValueError("public synthetic sample required")
        return value

    @model_validator(mode="after")
    def frozen_chronology(self) -> Self:
        ids = tuple(case.case_id for case in self.cases)
        if ids != tuple(sorted(set(ids))):
            raise ValueError("unique sorted sports cases required")
        forecast = instant_microseconds(self.forecast_at)
        cutoff = instant_microseconds(self.cutoff)
        if forecast > cutoff or any(
            instant_microseconds(case.quote_at) > forecast
            or instant_microseconds(case.event_start) <= cutoff
            for case in self.cases
        ):
            raise ValueError("sports quote, forecast, cutoff or event time is out of order")
        return self

    def sha256(self) -> str:
        value = SportsForecastSample.model_validate(self)
        content = {"domain": "zero-day.synthetic-sports-forecast.v1",
                   "sample": value.model_dump(mode="json")}
        return hashlib.sha256(canonical(content).encode()).hexdigest()


def parse_synthetic_sports_case(raw: bytes) -> SportsForecastCase:
    """Parse one closed synthetic case and bind its exact source bytes.

    This is a local byte parser, not an owner-issued evidence reference.
    """
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_SPORTS_SOURCE_BYTES:
        raise SportsIntakeDenied("bounded exact sports source bytes required")
    fields = {"format_version", "synthetic", "case_id", "event_start", "quote_at",
              "baseline_probability"}
    try:
        parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                            parse_constant=_reject_constant)
        if (type(parsed) is not dict or set(parsed) != fields
                or type(parsed["format_version"]) is not int
                or parsed["format_version"] != 1 or parsed["synthetic"] is not True):
            raise SportsIntakeDenied("closed public synthetic sports source required")
        return SportsForecastCase.model_validate_json(json.dumps({
            "case_id": parsed["case_id"], "event_start": parsed["event_start"],
            "quote_at": parsed["quote_at"],
            "baseline_probability": parsed["baseline_probability"],
            "source_sha256": hashlib.sha256(raw).hexdigest(),
        }, allow_nan=False))
    except (UnicodeError, ValueError, TypeError, RecursionError, OverflowError,
            ValidationError) as exc:
        raise SportsIntakeDenied("invalid public synthetic sports source") from exc


def sports_sample_from_sources(
    sources: tuple[bytes, ...], *, tenant_id: str, mission_id: str,
    cutoff: datetime, forecast_at: datetime,
) -> SportsForecastSample:
    """Parse closed public synthetic case bytes and hash each exact source.

    This binds bytes to a laboratory sample. It cannot authenticate the
    producer, data rights, collection time or an independent holdout.
    """
    if type(sources) is not tuple or not 1 <= len(sources) <= MAX_SPORTS_CASES:
        raise SportsIntakeDenied("one to 64 exact synthetic sources required")
    total = 0
    cases = []
    for raw in sources:
        if type(raw) is not bytes:
            raise SportsIntakeDenied("bounded exact sports source bytes required")
        total += len(raw)
        if total > MAX_SPORTS_SOURCE_TOTAL_BYTES:
            raise SportsIntakeDenied("synthetic sports source total exceeds capacity")
        cases.append(parse_synthetic_sports_case(raw))
    try:
        return SportsForecastSample(
            tenant_id=tenant_id, mission_id=mission_id, cutoff=cutoff,
            forecast_at=forecast_at, cases=tuple(cases),
        )
    except (ValueError, TypeError, ValidationError) as exc:
        raise SportsIntakeDenied("invalid synthetic sports sample") from exc


class SportsResolvedCase(_Contract):
    case_id: Identifier
    outcome: Annotated[int, Field(ge=0, le=1)]
    resolved_at: LosslessAwareDatetime

    @field_validator("resolved_at")
    @classmethod
    def canonical_instant(cls, value: datetime) -> datetime:
        return _utc(value)

    @field_validator("outcome", mode="before")
    @classmethod
    def exact_binary(cls, value: object) -> object:
        if type(value) is not int or value not in (0, 1):
            raise ValueError("exact binary result required")
        return value


class SportsOutcomeSample(_Contract):
    format_version: Literal[1] = 1
    forecast_sha256: Digest
    outcomes: Annotated[
        tuple[SportsResolvedCase, ...], Field(min_length=1, max_length=MAX_SPORTS_CASES)
    ]
    synthetic: Literal[True] = True

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("sports outcome version 1 required")
        return value

    @field_validator("synthetic", mode="before")
    @classmethod
    def exact_synthetic(cls, value: object) -> object:
        if value is not True:
            raise ValueError("public synthetic outcomes required")
        return value

    @model_validator(mode="after")
    def ordered(self) -> Self:
        ids = tuple(item.case_id for item in self.outcomes)
        if ids != tuple(sorted(set(ids))):
            raise ValueError("unique sorted sports outcomes required")
        return self


def freeze_sports(
    sample: SportsForecastSample, candidates: tuple[CandidateForecast, ...]
) -> FrozenForecastBundle:
    """Create an unqualified local forecast from label-free synthetic inputs."""
    if type(sample) is not SportsForecastSample or type(candidates) is not tuple:
        raise SportsIntakeDenied("typed synthetic forecast inputs required")
    sample = SportsForecastSample.model_validate(sample)
    if not 1 <= len(candidates) <= 8 or any(type(c) is not CandidateForecast for c in candidates):
        raise SportsIntakeDenied("one to eight typed candidate forecasts required")
    baseline = tuple(CaseProbability(case_id=c.case_id, probability=c.baseline_probability)
                     for c in sample.cases)
    return FrozenForecastBundle(
        tenant_id=sample.tenant_id, mission_id=sample.mission_id,
        cutoff=sample.cutoff, forecast_at=sample.forecast_at,
        dataset_sha256=sample.sha256(), baseline_name="synthetic-cutoff-quote",
        baseline=baseline, candidates=candidates,
    )


def resolve_sports(
    sample: SportsForecastSample, forecast: FrozenForecastBundle,
    results: SportsOutcomeSample, *, now: datetime,
) -> OutcomeBundle:
    """Bind later synthetic outcomes to the exact frozen sample and event times."""
    if (type(sample) is not SportsForecastSample
            or type(forecast) is not FrozenForecastBundle
            or type(results) is not SportsOutcomeSample):
        raise SportsIntakeDenied("typed synthetic forecast and outcomes required")
    sample = SportsForecastSample.model_validate(sample)
    forecast = FrozenForecastBundle.model_validate(forecast)
    results = SportsOutcomeSample.model_validate(results)
    expected = freeze_sports(sample, forecast.candidates)
    current = instant_microseconds(_utc(now))
    if (forecast.tenant_id != sample.tenant_id
            or forecast.mission_id != sample.mission_id
            or forecast.model_dump_json() != expected.model_dump_json()
            or results.forecast_sha256 != forecast_digest(forecast)
            or tuple(c.case_id for c in sample.cases)
            != tuple(c.case_id for c in results.outcomes)
            or any(instant_microseconds(r.resolved_at) <= instant_microseconds(c.event_start)
                   or instant_microseconds(r.resolved_at) > current
                   for c, r in zip(sample.cases, results.outcomes, strict=True))):
        raise SportsIntakeDenied("outcomes differ from frozen synthetic sports sample")
    return OutcomeBundle(
        tenant_id=sample.tenant_id, mission_id=sample.mission_id,
        forecast_sha256=results.forecast_sha256,
        outcomes=tuple(ResolvedOutcome(case_id=r.case_id, outcome=r.outcome,
                                       resolved_at=r.resolved_at) for r in results.outcomes),
    )
