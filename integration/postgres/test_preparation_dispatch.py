"""Real owned PostgreSQL preparation dispatch with a public synthetic source."""

import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from zero_day.contracts import Mission
from zero_day.controller import laboratory_principals
from zero_day.durable_source_gate import DurableSourceGate
from zero_day.evidence import EvidenceAuthority
from zero_day.forecast_book import (
    CaseProbability,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
)
from zero_day.isolation import SandboxRunner
from zero_day.job_queue import JobQueue, JobStatus, QueueConflict
from zero_day.ledger import LedgerConflict, Stage, canonical
from zero_day.policy import Capability, PolicyDenied
from zero_day.postgres import PostgresLedger
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.preparation_dispatch import (
    PreparationDispatcher,
    PreparationDispatchHeld,
    _payload,
)
from zero_day.source_controller import SourceController, SourcePreparationRequest
from zero_day.source_gate import EvidenceScope, ObservationRef, SourceManifest
from zero_day.source_import import SourceImporter

NOW = datetime(2026, 11, 29, 12, 0, 0, tzinfo=UTC)
RAW = (
    b'{"format_version":1,"synthetic":true,"statement":"public",'
    b'"value":0.8,"baseline_probability":0.5}'
)


@pytest.fixture
def lab(pg_config):
    schema = "genesis_" + uuid4().hex
    clock = [NOW]
    ea, sa = EvidenceAuthority(), SubmissionAuthority()
    evidence = PostgresEvidenceLedger(pg_config, schema=schema, authority=ea)
    book = PostgresForecastBook(
        pg_config,
        schema=schema,
        submission_authority=sa,
        resolution_authority=ResolutionAuthority(),
        scoring_authority=ScoringAuthority(),
    )
    gate = DurableSourceGate(
        evidence, book, evidence_authority=ea, submission_authority=sa, clock=lambda: clock[0]
    )
    bound = SourceImporter(evidence, clock=lambda: clock[0]).import_bound_bytes(
        "source", "tenant", "observation", RAW, hashlib.sha256(RAW).hexdigest(), authority=ea
    )
    mission = Mission(
        tenant_id="tenant",
        mission_id="mission",
        cutoff=NOW + timedelta(seconds=20),
        max_steps=3,
        max_generations=1,
        max_candidates=3,
        max_counterqueries=0,
    )
    request = SourcePreparationRequest(
        format_version=3,
        mission=mission,
        manifest=SourceManifest(refs=(ObservationRef.from_binding(gate.scope, bound),)),
        baseline_name="public-half",
        baseline=(CaseProbability(case_id="case", probability=0.5),),
    )
    ledger = PostgresLedger(pg_config, schema=schema)
    controller = SourceController(ledger, gate, SandboxRunner())
    queue = JobQueue(pg_config, schema=schema)
    dispatcher = PreparationDispatcher(queue, controller, clock=lambda: clock[0])
    return SimpleNamespace(
        clock=clock,
        request=request,
        grants=laboratory_principals(mission, now=NOW),
        ledger=ledger,
        controller=controller,
        queue=queue,
        dispatcher=dispatcher,
        config=pg_config,
        schema=schema,
        gate=gate,
    )


def test_dispatch_ack_only_after_durable_frozen_checkpoint(lab):
    enqueued = lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    assert enqueued.status is JobStatus.QUEUED and enqueued.max_attempts == 1
    completed = lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    assert completed is not None and completed.status is JobStatus.SUCCEEDED
    assert completed.result_json is not None
    result = json.loads(completed.result_json)
    assert result["status"] == "FROZEN" and result["certification"] == "HELD"
    history = lab.ledger.history("tenant", "mission")
    assert [event.stage for event in history] == [Stage.STARTED, Stage.SCOUTED, Stage.SYNTHESIZED]
    reopened = SourceController(
        PostgresLedger(lab.config, schema=lab.schema), lab.gate, SandboxRunner()
    )
    durable = reopened.historical(lab.request, principals=lab.grants)
    assert result["checkpoint_sha256"] == durable.checkpoint_sha256
    assert result["admission_sha256"] == durable.admission.admission_sha256
    assert lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants) is None
    with pytest.raises(QueueConflict):
        lab.queue.retry("tenant", "mission", "source-preparation")


def test_preparation_dispatch_does_not_charge_unrelated_job(lab):
    lab.queue.enqueue("tenant", "mission", "aaa-unrelated", {"kind": "other"})
    lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    completed = lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    assert completed is not None and completed.status is JobStatus.SUCCEEDED
    unrelated = lab.queue.enqueue("tenant", "mission", "aaa-unrelated", {"kind": "other"})
    assert unrelated.status is JobStatus.QUEUED and unrelated.attempts == 0


@pytest.mark.parametrize("tamper", ["scope", "digest"])
def test_tampered_or_cross_scope_job_never_prepares(lab, tamper):
    payload = _payload(lab.request)
    if tamper == "scope":
        payload["request"]["mission"]["mission_id"] = "other"
    else:
        payload["definition_sha256"] = "0" * 64
    lab.queue.enqueue("tenant", "mission", "source-preparation", payload, max_attempts=1)
    with pytest.raises(PreparationDispatchHeld):
        lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    with pytest.raises(LedgerConflict, match="unknown mission"):
        lab.ledger.history("tenant", "mission")
    lab.clock[0] = NOW + timedelta(seconds=31)
    assert lab.queue.recover("tenant", "mission", now=lab.clock[0]) == 1
    with pytest.raises(QueueConflict):
        lab.queue.retry("tenant", "mission", "source-preparation")


def test_expired_lease_does_not_auto_redeliver(lab):
    lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    lease = lab.queue.claim("tenant", "mission", "other", now=NOW, lease_seconds=1)
    assert lease is not None
    lab.clock[0] = NOW + timedelta(seconds=1)
    assert lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants) is None
    with pytest.raises(LedgerConflict, match="unknown mission"):
        lab.ledger.history("tenant", "mission")
    with pytest.raises(QueueConflict):
        lab.queue.retry("tenant", "mission", "source-preparation")


def test_committed_preparation_with_ack_failure_requires_reconciliation(lab, monkeypatch):
    lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    original = lab.queue.complete

    def acknowledged_then_lost(*args, **kwargs):
        original(*args, **kwargs)
        raise OSError("simulated lost acknowledgement")

    monkeypatch.setattr(lab.queue, "complete", acknowledged_then_lost)
    with pytest.raises(PreparationDispatchHeld):
        lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    assert lab.controller.historical(lab.request, principals=lab.grants).status == "FROZEN"
    assert (
        lab.queue.enqueue("tenant", "mission", "source-preparation", _payload(lab.request)).status
        is JobStatus.SUCCEEDED
    )
    assert lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants) is None


def test_missing_grant_is_denied_before_queue_claim(lab):
    lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    grants = {cap: grant for cap, grant in lab.grants.items() if cap is not Capability.EXPERIMENT}
    try:
        lab.dispatcher.run_once(lab.request, "worker", principals=grants)
    except PolicyDenied as exc:
        assert str(exc) == "required preparation capability missing"
    except Exception as exc:
        pytest.fail(f"wrong exception before claim: {type(exc).__name__}", pytrace=False)
    else:
        pytest.fail("missing grant was accepted before claim", pytrace=False)
    queued = lab.queue.enqueue("tenant", "mission", "source-preparation", _payload(lab.request))
    assert queued.status is JobStatus.QUEUED and queued.attempts == 0


def test_wrong_source_owner_is_denied_before_queue_claim(lab):
    lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    original = lab.request.manifest.refs[0]
    other = original.model_copy(
        update={
            "scope": EvidenceScope(
                lab_id=original.scope.lab_id,
                database=original.scope.database,
                schema_name="genesis_other",
            )
        }
    )
    expected = lab.request.model_copy(update={"manifest": SourceManifest(refs=(other,))})
    with pytest.raises(ValueError, match="source owner differs"):
        lab.dispatcher.run_once(expected, "worker", principals=lab.grants)
    queued = lab.queue.enqueue("tenant", "mission", "source-preparation", _payload(lab.request))
    assert queued.status is JobStatus.QUEUED and queued.attempts == 0


def test_expired_mission_is_denied_before_queue_claim(lab):
    lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    lab.clock[0] = lab.request.mission.cutoff + timedelta(seconds=1)
    with pytest.raises(ValueError, match="freeze deadline expired"):
        lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    queued = lab.queue.enqueue("tenant", "mission", "source-preparation", _payload(lab.request))
    assert queued.status is JobStatus.QUEUED and queued.attempts == 0


def test_expired_lease_returned_by_claim_never_starts_preparation(lab, monkeypatch):
    lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    original = lab.queue.claim

    def claim_then_expire(*args, **kwargs):
        lease = original(*args, **kwargs)
        lab.clock[0] = NOW + timedelta(seconds=31)
        return lease

    monkeypatch.setattr(lab.queue, "claim", claim_then_expire)
    with pytest.raises(PreparationDispatchHeld):
        lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    with pytest.raises(LedgerConflict, match="unknown mission"):
        lab.ledger.history("tenant", "mission")
    assert lab.queue.recover("tenant", "mission", now=lab.clock[0]) == 1


def test_lease_expiring_after_durable_preparation_is_not_acknowledged(lab, monkeypatch):
    lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    original = lab.controller.historical

    def history_then_expire(*args, **kwargs):
        receipt = original(*args, **kwargs)
        lab.clock[0] = NOW + timedelta(seconds=31)
        return receipt

    monkeypatch.setattr(lab.controller, "historical", history_then_expire)
    with pytest.raises(PreparationDispatchHeld):
        lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    assert lab.queue.recover("tenant", "mission", now=lab.clock[0]) == 1
    held = lab.queue.enqueue("tenant", "mission", "source-preparation", _payload(lab.request))
    assert held.status is JobStatus.HELD and held.attempts == 1
    with pytest.raises(QueueConflict):
        lab.queue.retry("tenant", "mission", "source-preparation")


def test_faulty_ack_response_cannot_be_reported_as_dispatch_success(lab, monkeypatch):
    lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    original = lab.queue.complete

    def changed_response(*args, **kwargs):
        committed = original(*args, **kwargs)
        return replace(committed, result_json=canonical({"status": "FROZEN", "wrong": True}))

    monkeypatch.setattr(lab.queue, "complete", changed_response)
    with pytest.raises(PreparationDispatchHeld):
        lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    assert lab.controller.historical(lab.request, principals=lab.grants).status == "FROZEN"
    assert (
        lab.queue.enqueue("tenant", "mission", "source-preparation", _payload(lab.request)).status
        is JobStatus.SUCCEEDED
    )


def test_durable_confirmation_mismatch_leaves_attempt_unacknowledged(lab, monkeypatch):
    lab.dispatcher.enqueue(lab.request, principals=lab.grants)
    original = lab.controller.historical

    def mismatched(*args, **kwargs):
        return original(*args, **kwargs).model_copy(update={"checkpoint_sha256": "0" * 64})

    monkeypatch.setattr(lab.controller, "historical", mismatched)
    with pytest.raises(PreparationDispatchHeld):
        lab.dispatcher.run_once(lab.request, "worker", principals=lab.grants)
    assert [event.stage for event in lab.ledger.history("tenant", "mission")] == [
        Stage.STARTED,
        Stage.SCOUTED,
        Stage.SYNTHESIZED,
    ]
    lab.clock[0] = NOW + timedelta(seconds=31)
    assert lab.queue.recover("tenant", "mission", now=lab.clock[0]) == 1
