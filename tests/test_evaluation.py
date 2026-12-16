"""Independent arithmetic and hostile inputs for the offline authority evaluator."""

import math
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone, tzinfo

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from zero_day.evaluation import MAX_EVALUATION_CASES, EvaluationCase, EvaluationError, evaluate

CUTOFF = datetime(2026, 1, 2, tzinfo=UTC)


def case(**updates: object) -> EvaluationCase:
    values: dict[str, object] = {
        "case_id": "public-synthetic-1",
        "forecast_at": CUTOFF - timedelta(days=1),
        "resolved_at": CUTOFF + timedelta(days=1),
        "probability": 0.75,
        "baseline_probability": 0.5,
        "outcome": 1,
    }
    values.update(updates)
    return EvaluationCase.model_validate(values)


def test_scores_match_independent_analytic_example() -> None:
    result = evaluate([case(), case(case_id="second", probability=0.25, outcome=0)], cutoff=CUTOFF)
    assert result.count == 2
    assert result.brier == pytest.approx(0.0625)
    assert result.baseline_brier == pytest.approx(0.25)
    assert result.log_loss == pytest.approx(-math.log(0.75))
    assert result.baseline_log_loss == pytest.approx(math.log(2))
    assert result.brier_improvement == pytest.approx(0.1875)


def test_negative_control_legitimately_has_no_improvement() -> None:
    result = evaluate([case(probability=0.5)], cutoff=CUTOFF)
    assert result.brier_improvement == 0.0
    assert result.brier == result.baseline_brier
    assert result.log_loss == result.baseline_log_loss


@pytest.mark.parametrize("probability,outcome", [(0.0, 1), (1.0, 0), (0.0, 0), (1.0, 1)])
def test_probability_endpoints_have_documented_finite_log_loss(
    probability: float, outcome: int
) -> None:
    result = evaluate([case(probability=probability, outcome=outcome)], cutoff=CUTOFF)
    effective = max(1e-15, min(1.0 - 1e-15, probability))
    expected = -math.log(effective) if outcome else -math.log1p(-effective)
    assert result.log_loss == pytest.approx(expected)
    assert math.isfinite(result.log_loss)
    assert "Infinity" not in result.model_dump_json()


@pytest.mark.parametrize("field", ["probability", "baseline_probability"])
@pytest.mark.parametrize(
    "bad", [float("nan"), float("inf"), -float("inf"), -0.01, 1.01, True, "0.5"]
)
def test_probabilities_reject_nonfinite_out_of_range_and_coercion(field: str, bad: object) -> None:
    with pytest.raises(ValidationError):
        case(**{field: bad})


@pytest.mark.parametrize("bad", [True, False, 0.0, 1.0, "1", -1, 2, None])
def test_outcome_is_exact_binary_integer(bad: object) -> None:
    with pytest.raises(ValidationError):
        case(outcome=bad)


@pytest.mark.parametrize("field", ["forecast_at", "resolved_at"])
def test_case_rejects_naive_timestamp(field: str) -> None:
    with pytest.raises(ValidationError):
        case(**{field: datetime(2026, 1, 1)})


def test_cutoff_requires_aware_datetime() -> None:
    with pytest.raises(EvaluationError, match="cutoff"):
        evaluate([case()], cutoff=datetime(2026, 1, 2))


@pytest.mark.parametrize("fault", [TypeError, RuntimeError])
def test_cutoff_timezone_fault_fails_closed(fault: type[Exception]) -> None:
    class BrokenTimezone(tzinfo):
        def utcoffset(self, dt: datetime | None) -> timedelta | None:
            raise fault("untrusted timezone detail")

        def dst(self, dt: datetime | None) -> timedelta | None:
            return timedelta(0)

    hostile_cutoff = datetime(2026, 1, 2, tzinfo=BrokenTimezone())
    with pytest.raises(EvaluationError, match="cutoff must be a timezone-aware datetime") as exc:
        evaluate([case()], cutoff=hostile_cutoff)
    assert "untrusted timezone detail" not in str(exc.value)


def test_cutoff_timezone_interrupt_is_not_swallowed() -> None:
    class InterruptedTimezone(tzinfo):
        def utcoffset(self, dt: datetime | None) -> timedelta | None:
            raise KeyboardInterrupt

        def dst(self, dt: datetime | None) -> timedelta | None:
            return timedelta(0)

    with pytest.raises(KeyboardInterrupt):
        evaluate([case()], cutoff=datetime(2026, 1, 2, tzinfo=InterruptedTimezone()))


def test_empty_sample_is_not_a_passing_score() -> None:
    with pytest.raises(EvaluationError, match="empty"):
        evaluate([], cutoff=CUTOFF)


def test_oversized_sample_is_rejected_before_reading_entries() -> None:
    sample = (object(),) * (MAX_EVALUATION_CASES + 1)
    with pytest.raises(EvaluationError, match="case limit"):
        evaluate(sample, cutoff=CUTOFF)  # type: ignore[arg-type]


def test_maximum_sample_is_scored() -> None:
    sample = tuple(case(case_id=f"case-{index}") for index in range(MAX_EVALUATION_CASES))
    assert evaluate(sample, cutoff=CUTOFF).count == MAX_EVALUATION_CASES


def test_underreported_sequence_cannot_exceed_limit() -> None:
    class Underreported(tuple[object, ...]):
        def __len__(self) -> int:
            return 1

    entries = tuple(case(case_id=f"case-{index}") for index in range(MAX_EVALUATION_CASES))
    sample = Underreported((*entries, object()))
    assert len(sample) == 1
    with pytest.raises(EvaluationError, match="case limit"):
        evaluate(sample, cutoff=CUTOFF)  # type: ignore[arg-type]


def test_hostile_sequence_length_failure_is_sanitized() -> None:
    class BrokenLength(tuple[EvaluationCase, ...]):
        def __len__(self) -> int:
            raise RuntimeError("PRIVATE_SEQUENCE_DETAIL")

    with pytest.raises(EvaluationError, match="invalid evaluation case sequence") as exc:
        evaluate(BrokenLength((case(),)), cutoff=CUTOFF)
    assert "PRIVATE_SEQUENCE_DETAIL" not in str(exc.value)
    assert exc.value.__cause__ is None


def test_hostile_sequence_iteration_failure_is_sanitized() -> None:
    class BrokenIteration(tuple[EvaluationCase, ...]):
        def __iter__(self) -> Iterator[EvaluationCase]:
            raise RuntimeError("PRIVATE_ITERATION_DETAIL")

    with pytest.raises(EvaluationError, match="invalid evaluation case sequence") as exc:
        evaluate(BrokenIteration((case(),)), cutoff=CUTOFF)
    assert "PRIVATE_ITERATION_DETAIL" not in str(exc.value)
    assert exc.value.__cause__ is None


def test_hostile_sequence_next_failure_is_sanitized() -> None:
    class BrokenNext(tuple[EvaluationCase, ...]):
        def __iter__(self) -> Iterator[EvaluationCase]:
            class IteratorFailure:
                def __iter__(self) -> Iterator[EvaluationCase]:
                    return self

                def __next__(self) -> EvaluationCase:
                    raise RuntimeError("PRIVATE_NEXT_DETAIL")

            return IteratorFailure()

    with pytest.raises(EvaluationError, match="invalid evaluation case sequence") as exc:
        evaluate(BrokenNext((case(),)), cutoff=CUTOFF)
    assert "PRIVATE_NEXT_DETAIL" not in str(exc.value)
    assert exc.value.__cause__ is None


def test_overreported_sequence_cannot_create_a_miscounted_score() -> None:
    class Overreported(tuple[EvaluationCase, ...]):
        def __len__(self) -> int:
            return 2

    with pytest.raises(EvaluationError, match="sequence length changed"):
        evaluate(Overreported((case(),)), cutoff=CUTOFF)


@pytest.mark.parametrize("bad", [None, "", "sample", iter(())])
def test_sample_requires_an_actual_sequence(bad: object) -> None:
    with pytest.raises(EvaluationError, match="sequence"):
        evaluate(bad, cutoff=CUTOFF)  # type: ignore[arg-type]


def test_duplicate_cases_do_not_inflate_sample_count() -> None:
    with pytest.raises(EvaluationError, match="duplicate"):
        evaluate([case(), case()], cutoff=CUTOFF)


def test_forecasts_after_cutoff_are_leakage() -> None:
    with pytest.raises(EvaluationError, match="forecast"):
        evaluate([case(forecast_at=CUTOFF + timedelta(seconds=1))], cutoff=CUTOFF)


@pytest.mark.parametrize("offset", [-1, 0])
def test_holdout_outcomes_resolved_by_cutoff_are_rejected(offset: int) -> None:
    with pytest.raises(EvaluationError, match="resolved"):
        evaluate([case(resolved_at=CUTOFF + timedelta(seconds=offset))], cutoff=CUTOFF)


def test_cutoff_equality_is_permitted_for_frozen_forecasts() -> None:
    assert evaluate([case(forecast_at=CUTOFF)], cutoff=CUTOFF).count == 1


def test_equivalent_timezone_instants_compare_correctly() -> None:
    local = CUTOFF.astimezone(timezone(timedelta(hours=-8)))
    assert evaluate([case(forecast_at=local)], cutoff=CUTOFF).count == 1


def test_case_and_summary_are_immutable() -> None:
    record = case()
    with pytest.raises(ValidationError):
        record.outcome = 0
    result = evaluate([record], cutoff=CUTOFF)
    with pytest.raises(ValidationError):
        result.count = 999


def test_extra_case_fields_cannot_claim_trusted_classification() -> None:
    with pytest.raises(ValidationError):
        case(evidence_state="REPLICATED")


@pytest.mark.parametrize("identifier", ["", " " * 4, "a" * 129])
def test_invalid_identifiers_are_rejected(identifier: str) -> None:
    with pytest.raises(ValidationError):
        case(case_id=identifier)


def test_raw_mapping_is_not_an_evaluation_case() -> None:
    with pytest.raises(EvaluationError, match="EvaluationCase"):
        evaluate([{}], cutoff=CUTOFF)  # type: ignore[list-item]


def test_unchecked_model_copy_is_revalidated_at_authority_boundary() -> None:
    tampered = case().model_copy(update={"outcome": True})
    with pytest.raises(EvaluationError, match="invalid evaluation case"):
        evaluate([tampered], cutoff=CUTOFF)


def test_unchecked_probability_copy_cannot_contaminate_scores() -> None:
    tampered = case().model_copy(update={"probability": float("nan")})
    with pytest.raises(EvaluationError, match="invalid evaluation case"):
        evaluate([tampered], cutoff=CUTOFF)


@pytest.mark.parametrize("field", ["probability", "baseline_probability", "case_id"])
def test_unchecked_invalid_field_does_not_disclose_value(field: str) -> None:
    private_value = "PRIVATE EVIL VALUE" + ("x" * 129 if field == "case_id" else "")
    tampered = case().model_copy(update={field: private_value})
    with pytest.raises(EvaluationError, match="invalid evaluation case") as exc:
        evaluate([tampered], cutoff=CUTOFF)
    assert "PRIVATE EVIL VALUE" not in str(exc.value)


def test_duplicate_case_does_not_disclose_identifier() -> None:
    confidential = case(case_id="PRIVATE EVIL VALUE")
    with pytest.raises(EvaluationError, match="duplicate evaluation case") as exc:
        evaluate([confidential, confidential], cutoff=CUTOFF)
    assert "PRIVATE EVIL VALUE" not in str(exc.value)


@pytest.mark.parametrize("field", ["forecast_at", "resolved_at"])
@pytest.mark.parametrize("fault", [RuntimeError, TypeError])
def test_unchecked_case_timezone_fault_does_not_disclose_detail_or_score(
    field: str, fault: type[Exception]
) -> None:
    class HostileTimezone(tzinfo):
        def utcoffset(self, dt: datetime | None) -> timedelta | None:
            raise fault("PRIVATE EVIL VALUE")

        def dst(self, dt: datetime | None) -> timedelta | None:
            return timedelta(0)

    hostile = datetime(2026, 1, 3, tzinfo=HostileTimezone())
    tampered = case().model_copy(update={field: hostile})
    with pytest.raises(EvaluationError, match="invalid evaluation case timestamp") as exc:
        evaluate([tampered], cutoff=CUTOFF)
    assert "PRIVATE EVIL VALUE" not in str(exc.value)


def test_valid_custom_case_timezone_is_frozen_before_scoring() -> None:
    calls = 0

    class OneCallTimezone(tzinfo):
        def utcoffset(self, dt: datetime | None) -> timedelta | None:
            nonlocal calls
            calls += 1
            if calls > 1:
                raise RuntimeError("PRIVATE EVIL VALUE")
            return timedelta(hours=-8)

        def dst(self, dt: datetime | None) -> timedelta | None:
            return timedelta(0)

    custom = datetime(2026, 1, 1, tzinfo=OneCallTimezone())
    tampered = case().model_copy(update={"forecast_at": custom})
    result = evaluate([tampered], cutoff=CUTOFF)
    assert result.count == 1
    assert calls == 1


def test_constructed_case_with_hostile_timezone_is_denied_without_detail() -> None:
    class HostileTimezone(tzinfo):
        def utcoffset(self, dt: datetime | None) -> timedelta | None:
            raise RuntimeError("PRIVATE EVIL VALUE")

        def dst(self, dt: datetime | None) -> timedelta | None:
            return timedelta(0)

    original = case()
    constructed = EvaluationCase.model_construct(
        **{**original.__dict__, "resolved_at": datetime(2026, 1, 3, tzinfo=HostileTimezone())}
    )
    with pytest.raises(EvaluationError, match="invalid evaluation case timestamp") as exc:
        evaluate([constructed], cutoff=CUTOFF)
    assert "PRIVATE EVIL VALUE" not in str(exc.value)


@given(
    st.floats(min_value=0, max_value=1, allow_nan=False, allow_infinity=False), st.integers(0, 1)
)
def test_brier_bounds_and_complement_symmetry(probability: float, outcome: int) -> None:
    original = evaluate([case(probability=probability, outcome=outcome)], cutoff=CUTOFF)
    complement = evaluate([case(probability=1 - probability, outcome=1 - outcome)], cutoff=CUTOFF)
    assert 0.0 <= original.brier <= 1.0
    assert original.brier == pytest.approx(complement.brier)
    assert -1.0 <= original.brier_improvement <= 1.0


@given(
    st.lists(
        st.floats(min_value=0, max_value=1, allow_nan=False, allow_infinity=False),
        min_size=1,
        max_size=30,
    )
)
def test_baseline_identity_implies_zero_improvement(probabilities: list[float]) -> None:
    sample = [
        case(case_id=f"case-{i}", probability=p, baseline_probability=p, outcome=i % 2)
        for i, p in enumerate(probabilities)
    ]
    result = evaluate(sample, cutoff=CUTOFF)
    assert result.brier_improvement == 0.0
    assert result.log_loss == result.baseline_log_loss
