"""The offline integration packet must preserve freeze order and held meaning."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from zero_day.advertising_lab import (
    SyntheticAdCase,
    SyntheticAdOutcomes,
    SyntheticAdResult,
    SyntheticAdSample,
)
from zero_day.forecast_book import CandidateForecast, CaseProbability, forecast_digest
from zero_day.integrated_lab import (
    IntegratedLabDenied,
    IntegratedLabPlan,
    IntegratedLabReceipt,
    complete_integrated,
    freeze_integrated,
)
from zero_day.sports import (
    SportsForecastCase,
    SportsForecastSample,
    SportsOutcomeSample,
    SportsResolvedCase,
    freeze_sports,
)
from zero_day.sports_series import SyntheticRound

START = datetime(2026, 12, 1, tzinfo=UTC)


def source_round(index: int, label: int, *, source_hash: str | None = None) -> SyntheticRound:
    forecast_at = START + timedelta(hours=index * 10)
    case_id = f"s{index}"
    sample = SportsForecastSample(
        tenant_id="integration_lab", mission_id=f"sports_{index}",
        forecast_at=forecast_at, cutoff=forecast_at + timedelta(hours=1),
        cases=(SportsForecastCase(
            case_id=case_id, quote_at=forecast_at - timedelta(hours=1),
            event_start=forecast_at + timedelta(hours=2),
            baseline_probability=0.4,
            source_sha256=source_hash or f"{index + 1:064x}",
        ),),
    )
    forecast = freeze_sports(sample, (CandidateForecast(
        candidate_id="fixed_candidate",
        predictions=(CaseProbability(case_id=case_id, probability=0.5),),
    ),))
    results = SportsOutcomeSample(
        forecast_sha256=forecast_digest(forecast),
        outcomes=(SportsResolvedCase(
            case_id=case_id, outcome=label,
            resolved_at=forecast_at + timedelta(hours=3),
        ),),
    )
    return SyntheticRound(sample=sample, frozen=forecast, results=results)


def target_sample(*, tenant_id: str = "integration_lab", forecast_hour: int = 15):
    return SyntheticAdSample(
        tenant_id=tenant_id, mission_id="target_ad",
        forecast_at=START + timedelta(hours=forecast_hour),
        cutoff=START + timedelta(hours=16),
        cases=(SyntheticAdCase(
            case_id="ad1", exposure_at=START + timedelta(hours=17),
            baseline_probability=0.4, source_sha256="f" * 64,
        ),),
    )


def target_results(plan: IntegratedLabPlan, label: int) -> SyntheticAdOutcomes:
    return SyntheticAdOutcomes(
        forecast_sha256=plan.transfer.target_forecast_sha256,
        outcomes=(SyntheticAdResult(
            case_id="ad1", outcome=label,
            resolved_at=START + timedelta(hours=19),
        ),),
    )


def freeze_fixture() -> IntegratedLabPlan:
    return freeze_integrated(
        (source_round(0, 0), source_round(1, 1)), target_sample()
    )


def test_two_phase_packet_replays_and_positive_target_remains_no_discovery():
    plan = freeze_fixture()
    assert plan.source_series.round_count == 2
    assert plan.phase == "FROZEN_BEFORE_TARGET_OUTCOMES"
    assert IntegratedLabPlan.model_validate_json(plan.model_dump_json()) == plan
    positive = complete_integrated(
        plan, target_results(plan, 1), now=START + timedelta(hours=20)
    )
    negative = complete_integrated(
        plan, target_results(plan, 0), now=START + timedelta(hours=20)
    )
    assert positive.plan == negative.plan == plan
    assert positive.target.target.score != negative.target.target.score
    assert positive.disposition == negative.disposition == "NO_DISCOVERY"
    assert positive.certification == negative.certification == "HELD"
    assert IntegratedLabReceipt.model_validate_json(positive.model_dump_json()) == positive
    assert "target_results" not in IntegratedLabPlan.model_fields
    with pytest.raises(ValueError):
        IntegratedLabPlan.model_validate({
            **plan.model_dump(mode="json"),
            "target_results": target_results(plan, 1).model_dump(mode="json"),
        })


def test_relabelled_source_round_or_target_score_fails_receipt_parse():
    plan = freeze_fixture()
    changed_source = json.loads(plan.model_dump_json())
    changed_source["source_series"]["rounds"][-1]["results"]["outcomes"][0]["outcome"] = 0
    with pytest.raises(ValueError):
        IntegratedLabPlan.model_validate_json(json.dumps(changed_source))
    receipt = complete_integrated(
        plan, target_results(plan, 1), now=START + timedelta(hours=20)
    )
    changed_target = json.loads(receipt.model_dump_json())
    changed_target["target"]["target"]["score"]["scores"][0]["summary"]["brier"] = 0.9
    with pytest.raises(ValueError):
        IntegratedLabReceipt.model_validate_json(json.dumps(changed_target))


def test_late_source_and_wrong_tenant_cannot_form_plan():
    with pytest.raises(IntegratedLabDenied):
        freeze_integrated((source_round(0, 0), source_round(1, 1)),
                          target_sample(forecast_hour=13))
    with pytest.raises(IntegratedLabDenied):
        freeze_integrated((source_round(0, 0), source_round(1, 1)),
                          target_sample(tenant_id="other_tenant"))


def test_one_round_and_early_target_result_are_denied():
    with pytest.raises(IntegratedLabDenied):
        freeze_integrated((source_round(0, 0),), target_sample())
    plan = freeze_fixture()
    early = target_results(plan, 1).model_copy(update={
        "outcomes": (SyntheticAdResult(
            case_id="ad1", outcome=1,
            resolved_at=START + timedelta(hours=17),
        ),),
    })
    with pytest.raises(IntegratedLabDenied):
        complete_integrated(plan, early, now=START + timedelta(hours=20))


def test_plan_cannot_be_reused_with_different_source_series():
    plan = freeze_fixture()
    other_series = freeze_integrated(
        (source_round(0, 0, source_hash="e" * 64), source_round(1, 1)),
        target_sample(),
    ).source_series
    assert other_series.evaluated[0].climatology_probability == (
        plan.source_series.evaluated[0].climatology_probability
    )
    receipt = complete_integrated(
        plan, target_results(plan, 1), now=START + timedelta(hours=20)
    )
    altered_plan = IntegratedLabPlan.model_validate(
        plan.model_copy(update={"source_series": other_series})
    )
    with pytest.raises(ValueError):
        IntegratedLabReceipt.model_validate(
            receipt.model_copy(update={"plan": altered_plan})
        )


def test_serialized_plan_rejects_relabelled_transfer_digest():
    plan = freeze_fixture()
    wire = json.loads(plan.model_dump_json())
    wire["transfer_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="integrated source and frozen target differ"):
        IntegratedLabPlan.model_validate_json(json.dumps(wire))


@pytest.mark.parametrize("version", [True, 1.0])
def test_serialized_plan_and_receipt_require_exact_integer_version(version):
    plan = freeze_fixture()
    receipt = complete_integrated(
        plan, target_results(plan, 1), now=START + timedelta(hours=20)
    )
    for model, value in ((IntegratedLabPlan, plan), (IntegratedLabReceipt, receipt)):
        wire = json.loads(value.model_dump_json())
        wire["format_version"] = version
        with pytest.raises(ValueError, match="synthetic integration version"):
            model.model_validate_json(json.dumps(wire))


def test_target_results_from_another_frozen_plan_are_denied():
    plan = freeze_fixture()
    other_target = target_sample().model_copy(update={"mission_id": "other_target"})
    other = freeze_integrated(
        (source_round(0, 0), source_round(1, 1)),
        SyntheticAdSample.model_validate(other_target),
    )
    with pytest.raises(IntegratedLabDenied):
        complete_integrated(
            plan, target_results(other, 1), now=START + timedelta(hours=20)
        )
