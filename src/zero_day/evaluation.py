"""Deterministic scores for authority-owned, chronological binary holdouts.

This module makes no secrecy or predictive-skill claim. Public synthetic outcomes
are suitable for engineering checks only; they are not independent benchmarks.
"""

import math
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from zero_day.temporal import LosslessAwareDatetime, instant_microseconds

LOG_LOSS_EPSILON = 1e-15
MAX_EVALUATION_CASES = 4096


class EvaluationError(ValueError):
    """The sample cannot be scored without violating the evaluation contract."""


class _StrictFrozenModel(BaseModel):
    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        allow_inf_nan=False,
        revalidate_instances="always",
    )


class EvaluationCase(_StrictFrozenModel):
    """One frozen prediction and its subsequently resolved binary outcome."""

    case_id: str = Field(min_length=1, max_length=128)
    forecast_at: LosslessAwareDatetime
    resolved_at: LosslessAwareDatetime
    probability: float = Field(ge=0.0, le=1.0)
    baseline_probability: float = Field(ge=0.0, le=1.0)
    outcome: int = Field(ge=0, le=1)

    @field_validator("case_id")
    @classmethod
    def nonblank_identifier(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("case_id must not be blank")
        return value

    @field_validator("outcome", mode="before")
    @classmethod
    def exact_binary_integer(cls, value: object) -> object:
        if type(value) is not int or value not in (0, 1):
            raise ValueError("outcome must be an exact integer 0 or 1")
        return value


class EvaluationSummary(_StrictFrozenModel):
    """Aggregate scores; positive Brier improvement means lower candidate loss."""

    count: int = Field(ge=1)
    brier: float = Field(ge=0.0, le=1.0)
    baseline_brier: float = Field(ge=0.0, le=1.0)
    log_loss: float = Field(ge=0.0)
    baseline_log_loss: float = Field(ge=0.0)
    brier_improvement: float = Field(ge=-1.0, le=1.0)

    @model_validator(mode="after")
    def consistent_improvement(self) -> Self:
        if self.brier_improvement != self.baseline_brier - self.brier:
            raise ValueError("brier_improvement does not match the reported losses")
        return self


def _log_loss(probability: float, outcome: int) -> float:
    clipped = max(LOG_LOSS_EPSILON, min(1.0 - LOG_LOSS_EPSILON, probability))
    return -math.log(clipped) if outcome else -math.log1p(-clipped)


def _freeze_case_instant(value: object) -> datetime:
    """Remove caller-controlled timezone code before model revalidation.

    An unchecked model copy may carry a tzinfo whose methods raise or change
    between calls. Rebuild an exact datetime with a fixed offset so neither
    validation nor scoring invokes that object's methods again.
    """
    try:
        if type(value) is not datetime:
            raise ValueError
        offset = value.utcoffset()
        if not isinstance(offset, timedelta) or offset % timedelta(minutes=1):
            raise ValueError
        fixed = datetime(
            value.year,
            value.month,
            value.day,
            value.hour,
            value.minute,
            value.second,
            value.microsecond,
            tzinfo=timezone(offset),
        )
        instant_microseconds(fixed)
        return fixed
    except Exception:  # Untrusted tzinfo can raise arbitrary ordinary exceptions.
        raise EvaluationError("invalid evaluation case timestamp") from None


def evaluate(cases: Sequence[EvaluationCase], *, cutoff: datetime) -> EvaluationSummary:
    """Score a nonempty holdout with predictions frozen at or before ``cutoff``.

    Every outcome must resolve strictly after the cutoff. This enforces the
    timestamp contract, not the truthfulness of source timestamps or isolation
    of the process supplying them. Log loss clips to [1e-15, 1 - 1e-15].
    """
    try:
        if not isinstance(cutoff, datetime) or cutoff.utcoffset() is None:
            raise ValueError
        cutoff_instant = instant_microseconds(cutoff)
    except Exception:  # Caller-supplied tzinfo can raise any ordinary exception.
        raise EvaluationError("cutoff must be a timezone-aware datetime") from None
    if not isinstance(cases, Sequence) or isinstance(cases, (str, bytes, bytearray)):
        raise EvaluationError("cases must be a sequence of EvaluationCase entries")
    try:
        sample_size = len(cases)
    except Exception:  # A caller-controlled Sequence can raise from __len__.
        raise EvaluationError("invalid evaluation case sequence") from None
    if sample_size == 0:
        raise EvaluationError("cannot score an empty sample")
    if sample_size > MAX_EVALUATION_CASES:
        raise EvaluationError("evaluation sample exceeds the case limit")
    snapshot: list[EvaluationCase] = []
    identifiers: set[str] = set()
    try:
        iterator = iter(cases)
    except Exception:  # A caller-controlled Sequence can raise from __iter__.
        raise EvaluationError("invalid evaluation case sequence") from None
    while True:
        try:
            record = next(iterator)
        except StopIteration:
            break
        except Exception:  # A caller-controlled iterator can raise from __next__.
            raise EvaluationError("invalid evaluation case sequence") from None
        if len(snapshot) >= MAX_EVALUATION_CASES:
            raise EvaluationError("evaluation sample exceeds the case limit")
        if not isinstance(record, EvaluationCase):
            raise EvaluationError("each sample entry must be an EvaluationCase")
        # Revalidation also rejects instances changed with Pydantic's unchecked
        # model_copy/model_construct APIs before crossing this authority boundary.
        forecast_at = _freeze_case_instant(record.forecast_at)
        resolved_at = _freeze_case_instant(record.resolved_at)
        try:
            item = EvaluationCase.model_validate(
                {
                    "case_id": record.case_id,
                    "forecast_at": forecast_at,
                    "resolved_at": resolved_at,
                    "probability": record.probability,
                    "baseline_probability": record.baseline_probability,
                    "outcome": record.outcome,
                }
            )
        except Exception:  # Validation details can contain untrusted field values.
            raise EvaluationError("invalid evaluation case") from None
        if item.case_id in identifiers:
            raise EvaluationError("duplicate evaluation case")
        identifiers.add(item.case_id)
        if instant_microseconds(item.forecast_at) > cutoff_instant:
            raise EvaluationError("forecast timestamp is after the frozen cutoff")
        if instant_microseconds(item.resolved_at) <= cutoff_instant:
            raise EvaluationError("resolved outcome is not in the chronological holdout")
        snapshot.append(item)
    count = len(snapshot)
    if count != sample_size:
        raise EvaluationError("evaluation case sequence length changed")
    brier = math.fsum((item.probability - item.outcome) ** 2 for item in snapshot) / count
    baseline_brier = (
        math.fsum((item.baseline_probability - item.outcome) ** 2 for item in snapshot) / count
    )
    return EvaluationSummary(
        count=count,
        brier=brier,
        baseline_brier=baseline_brier,
        log_loss=math.fsum(_log_loss(item.probability, item.outcome) for item in snapshot) / count,
        baseline_log_loss=math.fsum(
            _log_loss(item.baseline_probability, item.outcome) for item in snapshot
        )
        / count,
        brier_improvement=baseline_brier - brier,
    )
