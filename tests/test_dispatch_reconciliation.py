"""Reconciliation labels never authorize a retry or certification."""

from zero_day.dispatch_reconciliation import _report
from zero_day.job_queue import Job, JobStatus


def test_consistent_requires_exact_success_and_both_receipts():
    job = Job(
        "tenant", "mission", "source-preparation", "{}", 1, 1, JobStatus.SUCCEEDED, "{}", None
    )
    accepted = _report("PREPARATION", "OBSERVED", job, True, True, True)
    assert accepted.state == "OBSERVED_CONSISTENT" and accepted.certification == "HELD"
    for status, payload, durable, result in (
        (JobStatus.RUNNING, True, True, True),
        (JobStatus.SUCCEEDED, False, True, True),
        (JobStatus.SUCCEEDED, True, False, True),
        (JobStatus.SUCCEEDED, True, True, False),
    ):
        changed = Job("tenant", "mission", "source-preparation", "{}", 1, 1, status, "{}", None)
        assert (
            _report("PREPARATION", "OBSERVED", changed, payload, durable, result).state
            == "REQUIRES_OPERATOR"
        )
    assert _report("PREPARATION", "UNKNOWN", None, None, False, None).state == "REQUIRES_OPERATOR"
