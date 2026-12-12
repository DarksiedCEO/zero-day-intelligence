from datetime import UTC, datetime, timedelta, tzinfo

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
from zero_day.ledger import canonical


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


def test_payload_keeps_canonical_bytes_at_exact_limit():
    value = {"x": "a" * (MAX_JOB_JSON_BYTES - len(canonical({"x": ""})))}
    assert _payload(value) == canonical(value)
    assert len(_payload(value).encode()) == MAX_JOB_JSON_BYTES
    with pytest.raises(ValueError, match="exceeds 64 KiB"):
        _payload({"x": value["x"] + "a"})


def test_payload_rejects_obvious_overlimit_inputs_before_encoder(monkeypatch):
    def unexpected_encode(self, value):
        pytest.fail("obvious overlimit payload reached JSON encoder")

    with monkeypatch.context() as guard:
        guard.setattr("zero_day.job_queue.json.JSONEncoder.iterencode", unexpected_encode)
        for value in ({"x": "a" * (MAX_JOB_JSON_BYTES + 1)},
                      {"x": [None] * (MAX_JOB_JSON_BYTES + 1)}):
            with pytest.raises(ValueError, match="exceeds 64 KiB"):
                _payload(value)


def test_payload_stops_incremental_encoding_before_large_result():
    with pytest.raises(ValueError, match="exceeds 64 KiB"):
        _payload({"x": [None] * 20_000})


def test_payload_matches_canonical_for_supported_nested_values():
    for value in (
        {"z": [None, True, False, -12, 1.25, "é", "\n"], "a": {}},
        {"nested": [{"x": "\u2028", "y": -0.0}], "empty": []},
    ):
        assert _payload(value) == canonical(value)


def test_timestamp_requires_aware_and_normalizes_utc():
    with pytest.raises(ValueError):
        _time(datetime(2026, 1, 1))
    assert _time(datetime(2026, 1, 1, tzinfo=UTC)).tzinfo is UTC


@pytest.mark.parametrize("fault", [TypeError, RuntimeError])
def test_faulty_timezone_clock_fails_closed_before_queue_io(fault):
    class BrokenTimezone(tzinfo):
        def utcoffset(self, dt):
            raise fault("untrusted timezone detail")

        def dst(self, dt):
            return timedelta(0)

    now = datetime(2026, 1, 1, tzinfo=BrokenTimezone())
    job = Job("t", "m", "j", "{}", 1, 1, JobStatus.RUNNING, None, None)
    queue = JobQueue.__new__(JobQueue)  # Any database access would fail here.
    for operation in (
        lambda: _time(now),
        lambda: JobLease(job, "worker", "token", 1, now),
        lambda: queue.claim("t", "m", "worker", now=now),
        lambda: queue.recover("t", "m", now=now),
    ):
        with pytest.raises(ValueError) as exc:
            operation()
        assert "untrusted timezone detail" not in str(exc.value)


def test_queue_timestamp_does_not_swallow_interrupt():
    class InterruptedTimezone(tzinfo):
        def utcoffset(self, dt):
            raise KeyboardInterrupt

        def dst(self, dt):
            return timedelta(0)

    with pytest.raises(KeyboardInterrupt):
        _time(datetime(2026, 1, 1, tzinfo=InterruptedTimezone()))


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
