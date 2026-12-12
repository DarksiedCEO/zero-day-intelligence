"""Owned PostgreSQL completion dispatch with privately supplied synthetic labels."""

import json

import pytest

from zero_day.completion_dispatch import (
    CompletionDispatcher,
    CompletionDispatchHeld,
    _payload,
)
from zero_day.job_queue import JobQueue, JobStatus, QueueConflict
from zero_day.policy import Capability, PolicyDenied
from zero_day.source_completion import SourceCompletion
from zero_day.source_controller import SourceController
from zero_day.source_evaluation import SourceEvaluator

KEY = b"laboratory-test-key-only-32-bytes!!"
pytest_plugins = ("integration.postgres.test_source_completion",)


def dispatcher(lab) -> tuple[JobQueue, CompletionDispatcher]:
    queue = JobQueue(lab.config, schema=lab.schema)
    return queue, CompletionDispatcher(
        queue, lab.service, clock=lambda: lab.clock[0], binding_key=KEY
    )


def test_exact_durable_completion_precedes_queue_ack(build):
    lab = build(probability=0.5)
    queue, dispatch = dispatcher(lab)
    queued = dispatch.enqueue(lab.request, principals=lab.grants)
    assert queued.status is JobStatus.QUEUED and queued.max_attempts == 1
    assert "outcomes" not in queued.payload_json and "case-00" not in queued.payload_json
    completed = dispatch.run_once(lab.request, "worker", principals=lab.grants)
    assert completed is not None and completed.status is JobStatus.SUCCEEDED
    result = json.loads(completed.result_json or "{}")
    assert result["status"] == "NO_DISCOVERY" and result["certification"] == "HELD"
    assert "outcomes" not in completed.result_json and "case-00" not in completed.result_json
    reopened = SourceCompletion(
        SourceController(lab.ledger, lab.gate, lab.preparation._sandbox),
        SourceEvaluator(lab.gate, resolution_authority=lab.ra, scoring_authority=lab.sc),
    )
    historical = reopened.historical_completion(lab.request, principals=lab.grants)
    assert len(historical.stage_history) == 7
    assert result["ledger_head_sha256"] == historical.ledger_head_sha256
    assert dispatch.run_once(lab.request, "worker", principals=lab.grants) is None
    with pytest.raises(QueueConflict):
        queue.retry("t", "m", "source-completion")


def test_missing_grant_does_not_claim_job(build):
    lab = build(probability=0.5)
    queue, dispatch = dispatcher(lab)
    dispatch.enqueue(lab.request, principals=lab.grants)
    grants = {cap: grant for cap, grant in lab.grants.items() if cap is not Capability.CHALLENGE}
    try:
        dispatch.run_once(lab.request, "worker", principals=grants)
    except PolicyDenied as exc:
        assert str(exc) == "required completion capability missing"
    except Exception as exc:
        pytest.fail(f"wrong exception before claim: {type(exc).__name__}", pytrace=False)
    else:
        pytest.fail("missing grant was accepted before claim", pytrace=False)
    existing = queue.enqueue("t", "m", "source-completion", _payload(lab.request, KEY))
    assert existing.status is JobStatus.QUEUED and existing.attempts == 0


def test_completion_claim_does_not_charge_another_mission_job(build):
    lab = build(probability=0.5)
    queue, dispatch = dispatcher(lab)
    unrelated = {"kind": "other-controller-job"}
    queue.enqueue("t", "m", "aaa-unrelated", unrelated, max_attempts=1)
    dispatch.enqueue(lab.request, principals=lab.grants)
    completed = dispatch.run_once(lab.request, "worker", principals=lab.grants)
    assert completed is not None and completed.status is JobStatus.SUCCEEDED
    original = queue.enqueue("t", "m", "aaa-unrelated", unrelated, max_attempts=1)
    assert original.status is JobStatus.QUEUED and original.attempts == 0


def test_wrong_outcomes_binding_never_completes(build):
    lab = build(probability=0.5)
    queue, dispatch = dispatcher(lab)
    dispatch.enqueue(lab.request, principals=lab.grants)
    original = lab.request.outcomes.outcomes[0]
    changed = lab.request.model_copy(
        update={
            "outcomes": lab.request.outcomes.model_copy(
                update={
                    "outcomes": (
                        original.model_copy(update={"outcome": 0}),
                        *lab.request.outcomes.outcomes[1:],
                    )
                }
            )
        }
    )
    with pytest.raises(CompletionDispatchHeld):
        dispatch.run_once(changed, "worker", principals=lab.grants)
    assert len(lab.ledger.history("t", "m")) == 3
    with pytest.raises(QueueConflict):
        queue.retry("t", "m", "source-completion")


def test_missing_binding_key_holds_before_source_completion(build):
    lab = build(probability=0.5)
    queue, dispatch = dispatcher(lab)
    dispatch.enqueue(lab.request, principals=lab.grants)
    wrong_key = CompletionDispatcher(
        queue, lab.service, clock=lambda: lab.clock[0], binding_key=b"B" * 32
    )
    with pytest.raises(CompletionDispatchHeld):
        wrong_key.run_once(lab.request, "worker", principals=lab.grants)
    assert len(lab.ledger.history("t", "m")) == 3


def test_wrong_preparation_checkpoint_is_denied_before_claim(build):
    lab = build(probability=0.5)
    queue, dispatch = dispatcher(lab)
    dispatch.enqueue(lab.request, principals=lab.grants)
    wrong = lab.request.model_copy(update={"checkpoint_sha256": "0" * 64})
    with pytest.raises(ValueError, match="durable preparation differs"):
        dispatch.run_once(wrong, "worker", principals=lab.grants)
    existing = queue.enqueue("t", "m", "source-completion", _payload(lab.request, KEY))
    assert existing.status is JobStatus.QUEUED and existing.attempts == 0


def test_lost_ack_is_held_for_manual_reconciliation(build, monkeypatch):
    lab = build(probability=0.5)
    queue, dispatch = dispatcher(lab)
    dispatch.enqueue(lab.request, principals=lab.grants)
    original = queue.complete

    def committed_then_lost(*args, **kwargs):
        original(*args, **kwargs)
        raise OSError("simulated lost acknowledgement")

    monkeypatch.setattr(queue, "complete", committed_then_lost)
    with pytest.raises(CompletionDispatchHeld):
        dispatch.run_once(lab.request, "worker", principals=lab.grants)
    assert len(lab.ledger.history("t", "m")) == 7
    assert (
        queue.enqueue("t", "m", "source-completion", _payload(lab.request, KEY)).status
        is JobStatus.SUCCEEDED
    )


def test_corrupt_historical_completion_cannot_be_acknowledged(build, monkeypatch):
    lab = build(probability=0.5)
    queue, dispatch = dispatcher(lab)
    dispatch.enqueue(lab.request, principals=lab.grants)
    original = lab.service.historical_completion

    def corrupt(*args, **kwargs):
        packet = original(*args, **kwargs)
        return packet.model_copy(update={"ledger_head_sha256": "0" * 64})

    monkeypatch.setattr(lab.service, "historical_completion", corrupt)
    with pytest.raises(CompletionDispatchHeld):
        dispatch.run_once(lab.request, "worker", principals=lab.grants)
    assert len(lab.ledger.history("t", "m")) == 7
    pending = queue.enqueue("t", "m", "source-completion", _payload(lab.request, KEY))
    assert pending.status is JobStatus.RUNNING and pending.attempts == 1
