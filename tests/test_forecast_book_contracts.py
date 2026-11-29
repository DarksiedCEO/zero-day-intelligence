from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    ForecastBookDenied,
    FrozenForecastBundle,
    OutcomeBundle,
    ResolvedOutcome,
    forecast_digest,
    score_frozen,
    validate_freeze,
    validate_resolution,
)

CUTOFF = datetime(2026, 1, 2, tzinfo=UTC)


def bundle(probability=0.8):
    return FrozenForecastBundle(
        tenant_id="t",
        mission_id="m",
        cutoff=CUTOFF,
        forecast_at=CUTOFF - timedelta(seconds=10),
        dataset_sha256="a" * 64,
        baseline_name="cutoff-baseline",
        baseline=(CaseProbability(case_id="a", probability=0.5),),
        candidates=(
            CandidateForecast(
                candidate_id="candidate",
                predictions=(CaseProbability(case_id="a", probability=probability),),
            ),
        ),
    )


def outcomes(frozen, value=1):
    return OutcomeBundle(
        tenant_id="t",
        mission_id="m",
        forecast_sha256=forecast_digest(frozen),
        outcomes=(
            ResolvedOutcome(case_id="a", outcome=value, resolved_at=CUTOFF + timedelta(seconds=1)),
        ),
    )


def test_freeze_and_resolution_enforce_distinct_temporal_gates():
    frozen = bundle()
    resolved = outcomes(frozen)
    validate_freeze(frozen, now=CUTOFF)
    for now in (
        CUTOFF + timedelta(microseconds=1),
        CUTOFF.replace(tzinfo=None),
        frozen.forecast_at - timedelta(microseconds=1),
    ):
        with pytest.raises(ForecastBookDenied):
            validate_freeze(frozen, now=now)
    validate_resolution(frozen, resolved, now=CUTOFF + timedelta(seconds=2))
    for now in (CUTOFF, CUTOFF.replace(tzinfo=None)):
        with pytest.raises(ForecastBookDenied):
            validate_resolution(frozen, resolved, now=now)


def test_closed_strict_models_reject_partial_duplicate_and_coercion():
    for value in (True, "1", 1.0):
        with pytest.raises(ValidationError):
            ResolvedOutcome(case_id="a", outcome=value, resolved_at=CUTOFF)
    with pytest.raises(ValidationError):
        bundle(float("nan"))
    with pytest.raises(ValidationError):
        CandidateForecast(candidate_id="x", predictions=())
    data = bundle().model_dump()
    data["outcome"] = 1
    with pytest.raises(ValidationError):
        FrozenForecastBundle.model_validate(data)
    data = bundle().model_dump()
    data["baseline"] = (data["baseline"][0],) * 2
    with pytest.raises(ValidationError):
        FrozenForecastBundle.model_validate(data)
    data = bundle().model_dump()
    data["candidates"] = data["candidates"] * 9
    with pytest.raises(ValidationError):
        FrozenForecastBundle.model_validate(data)


def test_evaluation_requires_complete_scoped_hash_bound_outcomes():
    frozen = bundle()
    resolved = outcomes(frozen)
    for change in (
        {"tenant_id": "other"},
        {"mission_id": "other"},
        {"forecast_sha256": "b" * 64},
        {"outcomes": ()},
    ):
        with pytest.raises((ForecastBookDenied, ValidationError)):
            validate_resolution(
                frozen, resolved.model_copy(update=change), now=CUTOFF + timedelta(seconds=2)
            )
    wrong = resolved.model_copy(
        update={
            "outcomes": (
                ResolvedOutcome(
                    case_id="extra", outcome=1, resolved_at=CUTOFF + timedelta(seconds=1)
                ),
            )
        }
    )
    with pytest.raises(ForecastBookDenied):
        score_frozen(frozen, wrong)


def test_scoring_has_named_baseline_and_held_qualification():
    frozen = bundle()
    receipt = score_frozen(frozen, outcomes(frozen))
    assert receipt.baseline_name == "cutoff-baseline"
    assert receipt.certification == "HELD"
    assert receipt.qualification == "UNQUALIFIED_LABORATORY"
    score = receipt.scores[0].summary
    assert score.count == 1 and score.brier == pytest.approx(0.04)
    assert score.baseline_brier == 0.25
    frozen = bundle(0.5)
    assert score_frozen(frozen, outcomes(frozen)).scores[0].summary.brier_improvement == 0


@given(
    st.floats(min_value=0, max_value=1, allow_nan=False, allow_infinity=False), st.integers(0, 1)
)
def test_scores_match_independent_single_case_arithmetic(probability, outcome):
    frozen = bundle(probability)
    result = score_frozen(frozen, outcomes(frozen, outcome)).scores[0].summary
    assert result.brier == pytest.approx((probability - outcome) ** 2)
    assert result.baseline_brier == 0.25


def test_unchecked_nested_mutation_rejected_at_entry():
    frozen = bundle()
    poisoned = frozen.candidates[0].predictions[0].model_copy(update={"probability": float("nan")})
    candidate = frozen.candidates[0].model_copy(update={"predictions": (poisoned,)})
    frozen = frozen.model_copy(update={"candidates": (candidate,)})
    with pytest.raises(ForecastBookDenied):
        validate_freeze(frozen, now=CUTOFF)


@pytest.mark.parametrize("version", [True, 1.0, "1", 2])
def test_forecast_formats_have_exact_version_types(version):
    data = bundle().model_dump()
    data["format_version"] = version
    with pytest.raises(ValidationError):
        FrozenForecastBundle.model_validate(data)


def test_candidate_order_and_identity_cannot_hide_case_mismatches():
    a = CaseProbability(case_id="a", probability=0.5)
    b = CaseProbability(case_id="b", probability=0.5)
    with pytest.raises(ValidationError):
        CandidateForecast(candidate_id="c", predictions=(b, a))
    data = bundle().model_dump()
    data["candidates"] = (data["candidates"][0],) * 2
    with pytest.raises(ValidationError):
        FrozenForecastBundle.model_validate(data)
    data = bundle().model_dump()
    data["candidates"] = (CandidateForecast(candidate_id="c", predictions=(b,)),)
    with pytest.raises(ValidationError):
        FrozenForecastBundle.model_validate(data)


def test_case_count_bound_is_enforced_before_scoring():
    sample = tuple(CaseProbability(case_id=f"case_{i:05d}", probability=0.5) for i in range(4097))
    with pytest.raises(ValidationError):
        CandidateForecast(candidate_id="c", predictions=sample)
