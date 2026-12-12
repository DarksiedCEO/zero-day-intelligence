from datetime import UTC, datetime, timedelta, timezone, tzinfo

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
    outcome_digest,
    score_frozen,
    validate_freeze,
    validate_resolution,
)
from zero_day.temporal import instant_microseconds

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


@pytest.mark.parametrize("fault", [TypeError, RuntimeError])
def test_controller_clock_timezone_fault_fails_closed(fault):
    class BrokenTimezone(tzinfo):
        def utcoffset(self, dt):
            raise fault("untrusted timezone details")

        def dst(self, dt):
            return timedelta(0)

    frozen = bundle()
    hostile_now = datetime(2026, 1, 2, tzinfo=BrokenTimezone())
    for operation in (
        lambda: validate_freeze(frozen, now=hostile_now),
        lambda: validate_resolution(frozen, outcomes(frozen), now=hostile_now),
    ):
        with pytest.raises(ForecastBookDenied, match="aware controller clock required") as exc:
            operation()
        assert "untrusted timezone details" not in str(exc.value)


@pytest.mark.parametrize("field", ["cutoff", "forecast_at", "resolved_at"])
@pytest.mark.parametrize("fault", [TypeError, RuntimeError])
def test_direct_timestamp_model_rejects_faulty_timezone_without_details(field, fault):
    class BrokenTimezone(tzinfo):
        def utcoffset(self, dt):
            raise fault("untrusted timezone details")

        def dst(self, dt):
            return timedelta(0)

        def __repr__(self):
            return "REPR_SECRET"

    hostile = datetime(2026, 1, 2, tzinfo=BrokenTimezone())
    with pytest.raises(ValidationError, match="timestamp cannot be represented") as exc:
        if field == "resolved_at":
            ResolvedOutcome(case_id="a", outcome=1, resolved_at=hostile)
        else:
            values = bundle().model_dump()
            values[field] = hostile
            FrozenForecastBundle.model_validate(values)
    assert "untrusted timezone details" not in str(exc.value)
    assert "REPR_SECRET" not in str(exc.value)


def test_direct_timestamp_model_does_not_swallow_interrupt():
    class InterruptedTimezone(tzinfo):
        def utcoffset(self, dt):
            raise KeyboardInterrupt

        def dst(self, dt):
            return timedelta(0)

    with pytest.raises(KeyboardInterrupt):
        ResolvedOutcome(
            case_id="a", outcome=1,
            resolved_at=datetime(2026, 1, 2, tzinfo=InterruptedTimezone()),
        )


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
    data["candidates"] = tuple(
        CandidateForecast(
            candidate_id=f"candidate-{i}", predictions=bundle().candidates[0].predictions
        )
        for i in range(9)
    )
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


@pytest.mark.parametrize("version", [True, 2.0, "2", 1, 3])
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


@pytest.mark.parametrize("offset_seconds", [-29, 29, 2079])
def test_second_offset_timestamps_preserve_instants_and_canonical_identity(offset_seconds):
    unusual = timezone(timedelta(seconds=offset_seconds))
    values = bundle().model_dump()
    values["cutoff"] = CUTOFF.astimezone(unusual)
    values["forecast_at"] = (CUTOFF - timedelta(seconds=10)).astimezone(unusual)
    frozen = FrozenForecastBundle.model_validate(values)
    decoded = FrozenForecastBundle.model_validate_json(frozen.model_dump_json())
    assert instant_microseconds(decoded.cutoff) == instant_microseconds(CUTOFF)
    assert instant_microseconds(decoded.forecast_at) == instant_microseconds(values["forecast_at"])
    assert forecast_digest(frozen) == forecast_digest(bundle())
    resolved = outcomes(bundle())
    data = resolved.model_dump()
    data["outcomes"] = (
        ResolvedOutcome(
            case_id="a", outcome=1, resolved_at=(CUTOFF + timedelta(seconds=1)).astimezone(unusual)
        ),
    )
    alternate = OutcomeBundle.model_validate(data)
    roundtrip = OutcomeBundle.model_validate_json(alternate.model_dump_json())
    assert instant_microseconds(roundtrip.outcomes[0].resolved_at) == instant_microseconds(
        resolved.outcomes[0].resolved_at
    )
    assert outcome_digest(alternate) == outcome_digest(resolved)


def test_utc_conversion_overflow_is_a_controlled_contract_rejection():
    values = bundle().model_dump()
    values["forecast_at"] = datetime.min.replace(tzinfo=timezone(timedelta(seconds=29)))
    with pytest.raises(ValidationError, match="represented exactly in UTC"):
        FrozenForecastBundle.model_validate(values)
    with pytest.raises(ValidationError, match="represented exactly in UTC"):
        ResolvedOutcome(
            case_id="a",
            outcome=1,
            resolved_at=datetime.max.replace(tzinfo=timezone(timedelta(seconds=-29))),
        )
