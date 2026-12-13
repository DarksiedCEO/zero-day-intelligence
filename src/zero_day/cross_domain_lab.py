"""Closed synthetic calibration-offset experiment across two fixture domains.

The offset grid is a toy mechanism fixed in source code. A held result says
nothing about useful transfer between real sports and advertising tasks.
"""

from __future__ import annotations

import hashlib
import math
from datetime import datetime
from typing import Literal, Self

from pydantic import ConfigDict, field_validator, model_validator

from zero_day.advertising_lab import (
    AdvertisingLabReceipt,
    SyntheticAdOutcomes,
    SyntheticAdSample,
    compare_advertising,
    freeze_advertising,
)
from zero_day.contracts import StrictModel
from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    Digest,
    FrozenForecastBundle,
    OutcomeBundle,
    forecast_digest,
    outcome_digest,
)
from zero_day.ledger import canonical
from zero_day.sports import SportsForecastSample, SportsOutcomeSample, resolve_sports
from zero_day.temporal import instant_microseconds

GRID = (0.0, -0.2, 0.2)
CANDIDATE_ID = "synthetic_transfer_offset"


class CrossDomainDenied(ValueError):
    """The caller-supplied fixture cannot form a chronological experiment."""


class _Contract(StrictModel):
    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)


def _fit(
    sports_sample: SportsForecastSample,
    sports_forecast: FrozenForecastBundle,
    sports_results: SportsOutcomeSample,
    target_sample: SyntheticAdSample,
) -> tuple[OutcomeBundle, float, float, FrozenForecastBundle]:
    """Derive the frozen plan using only earlier synthetic sports labels."""
    try:
        if (
            type(sports_sample) is not SportsForecastSample
            or type(sports_forecast) is not FrozenForecastBundle
            or type(sports_results) is not SportsOutcomeSample
            or type(target_sample) is not SyntheticAdSample
        ):
            raise ValueError("typed synthetic inputs required")
        source = SportsForecastSample.model_validate(sports_sample)
        forecast = FrozenForecastBundle.model_validate(sports_forecast)
        results = SportsOutcomeSample.model_validate(sports_results)
        target = SyntheticAdSample.model_validate(target_sample)
        resolved = resolve_sports(
            source,
            forecast,
            results,
            now=max(result.resolved_at for result in results.outcomes),
        )
        latest_source = max(instant_microseconds(r.resolved_at) for r in resolved.outcomes)
        target_forecast_at = instant_microseconds(target.forecast_at)
        if (
            source.tenant_id != target.tenant_id
            or source.mission_id == target.mission_id
            or {case.case_id for case in source.cases}.intersection(
                case.case_id for case in target.cases
            )
            or latest_source >= target_forecast_at
        ):
            raise ValueError("synthetic domain scope or chronology differs")
        labels = {r.case_id: r.outcome for r in resolved.outcomes}
        baseline = forecast.baseline
        def brier(offset: float) -> float:
            return math.fsum(
                (min(1.0, max(0.0, p.probability + offset)) - labels[p.case_id]) ** 2
                for p in baseline
            ) / len(baseline)

        selected = min(GRID, key=lambda offset: (brier(offset), abs(offset), offset))
        selected_brier = brier(selected)
        candidate = CandidateForecast(
            candidate_id=CANDIDATE_ID,
            predictions=tuple(
                CaseProbability(
                    case_id=case.case_id,
                    probability=min(1.0, max(0.0, case.baseline_probability + selected)),
                )
                for case in target.cases
            ),
        )
        target_forecast = freeze_advertising(target, (candidate,))
        return resolved, selected, selected_brier, target_forecast
    except (ValueError, TypeError, OverflowError, RecursionError, KeyError) as exc:
        raise CrossDomainDenied("invalid synthetic cross-domain experiment") from exc


class TransferPlan(_Contract):
    sports_sample: SportsForecastSample
    sports_forecast: FrozenForecastBundle
    sports_results: SportsOutcomeSample
    target_sample: SyntheticAdSample
    target_forecast: FrozenForecastBundle
    sports_sample_sha256: Digest
    sports_forecast_sha256: Digest
    sports_outcomes_sha256: Digest
    target_sample_sha256: Digest
    target_forecast_sha256: Digest
    selected_offset: float
    source_fit_brier: float
    grid_version: Literal["synthetic-offset-grid-v1"] = "synthetic-offset-grid-v1"
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @field_validator("selected_offset", mode="before")
    @classmethod
    def exact_offset(cls, value: object) -> object:
        if type(value) is not float or value not in GRID:
            raise ValueError("fixed offset grid required")
        return value

    @model_validator(mode="after")
    def consistent_plan(self) -> Self:
        resolved, offset, fit_brier, frozen = _fit(
            self.sports_sample,
            self.sports_forecast,
            self.sports_results,
            self.target_sample,
        )
        if (
            self.sports_sample_sha256 != self.sports_sample.sha256()
            or self.sports_forecast_sha256 != forecast_digest(self.sports_forecast)
            or self.sports_outcomes_sha256 != outcome_digest(resolved)
            or self.target_sample_sha256 != self.target_sample.sha256()
            or self.target_forecast_sha256 != forecast_digest(frozen)
            or self.target_forecast != frozen
            or self.selected_offset != offset
            or self.source_fit_brier != fit_brier
        ):
            raise ValueError("synthetic transfer plan identity differs")
        return self


class CrossDomainReceipt(_Contract):
    plan: TransferPlan
    plan_sha256: Digest
    target: AdvertisingLabReceipt
    interpretation: Literal["EXPERIMENT_ONLY_NO_TRANSFER_CLAIM"] = (
        "EXPERIMENT_ONLY_NO_TRANSFER_CLAIM"
    )
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    certification: Literal["HELD"] = "HELD"

    @model_validator(mode="after")
    def binds_plan(self) -> Self:
        if (
            self.plan_sha256 != plan_digest(self.plan)
            or self.target.sample != self.plan.target_sample
            or self.target.forecast != self.plan.target_forecast
            or self.target.sample_sha256 != self.plan.target_sample_sha256
            or self.target.forecast_sha256 != self.plan.target_forecast_sha256
        ):
            raise ValueError("target result differs from frozen transfer plan")
        return self


def plan_digest(plan: TransferPlan) -> str:
    """Bind the complete synthetic fit, not only its target vector."""
    checked = TransferPlan.model_validate(plan)
    return hashlib.sha256(canonical({
        "domain": "zero-day.synthetic-cross-domain-plan.v1",
        "plan": checked.model_dump(mode="json"),
    }).encode()).hexdigest()


def freeze_transfer(
    sports_sample: SportsForecastSample,
    sports_forecast: FrozenForecastBundle,
    sports_results: SportsOutcomeSample,
    target_sample: SyntheticAdSample,
) -> TransferPlan:
    """Freeze the toy offset before any target outcome is supplied."""
    resolved, offset, fit_brier, target_forecast = _fit(
        sports_sample, sports_forecast, sports_results, target_sample
    )
    return TransferPlan(
        sports_sample=sports_sample,
        sports_forecast=sports_forecast,
        sports_results=sports_results,
        target_sample=target_sample,
        target_forecast=target_forecast,
        sports_sample_sha256=sports_sample.sha256(),
        sports_forecast_sha256=forecast_digest(sports_forecast),
        sports_outcomes_sha256=outcome_digest(resolved),
        target_sample_sha256=target_sample.sha256(),
        target_forecast_sha256=forecast_digest(target_forecast),
        selected_offset=offset,
        source_fit_brier=fit_brier,
    )


def complete_transfer(
    plan: TransferPlan,
    target_results: SyntheticAdOutcomes,
    *,
    now: datetime,
) -> CrossDomainReceipt:
    """Score the previously frozen target; never infer real-world transfer."""
    if type(plan) is not TransferPlan or type(target_results) is not SyntheticAdOutcomes:
        raise CrossDomainDenied("typed frozen plan and synthetic target outcomes required")
    try:
        checked = TransferPlan.model_validate(plan)
        target = compare_advertising(
            checked.target_sample, checked.target_forecast, target_results, now=now
        )
        return CrossDomainReceipt(plan=checked, plan_sha256=plan_digest(checked), target=target)
    except (ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise CrossDomainDenied("synthetic cross-domain completion unavailable") from exc
