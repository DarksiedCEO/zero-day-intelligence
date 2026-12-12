from datetime import UTC, datetime

import pytest

from zero_day.job_queue import (
    MAX_JOB_JSON_BYTES,
    Job,
    JobLease,
    JobQueue,
    JobStatus,
    _payload,
    _scope,
    _time,
)


def test_required_job_id_cannot_be_omitted_with_none():
    _scope("t", "m")
    with pytest.raises(ValueError):
        _scope("t", "m", None)
    with pytest.raises(ValueError):
        Job("t", "m", None, "{}", 1, 0, JobStatus.QUEUED, None, None)
    # An uninitialized queue has no connection; validation must precede any I/O.
    with pytest.raises(ValueError):
        JobQueue.__new__(JobQueue).enqueue("t", "m", None, {})


def test_payload_is_finite_canonical_and_bounded():
    assert _payload({"b": 2, "a": 1}) == '{"a":1,"b":2}'
    for value in ({"x": float("nan")}, {"x": float("inf")}, {"x": "a" * 65536}, []):
        with pytest.raises(ValueError):
            _payload(value)


def test_timestamp_requires_aware_and_normalizes_utc():
    with pytest.raises(ValueError):
        _time(datetime(2026, 1, 1))
    assert _time(datetime(2026, 1, 1, tzinfo=UTC)).tzinfo is UTC


def test_models_are_frozen():
    job = Job("t", "m", "j", "{}", 1, 1, JobStatus.RUNNING, None, None)
    with pytest.raises(AttributeError):
        job.status = JobStatus.RUNNING
    lease = JobLease(job, "worker", "token", 1, datetime(2026, 1, 1, tzinfo=UTC))
    with pytest.raises(AttributeError):
        lease.token = "replacement"  # noqa: S105


def test_models_reject_coercion_and_invalid_json():
    with pytest.raises(ValueError):
        Job("t", "m", "j", "{}", True, 0, JobStatus.QUEUED, None, None)
    with pytest.raises(ValueError):
        Job("t", "m", "j", "[]", 1, 0, JobStatus.QUEUED, None, None)
    job = Job("t", "m", "j", "{}", 1, 1, JobStatus.RUNNING, None, None)
    with pytest.raises(ValueError):
        JobLease(job, "worker", "token", True, datetime(2026, 1, 1, tzinfo=UTC))


def test_stored_model_rejects_oversized_json_before_parsing(monkeypatch):
    def unexpected_parse(_encoded):
        pytest.fail("oversized stored JSON reached parser")

    with monkeypatch.context() as guard:
        guard.setattr("zero_day.job_queue.json.loads", unexpected_parse)
        with pytest.raises(ValueError, match="invalid canonical job JSON"):
            Job("t", "m", "j", "x" * (MAX_JOB_JSON_BYTES + 1),
                1, 0, JobStatus.QUEUED, None, None)


def test_payload_rejects_non_json_python_values():
    for payload in ({1: "value"}, {"nested": {1: "value"}}, {"x": (1, 2)}):
        with pytest.raises(ValueError):
            _payload(payload)
