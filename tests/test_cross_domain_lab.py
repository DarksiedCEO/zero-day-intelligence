"""The toy source fit must be frozen before the synthetic target labels."""

from datetime import UTC, datetime, timedelta

import pytest

from zero_day.advertising_lab import (
    SyntheticAdCase,
    SyntheticAdOutcomes,
    SyntheticAdResult,
    SyntheticAdSample,
)
from zero_day.cross_domain_lab import (
    CrossDomainDenied,
    CrossDomainReceipt,
    TransferPlan,
    complete_transfer,
    freeze_transfer,
)
from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    FrozenForecastBundle,
    forecast_digest,
)
from zero_day.sports import (
    SportsForecastCase,
    SportsForecastSample,
    SportsOutcomeSample,
    SportsResolvedCase,
    freeze_sports,
)

START = datetime(2026, 12, 1, tzinfo=UTC)


def fixtures(
    source_labels: tuple[int, int] = (1, 1),
    target_forecast_hour: int = 5,
) -> tuple[SportsForecastSample, FrozenForecastBundle, SportsOutcomeSample, SyntheticAdSample]:
    source = SportsForecastSample(
        tenant_id="synthetic_lab",
        mission_id="source_sports",
        forecast_at=START,
        cutoff=START + timedelta(hours=1),
        cases=tuple(
            SportsForecastCase(
                case_id=f"s{n}",
                quote_at=START - timedelta(hours=1),
                event_start=START + timedelta(hours=2),
                baseline_probability=0.5 if source_labels == (1, 0) else 0.4,
                source_sha256=f"{n:064x}",
            )
            for n in (1, 2)
        ),
    )
    sports = freeze_sports(
        source,
        (CandidateForecast(
            candidate_id="fixture",
            predictions=tuple(
                CaseProbability(case_id=f"s{n}", probability=0.5) for n in (1, 2)
            ),
        ),),
    )
    results = SportsOutcomeSample(
        forecast_sha256=forecast_digest(sports),
        outcomes=tuple(
            SportsResolvedCase(
                case_id=f"s{n}", outcome=label,
                resolved_at=START + timedelta(hours=3),
            )
            for n, label in enumerate(source_labels, start=1)
        ),
    )
    target = SyntheticAdSample(
        tenant_id="synthetic_lab", mission_id="target_ads",
        forecast_at=START + timedelta(hours=target_forecast_hour),
        cutoff=START + timedelta(hours=6),
        cases=tuple(
            SyntheticAdCase(
                case_id=f"a{n}", exposure_at=START + timedelta(hours=7 + n),
                baseline_probability=0.4, source_sha256=f"{n + 2:064x}",
            )
            for n in (1, 2)
        ),
    )
    return source, sports, results, target


def target_results(plan: TransferPlan, labels: tuple[int, int]) -> SyntheticAdOutcomes:
    return SyntheticAdOutcomes(
        forecast_sha256=plan.target_forecast_sha256,
        outcomes=tuple(
            SyntheticAdResult(
                case_id=f"a{n}", outcome=label,
                resolved_at=START + timedelta(hours=10 + n),
            )
            for n, label in enumerate(labels, start=1)
        ),
    )


def test_frozen_offset_replays_and_target_labels_cannot_select_it():
    source, sports, results, target = fixtures()
    plan = freeze_transfer(source, sports, results, target)
    assert plan.selected_offset == 0.2
    assert plan.target_forecast.candidates[0].predictions[0].probability == pytest.approx(0.6)
    assert TransferPlan.model_validate_json(plan.model_dump_json()) == plan
    positive = complete_transfer(
        plan, target_results(plan, (1, 1)), now=START + timedelta(hours=13)
    )
    negative = complete_transfer(
        plan, target_results(plan, (0, 0)), now=START + timedelta(hours=13)
    )
    assert positive.plan == negative.plan == plan
    assert positive.target.score != negative.target.score
    assert positive.certification == negative.certification == "HELD"
    assert positive.interpretation == "EXPERIMENT_ONLY_NO_TRANSFER_CLAIM"
    assert CrossDomainReceipt.model_validate_json(positive.model_dump_json()) == positive


def test_balanced_source_selects_zero_and_equal_target_has_no_improvement():
    plan = freeze_transfer(*fixtures(source_labels=(1, 0)))
    assert plan.selected_offset == 0.0
    receipt = complete_transfer(
        plan, target_results(plan, (1, 0)), now=START + timedelta(hours=13)
    )
    score = receipt.target.score.scores[0].summary
    assert score.brier_improvement == 0
    assert receipt.target.causal_lift == "NOT_ESTIMATED"


def test_source_label_at_target_forecast_is_denied():
    with pytest.raises(CrossDomainDenied):
        freeze_transfer(*fixtures(target_forecast_hour=3))


def test_cross_tenant_and_reused_case_are_denied():
    source, sports, results, target = fixtures()
    wrong_tenant = target.model_copy(update={"tenant_id": "other_lab"})
    with pytest.raises(CrossDomainDenied):
        freeze_transfer(source, sports, results, wrong_tenant)
    shared = target.model_copy(update={"cases": (
        target.cases[0].model_copy(update={"case_id": "s1"}),
        target.cases[1].model_copy(update={"case_id": "s2"}),
    )})
    with pytest.raises(CrossDomainDenied):
        freeze_transfer(source, sports, results, shared)


def test_mutated_source_target_or_plan_is_rejected():
    source, sports, results, target = fixtures()
    plan = freeze_transfer(source, sports, results, target)
    changed_source = source.model_copy(update={
        "cases": (source.cases[0].model_copy(update={"source_sha256": "f" * 64}),
                  source.cases[1]),
    })
    with pytest.raises(ValueError):
        TransferPlan.model_validate(plan.model_copy(update={"sports_sample": changed_source}))
    changed_target = target.model_copy(update={
        "cases": (target.cases[0].model_copy(update={"source_sha256": "f" * 64}),
                  target.cases[1]),
    })
    with pytest.raises(ValueError):
        TransferPlan.model_validate(plan.model_copy(update={"target_sample": changed_target}))
    with pytest.raises(ValueError):
        TransferPlan.model_validate(plan.model_copy(update={"selected_offset": -0.2}))


def test_target_outcomes_are_required_after_frozen_exposure():
    plan = freeze_transfer(*fixtures())
    result = target_results(plan, (1, 0))
    too_early = result.model_copy(update={"outcomes": (
        result.outcomes[0].model_copy(update={
            "resolved_at": plan.target_sample.cases[0].exposure_at,
        }),
        result.outcomes[1],
    )})
    with pytest.raises(CrossDomainDenied):
        complete_transfer(plan, too_early, now=START + timedelta(hours=13))
    with pytest.raises(CrossDomainDenied):
        complete_transfer(plan, result, now=START + timedelta(hours=11))


def test_completion_receipt_rejects_another_target_plan():
    source, sports, results, target = fixtures()
    plan = freeze_transfer(source, sports, results, target)
    receipt = complete_transfer(
        plan, target_results(plan, (1, 0)), now=START + timedelta(hours=13)
    )
    changed_source = SportsForecastSample.model_validate(source.model_copy(update={
        "mission_id": "source_sports_other",
    }))
    changed_forecast = freeze_sports(changed_source, sports.candidates)
    changed_results = SportsOutcomeSample.model_validate(results.model_copy(update={
        "forecast_sha256": forecast_digest(changed_forecast),
    }))
    other = freeze_transfer(changed_source, changed_forecast, changed_results, target)
    assert other.selected_offset == plan.selected_offset
    assert other.target_forecast == plan.target_forecast
    with pytest.raises(ValueError):
        CrossDomainReceipt.model_validate(receipt.model_copy(update={"plan": other}))
