"""The synthetic series comparator must not learn from the evaluated round."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from zero_day.forecast_book import CandidateForecast, CaseProbability, forecast_digest
from zero_day.sports import (
    SportsForecastCase,
    SportsForecastSample,
    SportsOutcomeSample,
    SportsResolvedCase,
    freeze_sports,
)
from zero_day.sports_series import (
    SportsSeriesDenied,
    SportsSeriesReceipt,
    SyntheticRound,
    compare_synthetic_rounds,
)

START = datetime(2026, 12, 1, tzinfo=UTC)


def round_at(index: int, *, outcome: int, prediction: float = 0.5,
             case_id: str | None = None, resolved_hour: int | None = None) -> SyntheticRound:
    forecast_at = START + timedelta(hours=10 * index)
    identifier = case_id or f"case_{index}"
    sample = SportsForecastSample(
        tenant_id="lab", mission_id=f"round_{index}", forecast_at=forecast_at,
        cutoff=forecast_at + timedelta(hours=1),
        cases=(SportsForecastCase(
            case_id=identifier, quote_at=forecast_at - timedelta(hours=1),
            event_start=forecast_at + timedelta(hours=2),
            baseline_probability=0.5, source_sha256=f"{index + 1:064x}",
        ),),
    )
    candidate = CandidateForecast(candidate_id="candidate", predictions=(
        CaseProbability(case_id=identifier, probability=prediction),
    ))
    frozen = freeze_sports(sample, (candidate,))
    result = SportsOutcomeSample(
        forecast_sha256=forecast_digest(frozen),
        outcomes=(SportsResolvedCase(
            case_id=identifier, outcome=outcome,
            resolved_at=START + timedelta(hours=resolved_hour)
            if resolved_hour is not None else forecast_at + timedelta(hours=3),
        ),),
    )
    return SyntheticRound(sample=sample, frozen=frozen, results=result)


def test_history_only_is_held_and_does_not_claim_skill():
    receipt = compare_synthetic_rounds((round_at(0, outcome=1),))
    assert receipt.evaluated == ()
    assert receipt.certification == "HELD"
    assert receipt.qualification == "UNQUALIFIED_LABORATORY"
    assert len(receipt.inputs) == 1


def test_history_identity_is_bound_even_when_baseline_is_unchanged():
    first = round_at(0, outcome=1)
    renamed = round_at(0, outcome=1, case_id="different_history_case")
    later = round_at(1, outcome=0)
    original = compare_synthetic_rounds((first, later))
    changed = compare_synthetic_rounds((renamed, later))
    assert original.inputs[0] != changed.inputs[0]
    assert (
        original.evaluated[0].climatology_probability
        == changed.evaluated[0].climatology_probability
    )


def test_serialized_receipt_rejects_round_count_and_score_identity_mismatch():
    receipt = compare_synthetic_rounds((round_at(0, outcome=1), round_at(1, outcome=0)))
    wire = receipt.model_dump(mode="json")
    with pytest.raises(ValueError, match="round inventory"):
        SportsSeriesReceipt.model_validate_json(json.dumps({**wire, "round_count": 1}))
    with pytest.raises(ValueError, match="round inventory"):
        SportsSeriesReceipt.model_validate_json(json.dumps({**wire, "evaluated": []}))
    altered = list(wire["evaluated"])
    altered[0] = {**altered[0], "mission_id": "unrelated"}
    with pytest.raises(ValueError, match="scored identity"):
        SportsSeriesReceipt.model_validate_json(json.dumps({**wire, "evaluated": altered}))


def test_serialized_receipt_recomputes_score_and_history_from_rounds():
    receipt = compare_synthetic_rounds((round_at(0, outcome=1), round_at(1, outcome=0)))
    wire = receipt.model_dump(mode="json")
    assert SportsSeriesReceipt.model_validate_json(json.dumps(wire)) == receipt
    changed_score = json.loads(json.dumps(wire))
    changed_score["evaluated"][0]["climatology_probability"] = 0.5
    with pytest.raises(ValueError, match="scores differ"):
        SportsSeriesReceipt.model_validate_json(json.dumps(changed_score))
    changed_history = json.loads(json.dumps(wire))
    changed_history["rounds"][0]["results"]["outcomes"][0]["outcome"] = 0
    with pytest.raises(ValueError):
        SportsSeriesReceipt.model_validate_json(json.dumps(changed_history))


def test_prior_only_climatology_and_replay():
    rounds = (round_at(0, outcome=1), round_at(1, outcome=0, prediction=0.25),
              round_at(2, outcome=1, prediction=0.75))
    receipt = compare_synthetic_rounds(rounds)
    assert receipt == compare_synthetic_rounds(rounds)
    assert tuple(r.climatology_probability for r in receipt.evaluated) == (2 / 3, 0.5)
    assert tuple(r.historical_case_count for r in receipt.evaluated) == (1, 2)
    first = receipt.evaluated[0].scores[0].summary
    assert first.count == 1
    assert first.brier == 0.25 ** 2
    assert first.baseline_brier == (2 / 3) ** 2
    assert first.log_loss >= 0


def test_evaluated_label_cannot_change_its_baseline():
    first = round_at(0, outcome=0)
    negative = compare_synthetic_rounds((first, round_at(1, outcome=0)))
    positive = compare_synthetic_rounds((first, round_at(1, outcome=1)))
    assert negative.evaluated[0].climatology_probability == 1 / 3
    assert positive.evaluated[0].climatology_probability == 1 / 3


def test_negative_control_equal_to_climatology_has_no_improvement():
    receipt = compare_synthetic_rounds((round_at(0, outcome=1),
                                        round_at(1, outcome=0, prediction=2 / 3)))
    summary = receipt.evaluated[0].scores[0].summary
    assert summary.brier_improvement == 0
    assert summary.log_loss == summary.baseline_log_loss


@pytest.mark.parametrize("rounds", [
    (round_at(0, outcome=1, resolved_hour=12), round_at(1, outcome=0)),
    (round_at(0, outcome=1), round_at(1, outcome=0, case_id="case_0")),
    (round_at(1, outcome=1), round_at(0, outcome=0)),
])
def test_leakage_reused_case_and_out_of_order_rounds_denied(rounds):
    with pytest.raises(SportsSeriesDenied):
        compare_synthetic_rounds(rounds)


def test_forged_frozen_identity_denied():
    initial = round_at(0, outcome=1)
    later = round_at(1, outcome=0)
    forged = later.model_copy(update={"frozen": later.frozen.model_copy(
        update={"baseline_name": "altered"}
    )})
    with pytest.raises(SportsSeriesDenied):
        compare_synthetic_rounds((initial, forged))


def test_permuted_outcomes_do_not_get_positionally_scored():
    first = round_at(0, outcome=1)
    later = round_at(1, outcome=0)
    extra = later.sample.cases[0].model_copy(update={
        "case_id": "case_1b", "source_sha256": "f" * 64,
    })
    sample = later.sample.model_copy(update={"cases": later.sample.cases + (extra,)})
    candidate = CandidateForecast(candidate_id="candidate", predictions=(
        CaseProbability(case_id="case_1", probability=0.2),
        CaseProbability(case_id="case_1b", probability=0.8),
    ))
    frozen = freeze_sports(SportsForecastSample.model_validate(sample), (candidate,))
    outcome_a = SportsResolvedCase(case_id="case_1", outcome=0,
                                  resolved_at=later.results.outcomes[0].resolved_at)
    outcome_b = SportsResolvedCase(case_id="case_1b", outcome=1,
                                  resolved_at=later.results.outcomes[0].resolved_at)
    valid = SyntheticRound(sample=sample, frozen=frozen, results=SportsOutcomeSample(
        forecast_sha256=forecast_digest(frozen), outcomes=(outcome_a, outcome_b),
    ))
    summary = compare_synthetic_rounds((first, valid)).evaluated[0].scores[0].summary
    assert summary.brier == pytest.approx(0.04)
    permuted = valid.model_copy(update={"results": valid.results.model_copy(
        update={"outcomes": (outcome_b, outcome_a)}
    )})
    with pytest.raises(SportsSeriesDenied):
        compare_synthetic_rounds((first, permuted))
