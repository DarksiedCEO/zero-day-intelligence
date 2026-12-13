"""The advertising aid scores only later synthetic binary responses."""

from datetime import UTC, datetime, timedelta

import pytest

from zero_day.advertising_lab import (
    AdvertisingLabDenied,
    AdvertisingLabReceipt,
    SyntheticAdCase,
    SyntheticAdOutcomes,
    SyntheticAdResult,
    SyntheticAdSample,
    compare_advertising,
    freeze_advertising,
    resolve_advertising,
)
from zero_day.forecast_book import CandidateForecast, CaseProbability, forecast_digest

START = datetime(2026, 12, 1, tzinfo=UTC)


def sample() -> SyntheticAdSample:
    return SyntheticAdSample(
        tenant_id="synthetic_lab", mission_id="ad_calibration",
        forecast_at=START, cutoff=START + timedelta(minutes=1),
        cases=(
            SyntheticAdCase(
                case_id="fixture_a", exposure_at=START + timedelta(hours=1),
                baseline_probability=0.5, source_sha256="a" * 64,
            ),
            SyntheticAdCase(
                case_id="fixture_b", exposure_at=START + timedelta(hours=2),
                baseline_probability=0.5, source_sha256="b" * 64,
            ),
        ),
    )


def candidate(a: float = 0.5, b: float = 0.5) -> CandidateForecast:
    return CandidateForecast(candidate_id="policy_fixture", predictions=(
        CaseProbability(case_id="fixture_a", probability=a),
        CaseProbability(case_id="fixture_b", probability=b),
    ))


def outcomes(forecast_sha: str, *, first: int = 1, second: int = 0) -> SyntheticAdOutcomes:
    return SyntheticAdOutcomes(
        forecast_sha256=forecast_sha,
        outcomes=(
            SyntheticAdResult(
                case_id="fixture_a", outcome=first,
                resolved_at=START + timedelta(hours=3),
            ),
            SyntheticAdResult(
                case_id="fixture_b", outcome=second,
                resolved_at=START + timedelta(hours=4),
            ),
        ),
    )


def test_frozen_synthetic_comparison_is_held_descriptive_only():
    item = sample()
    frozen = freeze_advertising(item, (candidate(0.8, 0.2),))
    result = outcomes(forecast_digest(frozen))
    receipt = compare_advertising(item, frozen, result, now=START + timedelta(hours=5))
    assert receipt == compare_advertising(item, frozen, result, now=START + timedelta(hours=5))
    assert receipt.sample_sha256 == item.sha256() == frozen.dataset_sha256
    assert receipt.forecast == frozen
    assert receipt.outcomes.forecast_sha256 == receipt.forecast_sha256
    assert receipt.score.forecast_sha256 == receipt.forecast_sha256
    assert receipt.score.outcomes_sha256 == receipt.outcomes_sha256
    assert receipt.score.scores[0].summary.count == 2
    assert receipt.score.scores[0].summary.brier_improvement > 0
    assert receipt.interpretation == "DESCRIPTIVE_CALIBRATION_ONLY"
    assert receipt.causal_lift == "NOT_ESTIMATED"
    assert receipt.certification == "HELD"
    assert receipt.qualification == "UNQUALIFIED_LABORATORY"


def test_equal_baseline_negative_control_reports_zero_improvement():
    item = sample()
    frozen = freeze_advertising(item, (candidate(),))
    receipt = compare_advertising(
        item, frozen, outcomes(forecast_digest(frozen)), now=START + timedelta(hours=5)
    )
    score = receipt.score.scores[0].summary
    assert score.brier_improvement == 0
    assert score.log_loss == score.baseline_log_loss
    assert receipt.causal_lift == "NOT_ESTIMATED"


def test_forecast_rejects_after_exposure_duplicate_cases_and_labels():
    item = sample()
    with pytest.raises(ValueError):
        SyntheticAdSample.model_validate(item.model_copy(update={
            "forecast_at": START + timedelta(hours=2),
        }))
    with pytest.raises(ValueError):
        SyntheticAdSample.model_validate(item.model_copy(update={
            "cases": (item.cases[0], item.cases[0]),
        }))
    with pytest.raises(ValueError):
        SyntheticAdSample.model_validate(item.model_copy(update={"synthetic": False}))
    with pytest.raises(ValueError):
        SyntheticAdOutcomes(
            forecast_sha256="0" * 64,
            outcomes=(SyntheticAdResult(
                case_id="fixture_a", outcome=True,
                resolved_at=START + timedelta(hours=3),
            ),),
        )


def test_resolution_rejects_changed_forecast_and_mismatched_labels():
    item = sample()
    frozen = freeze_advertising(item, (candidate(),))
    result = outcomes(forecast_digest(frozen))
    forged = frozen.model_copy(update={"baseline_name": "forged"})
    with pytest.raises(AdvertisingLabDenied):
        resolve_advertising(item, forged, result, now=START + timedelta(hours=5))
    with pytest.raises(AdvertisingLabDenied):
        resolve_advertising(item, frozen, outcomes("0" * 64),
                            now=START + timedelta(hours=5))
    wrong_case = result.model_copy(update={"outcomes": (
        result.outcomes[0].model_copy(update={"case_id": "unrelated"}),
        result.outcomes[1],
    )})
    with pytest.raises(AdvertisingLabDenied):
        resolve_advertising(item, frozen, wrong_case, now=START + timedelta(hours=5))


def test_resolution_rejects_early_or_future_response():
    item = sample()
    frozen = freeze_advertising(item, (candidate(),))
    result = outcomes(forecast_digest(frozen))
    early = result.model_copy(update={"outcomes": (
        result.outcomes[0].model_copy(update={"resolved_at": item.cases[0].exposure_at}),
        result.outcomes[1],
    )})
    with pytest.raises(AdvertisingLabDenied):
        resolve_advertising(item, frozen, early, now=START + timedelta(hours=5))
    with pytest.raises(AdvertisingLabDenied):
        resolve_advertising(item, frozen, result, now=START + timedelta(hours=3))


def test_receipt_relabeling_is_rejected():
    item = sample()
    frozen = freeze_advertising(item, (candidate(),))
    receipt = compare_advertising(
        item, frozen, outcomes(forecast_digest(frozen)), now=START + timedelta(hours=5)
    )
    with pytest.raises(ValueError):
        AdvertisingLabReceipt.model_validate(receipt.model_copy(update={
            "forecast_sha256": "0" * 64,
        }))
    with pytest.raises(ValueError):
        AdvertisingLabReceipt.model_validate(receipt.model_copy(update={
            "sample_sha256": "0" * 64,
        }))
    with pytest.raises(ValueError):
        AdvertisingLabReceipt.model_validate(receipt.model_copy(update={
            "outcomes": receipt.outcomes.model_copy(update={
                "outcomes": (
                    receipt.outcomes.outcomes[0].model_copy(update={"outcome": 0}),
                    receipt.outcomes.outcomes[1],
                ),
            }),
        }))
    with pytest.raises(ValueError):
        AdvertisingLabReceipt.model_validate(receipt.model_copy(update={
            "score": receipt.score.model_copy(update={"baseline_name": "forged"}),
        }))
    with pytest.raises(ValueError):
        AdvertisingLabReceipt.model_validate(receipt.model_copy(update={
            "causal_lift": "POSITIVE",
        }))
    changed_sample = item.model_copy(update={
        "cases": (
            item.cases[0].model_copy(update={"source_sha256": "c" * 64}),
            item.cases[1],
        ),
    })
    with pytest.raises(ValueError):
        AdvertisingLabReceipt.model_validate(receipt.model_copy(update={
            "sample": changed_sample,
        }))
    forged_outcomes = receipt.outcomes.model_copy(update={
        "outcomes": (
            receipt.outcomes.outcomes[0].model_copy(update={
                "resolved_at": item.cases[0].exposure_at,
            }),
            receipt.outcomes.outcomes[1],
        ),
    })
    with pytest.raises(ValueError):
        AdvertisingLabReceipt.model_validate(receipt.model_copy(update={
            "outcomes": forged_outcomes,
            "outcomes_sha256": "0" * 64,
        }))
    forged_score = receipt.score.model_copy(update={
        "scores": (
            receipt.score.scores[0].model_copy(update={"candidate_id": "relabelled"}),
        ),
    })
    with pytest.raises(ValueError):
        AdvertisingLabReceipt.model_validate(receipt.model_copy(update={
            "score": forged_score,
        }))


def test_capacity_and_candidate_case_set_fail_closed():
    item = sample()
    with pytest.raises(AdvertisingLabDenied):
        freeze_advertising(item, ())
    with pytest.raises(AdvertisingLabDenied):
        freeze_advertising(item, (CandidateForecast(
            candidate_id="partial", predictions=(
                CaseProbability(case_id="fixture_a", probability=0.5),
            ),
        ),))
    with pytest.raises(ValueError):
        SyntheticAdSample.model_validate(item.model_copy(update={
            "cases": item.cases * 33,
        }))
