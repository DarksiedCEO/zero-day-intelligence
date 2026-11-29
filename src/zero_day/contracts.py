"""Immutable cognitive inputs; these contracts convey data, never authority."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from zero_day.temporal import LosslessAwareDatetime

Identifier = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
Statement = Annotated[str, Field(min_length=1, max_length=4096)]
Probability = Annotated[float, Field(ge=0, le=1)]


class StrictModel(BaseModel):
    """Reject unknown fields, coercion, nonfinite numbers and ordinary mutation."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, allow_inf_nan=False)


class Mission(StrictModel):
    mission_id: Identifier
    tenant_id: Identifier
    cutoff: LosslessAwareDatetime
    max_steps: Annotated[int, Field(ge=1, le=32)] = 16
    max_candidates: Annotated[int, Field(ge=1, le=8)] = 8
    max_generations: Annotated[int, Field(ge=1, le=3)] = 3
    max_counterqueries: Annotated[int, Field(ge=0, le=3)] = 3


class Observation(StrictModel):
    observation_id: Identifier
    source_sha256: Annotated[str, Field(min_length=64, max_length=64, pattern=r"^[0-9a-fA-F]+$")]
    observed_at: LosslessAwareDatetime
    statement: Statement
    value: float
    baseline_probability: Probability


class Hypothesis(StrictModel):
    hypothesis_id: Identifier
    observation_ids: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=64)]
    statement: Statement
    probability: Probability

    @field_validator("observation_ids")
    @classmethod
    def unique_observations(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("observation references must be unique")
        return value


class EvidenceState(StrEnum):
    RAW = "RAW"
    PROVENANCE_RESOLVED = "PROVENANCE_RESOLVED"
    SOURCE_REPORTED = "SOURCE_REPORTED"
    SPAN_SUPPORTED = "SPAN_SUPPORTED"
    CORROBORATED = "CORROBORATED"
    COMPUTED = "COMPUTED"
    EXPERIMENTALLY_SUPPORTED = "EXPERIMENTALLY_SUPPORTED"
    REPLICATED = "REPLICATED"
    INFERRED = "INFERRED"
    HYPOTHESIS = "HYPOTHESIS"
    CREATIVE = "CREATIVE"
    CONTESTED = "CONTESTED"
    STALE = "STALE"
    RETRACTED = "RETRACTED"
    UNKNOWN = "UNKNOWN"
    REJECTED = "REJECTED"


class Outcome(StrEnum):
    UNKNOWN = "UNKNOWN"
    HELD = "HELD"
    FAILED = "FAILED"
    NO_DISCOVERY = "NO_DISCOVERY"
