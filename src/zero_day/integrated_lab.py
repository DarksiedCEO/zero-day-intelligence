"""Two-phase, held synthetic integration of the sports and advertising labs.

This packet joins existing data-only receipts. It has no provider, source
custody, specialist qualification, or certification authority.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Literal, Self

from pydantic import ConfigDict, field_validator, model_validator

from zero_day.advertising_lab import SyntheticAdOutcomes, SyntheticAdSample
from zero_day.contracts import StrictModel
from zero_day.cross_domain_lab import (
    CrossDomainReceipt,
    TransferPlan,
    complete_transfer,
    freeze_transfer,
    plan_digest,
)
from zero_day.forecast_book import Digest
from zero_day.ledger import canonical
from zero_day.sports_series import (
    MAX_SERIES_ROUNDS,
    SportsSeriesReceipt,
    SyntheticRound,
    compare_synthetic_rounds,
)


class IntegratedLabDenied(ValueError):
    """Supplied synthetic rounds and target cannot form one held experiment."""


class _Contract(StrictModel):
    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)

    @field_validator("format_version", mode="before", check_fields=False)
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("synthetic integration version 1 required")
        return value


class IntegratedLabPlan(_Contract):
    """A frozen target, bound to the last source round, with no target labels."""

    format_version: Literal[1] = 1
    source_series: SportsSeriesReceipt
    transfer: TransferPlan
    transfer_sha256: Digest
    phase: Literal["FROZEN_BEFORE_TARGET_OUTCOMES"] = "FROZEN_BEFORE_TARGET_OUTCOMES"
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @model_validator(mode="after")
    def binds_source_and_target(self) -> Self:
        if self.source_series.round_count < 2:
            raise ValueError("at least one evaluated source round required")
        last = self.source_series.rounds[-1]
        if (
            self.source_series != compare_synthetic_rounds(self.source_series.rounds)
            or self.transfer.sports_sample != last.sample
            or self.transfer.sports_forecast != last.frozen
            or self.transfer.sports_results != last.results
            or self.transfer_sha256 != plan_digest(self.transfer)
        ):
            raise ValueError("integrated source and frozen target differ")
        return self


class IntegratedLabReceipt(_Contract):
    """A scored toy target whose only permissible disposition is no discovery."""

    format_version: Literal[1] = 1
    plan: IntegratedLabPlan
    plan_sha256: Digest
    target: CrossDomainReceipt
    disposition: Literal["NO_DISCOVERY"] = "NO_DISCOVERY"
    interpretation: Literal["SYNTHETIC_MECHANISM_CHECK_ONLY"] = (
        "SYNTHETIC_MECHANISM_CHECK_ONLY"
    )
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @model_validator(mode="after")
    def binds_frozen_plan(self) -> Self:
        if (
            self.plan_sha256 != integrated_plan_digest(self.plan)
            or self.target.plan_sha256 != self.plan.transfer_sha256
            or self.target.plan != self.plan.transfer
        ):
            raise ValueError("target result differs from integrated frozen plan")
        return self


def integrated_plan_digest(plan: IntegratedLabPlan) -> str:
    """Bind the entire synthetic source series and frozen target plan."""
    checked = IntegratedLabPlan.model_validate(plan)
    return hashlib.sha256(canonical({
        "domain": "zero-day.synthetic-integrated-lab-plan.v1",
        "plan": checked.model_dump(mode="json"),
    }).encode()).hexdigest()


def freeze_integrated(
    rounds: tuple[SyntheticRound, ...], target_sample: SyntheticAdSample
) -> IntegratedLabPlan:
    """Freeze the target without ever accepting its outcome labels."""
    if (
        type(rounds) is not tuple
        or not 2 <= len(rounds) <= MAX_SERIES_ROUNDS
        or type(target_sample) is not SyntheticAdSample
    ):
        raise IntegratedLabDenied("bounded typed synthetic integration inputs required")
    try:
        series = compare_synthetic_rounds(rounds)
        last = series.rounds[-1]
        transfer = freeze_transfer(
            last.sample, last.frozen, last.results, target_sample
        )
        return IntegratedLabPlan(
            source_series=series,
            transfer=transfer,
            transfer_sha256=plan_digest(transfer),
        )
    except (ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise IntegratedLabDenied("synthetic integrated plan unavailable") from exc


def complete_integrated(
    plan: IntegratedLabPlan, target_results: SyntheticAdOutcomes, *, now: datetime
) -> IntegratedLabReceipt:
    """Score the frozen target; always retain the no-discovery disposition."""
    if type(plan) is not IntegratedLabPlan or type(target_results) is not SyntheticAdOutcomes:
        raise IntegratedLabDenied("typed frozen plan and target outcomes required")
    try:
        checked = IntegratedLabPlan.model_validate(plan)
        target = complete_transfer(checked.transfer, target_results, now=now)
        return IntegratedLabReceipt(
            plan=checked, plan_sha256=integrated_plan_digest(checked), target=target
        )
    except (ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise IntegratedLabDenied("synthetic integrated completion unavailable") from exc
