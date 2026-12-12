"""Read-only observations of ambiguous one-attempt dispatches on owned PostgreSQL."""

import pytest

from zero_day.completion_dispatch import CompletionDispatcher, CompletionDispatchHeld
from zero_day.dispatch_reconciliation import reconcile_completion, reconcile_preparation
from zero_day.job_queue import JobQueue, JobStatus
from zero_day.policy import Capability, PolicyDenied
from zero_day.preparation_dispatch import PreparationDispatchHeld

pytest_plugins = (
    "integration.postgres.test_preparation_dispatch",
    "integration.postgres.test_source_completion",
)
KEY = b"private-synthetic-test-key-32-bytes!!"


def test_preparation_snapshots_and_committed_unacked_state(lab, monkeypatch):
    args = dict(principals=lab.grants, clock=lambda: lab.clock[0])
    absent = reconcile_preparation(lab.queue, lab.controller, lab.request, **args)
    assert absent.queue_observation == "ABSENT"
    assert absent.durable_observation == "UNKNOWN"
    assert absent.state == "REQUIRES_OPERATOR"
    lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    queued = reconcile_preparation(lab.queue, lab.controller, lab.request, **args)
    assert queued.queue_status is JobStatus.QUEUED and queued.attempts == 0
    assert queued.payload_matches is True and queued.durable_observation == "UNKNOWN"

    def lost_before_ack(*_args, **_kwargs):
        raise OSError("simulated missing acknowledgement")

    monkeypatch.setattr(lab.queue, "complete", lost_before_ack)
    with pytest.raises(PreparationDispatchHeld):
        lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    snapshot = reconcile_preparation(lab.queue, lab.controller, lab.request, **args)
    assert snapshot.queue_status is JobStatus.RUNNING and snapshot.attempts == 1
    assert snapshot.payload_matches is True and snapshot.durable_observation == "CONFIRMED"
    assert snapshot.result_matches is None and snapshot.state == "REQUIRES_OPERATOR"
    assert lab.queue.inspect("tenant", "mission", "source-preparation").status is JobStatus.RUNNING


def test_preparation_lost_response_after_ack_is_only_consistent_snapshot(lab, monkeypatch):
    lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    original = lab.queue.complete

    def lost_after_ack(*args, **kwargs):
        original(*args, **kwargs)
        raise OSError("simulated lost response")

    monkeypatch.setattr(lab.queue, "complete", lost_after_ack)
    with pytest.raises(PreparationDispatchHeld):
        lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    observed = reconcile_preparation(
        lab.queue,
        lab.controller,
        lab.request,
        principals=lab.grants,
        clock=lambda: lab.clock[0],
    )
    assert observed.state == "OBSERVED_CONSISTENT"
    assert observed.queue_status is JobStatus.SUCCEEDED
    assert observed.payload_matches is True and observed.result_matches is True
    assert observed.certification == "HELD"


def test_mismatched_preparation_queue_payload_requires_operator(lab):
    lab.queue.enqueue(
        "tenant",
        "mission",
        "source-preparation",
        {"format_version": 1, "kind": "wrong"},
        max_attempts=1,
    )
    observed = reconcile_preparation(
        lab.queue,
        lab.controller,
        lab.request,
        principals=lab.grants,
        clock=lambda: lab.clock[0],
    )
    assert observed.queue_observation == "OBSERVED"
    assert observed.payload_matches is False
    assert observed.durable_observation == "UNKNOWN"
    assert observed.state == "REQUIRES_OPERATOR"


def test_completion_snapshot_requires_external_key_and_original_history(build):
    lab = build(probability=0.5)
    queue = JobQueue(lab.config, schema=lab.schema)
    dispatcher = CompletionDispatcher(
        queue, lab.service, clock=lambda: lab.clock[0], binding_key=KEY
    )
    dispatcher.enqueue(lab.request, principals=lab.grants)
    args = dict(principals=lab.grants, clock=lambda: lab.clock[0])
    pending = reconcile_completion(queue, lab.service, lab.request, binding_key=KEY, **args)
    assert pending.queue_status is JobStatus.QUEUED and pending.payload_matches is True
    assert pending.durable_observation == "UNKNOWN" and pending.state == "REQUIRES_OPERATOR"
    wrong = reconcile_completion(queue, lab.service, lab.request, binding_key=b"B" * 32, **args)
    assert wrong.payload_matches is False and wrong.state == "REQUIRES_OPERATOR"
    dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    observed = reconcile_completion(queue, lab.service, lab.request, binding_key=KEY, **args)
    assert observed.state == "OBSERVED_CONSISTENT"
    assert observed.queue_status is JobStatus.SUCCEEDED and observed.attempts == 1
    assert observed.durable_observation == "CONFIRMED" and observed.result_matches is True
    assert observed.certification == "HELD"


def test_completion_committed_unacked_and_missing_observation_grant(build, monkeypatch):
    lab = build(probability=0.5)
    queue = JobQueue(lab.config, schema=lab.schema)
    dispatcher = CompletionDispatcher(
        queue, lab.service, clock=lambda: lab.clock[0], binding_key=KEY
    )
    dispatcher.enqueue(lab.request, principals=lab.grants)
    denied = {cap: grant for cap, grant in lab.grants.items() if cap is not Capability.OBSERVE}
    with pytest.raises(PolicyDenied):
        reconcile_completion(
            queue,
            lab.service,
            lab.request,
            principals=denied,
            clock=lambda: lab.clock[0],
            binding_key=KEY,
        )
    assert queue.inspect("t", "m", "source-completion").status is JobStatus.QUEUED

    def lost_before_ack(*_args, **_kwargs):
        raise OSError("simulated missing acknowledgement")

    monkeypatch.setattr(queue, "complete", lost_before_ack)
    with pytest.raises(CompletionDispatchHeld):
        dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    observed = reconcile_completion(
        queue,
        lab.service,
        lab.request,
        principals=lab.grants,
        clock=lambda: lab.clock[0],
        binding_key=KEY,
    )
    assert observed.queue_status is JobStatus.RUNNING and observed.attempts == 1
    assert observed.durable_observation == "CONFIRMED"
    assert observed.result_matches is None and observed.state == "REQUIRES_OPERATOR"


def test_queue_success_alone_does_not_confirm_source_completion(build):
    lab = build(probability=0.5)
    queue = JobQueue(lab.config, schema=lab.schema)
    dispatcher = CompletionDispatcher(
        queue, lab.service, clock=lambda: lab.clock[0], binding_key=KEY
    )
    dispatcher.enqueue(lab.request, principals=lab.grants)
    lease = queue.claim("t", "m", "wrong-controller", now=lab.clock[0], job_id="source-completion")
    assert lease is not None
    forged = queue.complete(lease, result={"status": "NO_DISCOVERY"}, now=lab.clock[0])
    assert forged.status is JobStatus.SUCCEEDED
    observed = reconcile_completion(
        queue,
        lab.service,
        lab.request,
        principals=lab.grants,
        clock=lambda: lab.clock[0],
        binding_key=KEY,
    )
    assert observed.queue_status is JobStatus.SUCCEEDED
    assert observed.durable_observation == "UNKNOWN"
    assert observed.result_matches is None and observed.state == "REQUIRES_OPERATOR"
