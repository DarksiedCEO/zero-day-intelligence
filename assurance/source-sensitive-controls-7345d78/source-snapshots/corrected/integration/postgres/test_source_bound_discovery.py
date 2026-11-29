"""Compose the five laboratory primitives with real source, worker and forecast owners."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from zero_day.contracts import EvidenceState, Mission, Outcome
from zero_day.controller import laboratory_principals
from zero_day.durable_source_gate import DurableAdmission, DurableSourceGate
from zero_day.evidence import EvidenceAuthority, observation_digest
from zero_day.forecast_book import (
    CaseProbability,
    FrozenForecastBundle,
    OutcomeBundle,
    ResolutionAuthority,
    ResolvedOutcome,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
    outcome_digest,
    score_frozen,
)
from zero_day.isolated_synthesis import IsolatedSynthesizer
from zero_day.isolation import SandboxRunner
from zero_day.ledger import Stage, canonical
from zero_day.phased_controller import PhasedController, PreparationRequest, _SavedSynthesis
from zero_day.policy import Capability, authorize
from zero_day.postgres import PostgresLedger
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.primitives import CandidateResult, adversary, arbitrate, scout
from zero_day.source_evaluation import GuardedEvaluationReceipt, SourceEvaluator
from zero_day.source_gate import ObservationRef, SourceManifest
from zero_day.source_import import SourceImporter


def import_observations(importer, evidence, authority, gate, tenant, signal):
    receipts = []
    for i in range(24):
        source = canonical(
            {
                "format_version": 1,
                "synthetic": True,
                "statement": f"Public synthetic measurement {i:02}",
                "value": signal,
                "baseline_probability": 0.5,
            }
        ).encode()
        digest = hashlib.sha256(source).hexdigest()
        receipt = importer.import_bound_bytes(
            f"source-{i:02}", tenant, f"obs-{i:02}", source, digest, authority=authority
        )
        assert receipt.source_sha256 == receipt.observation.source_sha256 == digest
        assert receipt.observation_sha256 == observation_digest(receipt.observation)
        assert receipt.observation.observed_at == receipt.imported_at
        assert receipt.span.source_sha256 == digest
        assert (receipt.span.start, receipt.span.end, receipt.span.quote.encode()) == (
            0,
            len(source),
            source,
        )
        receipts.append(receipt)
    observations, refs = [], []
    for imported in receipts:
        recovered = evidence.verify_current_binding(tenant, imported, authority=authority)
        assert recovered.model_dump_json() == imported.model_dump_json()
        record = evidence.get(imported.record_id, tenant)
        assert (record.state, record.version) == (EvidenceState.SOURCE_REPORTED, 3)
        assert record.supporting_spans == (recovered.span,)
        observations.append(recovered.observation)
        refs.append(ObservationRef.from_binding(gate.scope, recovered))
    manifest = SourceManifest(refs=tuple(refs))
    assert len({ref.source_sha256 for ref in manifest.refs}) == len(manifest.refs) == 24
    return tuple(observations), manifest


def real_synthesis(mission, selected, ledger, grant, clock, monkeypatch):
    tenant, identity = mission.tenant_id, mission.mission_id
    sandbox = SandboxRunner()
    reports, requests, replies = [], [], []
    self_test, run = sandbox.self_test, sandbox.run

    def checked(paths):
        report = self_test(paths)
        reports.append(report)
        return report

    def observed_run(argv, **options):
        worker = len(argv) == 4 and argv[1] == "-I" and Path(argv[2]).name == "worker.py"
        if worker:
            assert len(reports) == 1 and reports[0].passed
            assert ledger.has_pending(tenant, identity)
            authorize(grant, mission, Capability.SYNTHESIZE, clock())
            assert options["read_roots"] == []
            requests.append(Path(argv[3]).read_text())
        result = run(argv, **options)
        if worker:
            assert result.returncode == 0
            replies.append(json.loads(result.stdout))
        return result

    monkeypatch.setattr(sandbox, "self_test", checked)
    monkeypatch.setattr(sandbox, "run", observed_run)
    ledger.reserve_execution(tenant, identity, "synthesized", Stage.SYNTHESIZED)
    authorize(grant, mission, Capability.SYNTHESIZE, clock())
    service = IsolatedSynthesizer(sandbox)
    hypotheses = service.synthesize(mission, selected)
    assert len(reports) == len(requests) == len(replies) == mission.max_generations == 1
    assert reports[0].backend == "macos-seatbelt"
    checks = {check.name for check in reports[0].checks if check.passed}
    assert {
        "authorized-execution",
        "deny-parent-process-environment",
        "deny-outside-write",
        "deny-loopback-network",
    } <= checks
    denied_files = {
        Path(name.removeprefix("deny-read:")).name
        for name in checks
        if name.startswith("deny-read:")
    }
    assert {"fixtures.py", "synthetic-credentials", "synthetic-answer-key"} <= denied_files
    assert requests == [service.last_input]
    assert json.loads(requests[0]) == {
        "action": "synthesize",
        "mission": {
            "max_candidates": mission.max_candidates,
            "max_generations": mission.max_generations,
        },
        "observations": [item.model_dump(mode="json") for item in selected],
    }
    assert replies[0] == {"hypotheses": [h.model_dump(mode="json") for h in hypotheses]}
    assert 1 <= len(hypotheses) <= mission.max_candidates
    ids = tuple(item.observation_id for item in selected)
    assert all(h.observation_ids == ids for h in hypotheses)
    ledger.append(
        tenant,
        identity,
        "synthesized",
        Stage.SYNTHESIZED,
        {"hypotheses": [h.model_dump(mode="json") for h in hypotheses]},
    )
    assert not ledger.has_pending(tenant, identity)
    return hypotheses


@pytest.mark.parametrize(
    "control,expected", [("positive", Outcome.HELD), ("negative", Outcome.NO_DISCOVERY)]
)
def test_source_bound_discovery(pg_config, monkeypatch, control, expected):
    schema = "genesis_" + uuid4().hex
    tenant, identity = "synthetic", "source-loop-" + uuid4().hex
    tick = [datetime(2026, 11, 29, 12, 0, 0, 123456, tzinfo=UTC)]

    def clock():
        return tick[0]

    mission = Mission(
        tenant_id=tenant,
        mission_id=identity,
        cutoff=clock() + timedelta(seconds=20),
        max_steps=7,
        max_candidates=3,
        max_generations=1,
        max_counterqueries=0,
    )
    grants = laboratory_principals(mission, now=clock())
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
        evidence, book, evidence_authority=ea, submission_authority=sa, clock=clock
    )
    evaluator = SourceEvaluator(gate, resolution_authority=ra, scoring_authority=sc)
    ledger = PostgresLedger(pg_config, schema=schema)
    authorize(grants[Capability.OBSERVE], mission, Capability.OBSERVE, clock())
    observations, manifest = import_observations(
        SourceImporter(evidence, clock=clock),
        evidence,
        ea,
        gate,
        tenant,
        0.8 if control == "positive" else 0.5,
    )
    definition = hashlib.sha256(
        canonical([mission.model_dump(mode="json"), manifest.sha256()]).encode()
    ).hexdigest()
    ledger.register(tenant, identity, definition, max_steps=mission.max_steps)

    def record(stage, payload):
        name = stage.value.lower()
        ledger.ensure_capacity(tenant, identity, name)
        ledger.append(tenant, identity, name, stage, payload)

    record(Stage.STARTED, {"manifest_sha256": manifest.sha256()})
    ledger.ensure_capacity(tenant, identity, "scouted")
    authorize(grants[Capability.OBSERVE], mission, Capability.OBSERVE, clock())
    selected = scout(observations, mission)
    assert selected == observations
    record(Stage.SCOUTED, {"observation_ids": [item.observation_id for item in selected]})
    hypotheses = real_synthesis(
        mission, selected, ledger, grants[Capability.SYNTHESIZE], clock, monkeypatch
    )
    # Outcome disposition alone cannot detect a fixed source-independent candidate set.
    # Check the real worker's ordered, deduplicated signal-derived predictions directly.
    expected_probabilities = (0.8, 1.0 - 0.8, 0.5) if control == "positive" else (0.5,)
    assert tuple(item.probability for item in hypotheses) == pytest.approx(
        expected_probabilities, rel=0, abs=1e-15
    )
    tick[0] += timedelta(seconds=1)
    request = PreparationRequest(
        mission=mission,
        observations=selected,
        dataset_sha256=manifest.sha256(),
        baseline_name="public-cutoff-half",
        baseline=tuple(
            CaseProbability(case_id=f"case-{i:02}", probability=o.baseline_probability)
            for i, o in enumerate(selected)
        ),
    )
    # Reuse the controller's existing scalar-hypothesis -> per-case forecast mapping only.
    frozen = PhasedController._bundle(
        request, _SavedSynthesis(hypotheses=hypotheses, forecast_at=clock())
    )
    assert tuple(c.candidate_id for c in frozen.candidates) == tuple(
        h.hypothesis_id for h in hypotheses
    )
    for candidate, hypothesis in zip(frozen.candidates, hypotheses, strict=True):
        assert all(p.probability == hypothesis.probability for p in candidate.predictions)
    ledger.ensure_capacity(tenant, identity, "experimented")
    authorize(grants[Capability.EXPERIMENT], mission, Capability.EXPERIMENT, clock())
    admission = gate.submit(frozen, manifest)
    assert (
        admission.receipt.manifest == manifest
        and admission.receipt.evidence_head_seq == 4 * len(observations)
    )
    assert admission.receipt.forecast_sha256 == forecast_digest(frozen)
    assert admission.receipt.manifest_sha256 == frozen.dataset_sha256 == manifest.sha256()
    assert admission.receipt.admitted_at == clock() <= mission.cutoff
    assert gate.historical(tenant, identity) == DurableAdmission.model_validate_json(
        admission.model_dump_json()
    )
    assert gate.verify_current(tenant, identity).admission == admission

    # Construct labels only after the real worker exited and the gated forecast committed.
    tick[0] = mission.cutoff + timedelta(seconds=1)
    outcomes = OutcomeBundle(
        tenant_id=tenant,
        mission_id=identity,
        forecast_sha256=forecast_digest(frozen),
        outcomes=tuple(
            ResolvedOutcome(
                case_id=item.case_id,
                outcome=1 if control == "positive" else i % 2,
                resolved_at=clock(),
            )
            for i, item in enumerate(frozen.baseline)
        ),
    )
    authorize(grants[Capability.EXPERIMENT], mission, Capability.EXPERIMENT, clock())
    evaluated = evaluator.evaluate(outcomes)
    assert evaluated.admission_sha256 == admission.admission_sha256
    assert evaluated.scope == gate.scope and evaluated.manifest_sha256 == manifest.sha256()
    assert (
        evaluated.evaluation_head_sha256
        == evaluated.admission_head_sha256
        == admission.receipt.evidence_head_sha256
    )
    assert evaluated.evaluation_head_seq == admission.receipt.evidence_head_seq
    assert evaluated.evaluated_at == clock() > mission.cutoff
    assert evaluated.outcomes_sha256 == outcome_digest(outcomes)
    assert evaluated.certification == "HELD" and evaluated.qualification == "UNQUALIFIED_LABORATORY"
    restored = GuardedEvaluationReceipt.model_validate_json(evaluated.model_dump_json())
    persisted = book.frozen(tenant, identity, authority=sa)
    recomputed = score_frozen(
        FrozenForecastBundle.model_validate_json(persisted.model_dump_json()),
        OutcomeBundle.model_validate_json(outcomes.model_dump_json()),
    )
    assert (
        restored == evaluated
        and restored.score == book.score(tenant, identity, authority=sc) == recomputed
    )
    assert restored.score.forecast_sha256 == forecast_digest(persisted)
    assert all(s.summary.count == 24 for s in restored.score.scores)
    results = tuple(
        CandidateResult(hypothesis_id=s.candidate_id, summary=s.summary)
        for s in restored.score.scores
    )
    record(Stage.EXPERIMENTED, {"outcomes_sha256": evaluated.outcomes_sha256})
    ledger.ensure_capacity(tenant, identity, "challenged")
    authorize(grants[Capability.CHALLENGE], mission, Capability.CHALLENGE, clock())
    challenge = adversary(results, synthetic=True)
    assert challenge.candidate_count == len(hypotheses) and challenge.concerns
    record(Stage.CHALLENGED, challenge.model_dump(mode="json"))
    ledger.ensure_capacity(tenant, identity, "arbitrated")
    authorize(grants[Capability.ARBITRATE], mission, Capability.ARBITRATE, clock())
    decision = arbitrate(results, challenge)
    assert decision.outcome is expected
    improvements = {r.hypothesis_id: r.summary.brier_improvement for r in results}
    if control == "positive":
        assert improvements[decision.selected_hypothesis_id] == pytest.approx(0.21)
    else:
        assert max(improvements.values()) == 0.0 and decision.selected_hypothesis_id is None
    record(Stage.ARBITRATED, decision.model_dump(mode="json"))
    record(Stage(decision.outcome.value), {"certification": evaluated.certification})
    history = ledger.history(tenant, identity)
    assert [e.stage for e in history] == [
        Stage.STARTED,
        Stage.SCOUTED,
        Stage.SYNTHESIZED,
        Stage.EXPERIMENTED,
        Stage.CHALLENGED,
        Stage.ARBITRATED,
        Stage(expected.value),
    ]
    assert len(history) == mission.max_steps and not ledger.has_pending(tenant, identity)
