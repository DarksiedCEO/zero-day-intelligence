"""Compose two one-attempt dispatches over one owned synthetic PostgreSQL mission."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from zero_day.completion_dispatch import CompletionDispatcher
from zero_day.contracts import Hypothesis, Mission
from zero_day.controller import laboratory_principals
from zero_day.durable_source_gate import DurableSourceGate
from zero_day.evidence import EvidenceAuthority
from zero_day.forecast_book import (
    CaseProbability,
    OutcomeBundle,
    ResolutionAuthority,
    ResolvedOutcome,
    ScoringAuthority,
    SubmissionAuthority,
)
from zero_day.isolated_synthesis import IsolatedSynthesizer
from zero_day.isolation import SandboxRunner
from zero_day.job_queue import JobQueue, JobStatus, QueueConflict
from zero_day.ledger import Stage
from zero_day.postgres import PostgresLedger
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.preparation_dispatch import PreparationDispatcher
from zero_day.source_completion import SourceCompletion, SourceCompletionRequest
from zero_day.source_controller import SourceController, SourcePreparationRequest
from zero_day.source_evaluation import SourceEvaluator
from zero_day.source_gate import ObservationRef, SourceManifest
from zero_day.source_import import SourceImporter

NOW = datetime(2026, 11, 29, 10, tzinfo=UTC)
RAW = (
    b'{"format_version":1,"synthetic":true,"statement":"public signal",'
    b'"value":0.5,"baseline_probability":0.5}'
)
KEY = b"synthetic-test-binding-key-32-bytes!!"


def test_queued_preparation_then_queued_completion(pg_config, monkeypatch):
    schema = "genesis_" + uuid4().hex
    clock = [NOW]
    ea, sa, ra, sc = (
        EvidenceAuthority(),
        SubmissionAuthority(),
        ResolutionAuthority(),
        ScoringAuthority(),
    )
    evidence = PostgresEvidenceLedger(pg_config, schema=schema, authority=ea)
    book = PostgresForecastBook(
        pg_config,
        schema=schema,
        submission_authority=sa,
        resolution_authority=ra,
        scoring_authority=sc,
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
        cutoff=NOW + timedelta(seconds=1),
        max_steps=7,
        max_generations=1,
        max_candidates=3,
    )
    grants = laboratory_principals(mission, now=NOW)
    source = SourcePreparationRequest(
        format_version=3,
        mission=mission,
        manifest=SourceManifest(refs=(ObservationRef.from_binding(gate.scope, bound),)),
        baseline_name="half",
        baseline=tuple(
            CaseProbability(case_id=f"case-{i:02}", probability=0.5) for i in range(24)
        ),
    )
    ledger = PostgresLedger(pg_config, schema=schema)
    controller = SourceController(ledger, gate, SandboxRunner())
    queue = JobQueue(pg_config, schema=schema)
    prepare = PreparationDispatcher(queue, controller, clock=lambda: clock[0])
    monkeypatch.setattr(
        IsolatedSynthesizer,
        "_synthesize",
        lambda *a, **kw: (
            Hypothesis(
                hypothesis_id="h",
                observation_ids=("observation",),
                statement="public",
                probability=0.5,
            ),
        ),
    )
    preparation_job = prepare.enqueue(source, principals=grants)
    assert preparation_job.status is JobStatus.QUEUED
    frozen_job = prepare.run_once(source, "preparation-worker", principals=grants)
    assert frozen_job is not None and frozen_job.status is JobStatus.SUCCEEDED
    assert [event.stage for event in ledger.history("tenant", "mission")] == [
        Stage.STARTED, Stage.SCOUTED, Stage.SYNTHESIZED
    ]
    prepared = controller.historical(source, principals=grants)
    assert json.loads(frozen_job.result_json or "{}") == {
        "status": "FROZEN",
        "definition_sha256": prepared.definition_sha256,
        "checkpoint_sha256": prepared.checkpoint_sha256,
        "admission_sha256": prepared.admission.admission_sha256,
        "certification": "HELD",
    }

    monkeypatch.setattr(
        IsolatedSynthesizer,
        "_synthesize",
        lambda *a, **kw: pytest.fail("worker called during completion"),
    )
    clock[0] = mission.cutoff + timedelta(seconds=1)
    outcomes = OutcomeBundle(
        tenant_id="tenant",
        mission_id="mission",
        forecast_sha256=prepared.admission.receipt.forecast_sha256,
        outcomes=tuple(
            ResolvedOutcome(case_id=b.case_id, outcome=1, resolved_at=clock[0])
            for b in source.baseline
        ),
    )
    request = SourceCompletionRequest(
        format_version=3,
        preparation=source,
        definition_sha256=prepared.definition_sha256,
        checkpoint_sha256=prepared.checkpoint_sha256,
        admission_sha256=prepared.admission.admission_sha256,
        outcomes=outcomes,
    )
    service = SourceCompletion(
        controller,
        SourceEvaluator(gate, resolution_authority=ra, scoring_authority=sc),
    )
    complete = CompletionDispatcher(
        queue, service, clock=lambda: clock[0], binding_key=KEY
    )
    completion_job = complete.enqueue(request, principals=grants)
    assert completion_job.status is JobStatus.QUEUED and completion_job.max_attempts == 1
    assert "outcomes" not in completion_job.payload_json
    assert "case-00" not in completion_job.payload_json
    terminal_job = complete.run_once(request, "completion-worker", principals=grants)
    assert terminal_job is not None and terminal_job.status is JobStatus.SUCCEEDED
    result = json.loads(terminal_job.result_json or "{}")
    assert result["status"] == "NO_DISCOVERY" and result["certification"] == "HELD"
    assert "outcomes" not in terminal_job.result_json and "case-00" not in terminal_job.result_json
    history = ledger.history("tenant", "mission")
    assert len(history) == 7 and [event.stage for event in history] == [
        Stage.STARTED, Stage.SCOUTED, Stage.SYNTHESIZED, Stage.EXPERIMENTED,
        Stage.CHALLENGED, Stage.ARBITRATED, Stage.NO_DISCOVERY,
    ]
    durable = service.historical_completion(request, principals=grants)
    assert durable.ledger_head_sha256 == result["ledger_head_sha256"]
    assert complete.run_once(request, "completion-worker", principals=grants) is None
    with pytest.raises(QueueConflict):
        queue.retry("tenant", "mission", "source-preparation")
    with pytest.raises(QueueConflict):
        queue.retry("tenant", "mission", "source-completion")
