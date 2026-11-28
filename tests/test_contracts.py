from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from zero_day.contracts import EvidenceState, Hypothesis, Mission, Observation, Outcome


def mission(**changes: object) -> Mission:
    values: dict[str, object] = {
        "mission_id": "mission_1",
        "tenant_id": "tenant-1",
        "cutoff": datetime(2026, 1, 1, tzinfo=UTC),
    }
    return Mission.model_validate(values | changes)


def observation(**changes: object) -> Observation:
    values: dict[str, object] = {
        "observation_id": "obs1",
        "source_sha256": "a" * 64,
        "observed_at": datetime(2025, 1, 1, tzinfo=UTC),
        "statement": "Measured signal",
        "value": 0.4,
        "baseline_probability": 0.5,
    }
    return Observation.model_validate(values | changes)


def hypothesis(**changes: object) -> Hypothesis:
    values: dict[str, object] = {
        "hypothesis_id": "hyp1",
        "observation_ids": ("obs1",),
        "statement": "The signal predicts the outcome",
        "probability": 0.6,
    }
    return Hypothesis.model_validate(values | changes)


def test_mission_has_bounded_defaults() -> None:
    m = mission()
    assert (m.max_steps, m.max_candidates, m.max_generations, m.max_counterqueries) == (16, 8, 3, 3)


@pytest.mark.parametrize(
    "field,limit",
    [
        ("max_steps", 32),
        ("max_candidates", 8),
        ("max_generations", 3),
    ],
)
@given(value=st.integers())
def test_work_limits_reject_outside_bounds(field: str, limit: int, value: int) -> None:
    if 1 <= value <= limit:
        assert getattr(mission(**{field: value}), field) == value
    else:
        with pytest.raises(ValidationError):
            mission(**{field: value})


@given(value=st.integers())
def test_counterquery_limit_allows_zero_but_not_unbounded_queries(value: int) -> None:
    if 0 <= value <= 3:
        assert mission(max_counterqueries=value).max_counterqueries == value
    else:
        with pytest.raises(ValidationError):
            mission(max_counterqueries=value)


@pytest.mark.parametrize("identifier", ["", "a" * 65, "tenant/other", "é", "a.b", "a\n"])
def test_identifiers_reject_ambiguous_or_unsafe_forms(identifier: str) -> None:
    with pytest.raises(ValidationError):
        mission(mission_id=identifier)
    with pytest.raises(ValidationError):
        observation(observation_id=identifier)
    with pytest.raises(ValidationError):
        hypothesis(observation_ids=(identifier,))


@pytest.mark.parametrize(
    "changes",
    [
        {"max_steps": "16"},
        {"max_steps": True},
        {"cutoff": "2026-01-01T00:00:00Z"},
        {"cutoff": datetime(2026, 1, 1)},
        {"tenant_id": 1},
        {"privileged": True},
    ],
)
def test_mission_rejects_coercion_naive_time_and_extra_authority(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        mission(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"source_sha256": "a" * 63},
        {"source_sha256": "z" * 64},
        {"value": float("nan")},
        {"value": float("inf")},
        {"value": "0.4"},
        {"baseline_probability": -0.1},
        {"baseline_probability": 1.1},
        {"baseline_probability": float("nan")},
        {"observed_at": datetime(2025, 1, 1)},
        {"statement": ""},
        {"statement": "x" * 4097},
        {"outcome": True},
        {"evidence_state": EvidenceState.REPLICATED},
    ],
)
def test_observation_rejects_invalid_measurements_and_trusted_labels(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        observation(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"observation_ids": ()},
        {"observation_ids": ("obs1", "obs1")},
        {"observation_ids": tuple(f"obs{i}" for i in range(65))},
        {"observation_ids": ["obs1"]},
        {"probability": -0.1},
        {"probability": 1.1},
        {"probability": float("nan")},
        {"probability": float("inf")},
        {"probability": "0.6"},
        {"statement": ""},
        {"statement": "x" * 4097},
        {"hypothesis_id": "x/y"},
        {"trusted": True},
    ],
)
def test_hypothesis_requires_unique_bounded_support_and_valid_prediction(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        hypothesis(**changes)


@given(probability=st.floats(min_value=0, max_value=1, allow_nan=False))
def test_probability_contract_accepts_entire_closed_interval(probability: float) -> None:
    assert observation(baseline_probability=probability).baseline_probability == probability
    assert hypothesis(probability=probability).probability == probability


def test_frozen_models_cannot_be_promoted_or_mutated() -> None:
    with pytest.raises(ValidationError):
        mission().max_steps = 32
    with pytest.raises(ValidationError):
        observation().value = 1.0
    with pytest.raises(ValidationError):
        hypothesis().probability = 1.0


def test_all_required_evidence_and_failure_states_are_representable() -> None:
    for state in (
        "RAW",
        "PROVENANCE_RESOLVED",
        "SOURCE_REPORTED",
        "SPAN_SUPPORTED",
        "CORROBORATED",
        "COMPUTED",
        "EXPERIMENTALLY_SUPPORTED",
        "REPLICATED",
        "INFERRED",
        "HYPOTHESIS",
        "CREATIVE",
        "CONTESTED",
        "STALE",
        "RETRACTED",
        "UNKNOWN",
        "REJECTED",
    ):
        assert EvidenceState(state).value == state
    for outcome in ("UNKNOWN", "HELD", "FAILED", "NO_DISCOVERY"):
        assert Outcome(outcome).value == outcome
