"""V3 source preparation on the owned lab with explicit public synthetic fixtures."""

import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from zero_day.contracts import Hypothesis, Mission
from zero_day.controller import laboratory_principals
from zero_day.durable_source_gate import AdmissionMissing, DurableSourceGate
from zero_day.evidence import EvidenceAuthority, EvidenceDenied
from zero_day.forecast_book import (
    CaseProbability,
    ForecastBookMissing,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
)
from zero_day.isolated_scout import IsolatedScout
from zero_day.isolated_synthesis import IsolatedSynthesizer
from zero_day.isolation import SandboxRunner
from zero_day.ledger import BudgetExhausted, LedgerConflict, Stage
from zero_day.phased_controller import PhaseDenied, _SavedSynthesis
from zero_day.policy import Capability, PolicyDenied
from zero_day.postgres import PostgresLedger, PostgresUnavailable
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.source_controller import (
    SourceController,
    SourcePreparationReceipt,
    SourcePreparationRequest,
    _forecast,
)
from zero_day.source_gate import ObservationRef, SourceManifest
from zero_day.source_import import SourceImporter

NOW = datetime(2026, 11, 29, 12, 0, 0, 678901, tzinfo=UTC)
RAW = (
    b'{"format_version":1,"synthetic":true,"statement":"public",'
    b'"value":0.8,"baseline_probability":0.5}'
)


@pytest.fixture
def lab(pg_config):
    schema = "genesis_" + uuid4().hex
    t, m = "t", "mission"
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
        "source", t, "obs", RAW, hashlib.sha256(RAW).hexdigest(), authority=ea
    )
    manifest = SourceManifest(refs=(ObservationRef.from_binding(gate.scope, bound),))
    mission = Mission(
        tenant_id=t,
        mission_id=m,
        cutoff=NOW + timedelta(seconds=10),
        max_steps=3,
        max_generations=1,
        max_candidates=3,
        max_counterqueries=0,
    )
    request = SourcePreparationRequest(
        format_version=3,
        mission=mission,
        manifest=manifest,
        baseline_name="public-half",
        baseline=(CaseProbability(case_id="case", probability=0.5),),
    )
    grants = laboratory_principals(mission, now=NOW)
    ledger = PostgresLedger(pg_config, schema=schema)
    sandbox = SandboxRunner()
    controller = SourceController(ledger, gate, sandbox)
    return SimpleNamespace(
        config=pg_config,
        schema=schema,
        ledger=ledger,
        evidence=evidence,
        gate=gate,
        book=book,
        clock=clock,
        ea=ea,
        sa=sa,
        grants=grants,
        request=request,
        controller=controller,
        sandbox=sandbox,
    )


def one_hypothesis():
    return (
        Hypothesis(
            hypothesis_id="h", observation_ids=("obs",), statement="public", probability=0.8
        ),
    )


def synthetic_worker(monkeypatch):
    calls = []

    def run(self, mission, observations, *, dispatch):
        calls.append(mission.mission_id)
        return one_hypothesis()

    monkeypatch.setattr(IsolatedSynthesizer, "_synthesize", run)
    return calls


def prepare(lab):
    return lab.controller.prepare(lab.request, principals=lab.grants)


def no_pair(lab):
    with pytest.raises(AdmissionMissing):
        lab.gate.historical("t", "mission")
    with pytest.raises(ForecastBookMissing):
        lab.book.frozen("t", "mission", authority=lab.sa)


def test_real_worker_joint_commit_and_reopen_history_after_retraction(lab, monkeypatch):
    seen = []
    actual = IsolatedSynthesizer._synthesize

    def observed(service, mission, observations, *, dispatch):
        assert lab.ledger.has_pending("t", "mission")
        result = actual(service, mission, observations, dispatch=dispatch)
        seen.append(json.loads(service.last_input))
        return result

    monkeypatch.setattr(IsolatedSynthesizer, "_synthesize", observed)
    prepared = prepare(lab)
    assert prepared == SourcePreparationReceipt.model_validate_json(prepared.model_dump_json())
    assert prepared.admission.receipt.admitted_at == NOW
    assert prepared.admission.receipt.manifest == lab.request.manifest
    assert prepared.admission.receipt.forecast_sha256 == forecast_digest(
        lab.book.frozen("t", "mission", authority=lab.sa)
    )
    events = lab.ledger.history("t", "mission")
    assert tuple(e.stage for e in events) == (Stage.STARTED, Stage.SCOUTED, Stage.SYNTHESIZED)
    assert prepared.checkpoint_sha256 == events[-1].sha256
    assert not lab.ledger.has_pending("t", "mission")
    assert prepare(lab) == prepared
    assert len(seen) == 1 and set(seen[0]) == {"action", "mission", "observations"}
    lab.clock[0] = lab.request.mission.cutoff + timedelta(seconds=1)
    reopened = SourceController(
        PostgresLedger(lab.config, schema=lab.schema), lab.gate, SandboxRunner()
    )
    assert reopened.historical(lab.request, principals=lab.grants) == prepared
    lab.evidence.add_raw("unrelated", "t", b"public", authority=lab.ea)
    assert reopened.prepare(lab.request, principals=lab.grants) == prepared
    lab.evidence.retract("source", "t", authority=lab.ea)
    assert reopened.historical(lab.request, principals=lab.grants) == prepared
    with pytest.raises(EvidenceDenied):
        reopened.prepare(lab.request, principals=lab.grants)
    assert len(seen) == 1


@pytest.mark.parametrize("kind", ["book", "admission"])
def test_preexisting_forecast_cannot_be_adopted(lab, monkeypatch, kind):
    calls = synthetic_worker(monkeypatch)
    frozen = _forecast(lab.request, _SavedSynthesis(hypotheses=one_hypothesis(), forecast_at=NOW))
    if kind == "admission":
        lab.gate.submit(frozen, lab.request.manifest)
    else:
        lab.book.submit(frozen, authority=lab.sa, now=NOW)
    with pytest.raises(PhaseDenied):
        prepare(lab)
    assert not calls and lab.ledger.history("t", "mission") == []


def test_incompatible_mission_definition_denied_before_dispatch(lab, monkeypatch):
    calls = synthetic_worker(monkeypatch)
    lab.ledger.register("t", "mission", "f" * 64, max_steps=3)
    with pytest.raises(LedgerConflict):
        prepare(lab)
    assert not calls
    no_pair(lab)


@pytest.mark.parametrize("fault", ["crash", "retract", "deadline", "grant", "late_reservation"])
def test_interruption_consumes_at_most_one_dispatch(lab, monkeypatch, fault):
    calls = []

    def run(self, mission, observations, *, dispatch):
        calls.append(1)
        if fault == "crash":
            raise RuntimeError("interrupted after reservation")
        if fault == "retract":
            lab.evidence.retract("source", "t", authority=lab.ea)
        if fault == "deadline":
            lab.clock[0] = mission.cutoff + timedelta(microseconds=1)
        if fault == "grant":
            lab.clock[0] = NOW + timedelta(seconds=4)
        if fault == "late_reservation":
            lab.ledger.finalize_pending_failure("t", "mission", "abandoned")
        return one_hypothesis()

    if fault == "grant":
        role = Capability.EXPERIMENT
        lab.grants[role] = lab.grants[role].model_copy(
            update={"expires_at": NOW + timedelta(seconds=3)}
        )
    monkeypatch.setattr(IsolatedSynthesizer, "_synthesize", run)
    with pytest.raises((RuntimeError, ValueError, PolicyDenied)):
        prepare(lab)
    no_pair(lab)
    # A new explicit request may close the charged attempt but may never dispatch again.
    lab.grants = laboratory_principals(lab.request.mission, now=lab.clock[0])
    with pytest.raises(PhaseDenied):
        prepare(lab)
    assert calls == [1] and not lab.ledger.has_pending("t", "mission")
    assert lab.ledger.history("t", "mission")[-1].stage == Stage.FAILED


@pytest.mark.parametrize(
    "effect", ["suppress_checkpoint", "rewrite_source", "alter_forecast", "occupied_before_write"]
)
def test_joint_fault_rolls_back_both_owners_and_retains_reservation(lab, monkeypatch, effect):
    synthetic_worker(monkeypatch)
    if effect == "occupied_before_write":
        original = lab.gate._write_locked

        def occupied(db, plan):
            lab.book._submit(plan.frozen, authority=lab.sa, now=NOW, connection=db)
            return original(db, plan)

        monkeypatch.setattr(lab.gate, "_write_locked", occupied)
    else:
        with lab.config.connect() as db:
            events = sql.Identifier(lab.schema, "events")
            fn = sql.Identifier(lab.schema, "fixture_checkpoint_fault")
            if effect == "suppress_checkpoint":
                body = "BEGIN RETURN NULL; END;"
                trigger = sql.SQL(
                    "CREATE TRIGGER v3_fault BEFORE INSERT ON {} FOR EACH ROW "
                    "WHEN (NEW.stage='SYNTHESIZED') EXECUTE FUNCTION {}()"
                )
            else:
                action = (
                    sql.SQL(
                        "UPDATE {} SET result=replace(result,'source','sourcx') "
                        "WHERE tenant=NEW.tenant AND seq=1"
                    ).format(lab.evidence.table)
                    if effect == "rewrite_source"
                    else sql.SQL(
                        "UPDATE {} SET forecast_sha256=repeat('0',64) "
                        "WHERE tenant=NEW.tenant AND mission=NEW.mission"
                    ).format(lab.book.table)
                )
                body = "BEGIN " + action.as_string(db) + "; RETURN NEW; END;"
                trigger = sql.SQL(
                    "CREATE CONSTRAINT TRIGGER v3_fault AFTER INSERT ON {} "
                    "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW "
                    "WHEN (NEW.stage='SYNTHESIZED') EXECUTE FUNCTION {}()"
                )
            db.execute(
                sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS {}").format(
                    fn, sql.Literal(body)
                )
            )
            db.execute(trigger.format(events, fn))
    with pytest.raises((ValueError, PostgresUnavailable)):
        prepare(lab)
    no_pair(lab)
    assert lab.ledger.has_pending("t", "mission")
    assert [e.stage for e in lab.ledger.history("t", "mission")] == [Stage.STARTED, Stage.SCOUTED]
    assert lab.evidence.get("source", "t").version == 3


def test_committed_but_lost_response_recovers_original_identity(lab, monkeypatch):
    calls = synthetic_worker(monkeypatch)
    original = type(lab.config).connect
    targeted = []
    before = lab.gate._write_locked

    def write(db, plan):
        targeted.append(db)
        before(db, plan)

    monkeypatch.setattr(lab.gate, "_write_locked", write)

    @contextmanager
    def lost(config):
        with original(config) as db:
            yield db
        if targeted and db is targeted[0]:
            raise psycopg.OperationalError("lost joint commit reply")

    with monkeypatch.context() as patch:
        patch.setattr(type(lab.config), "connect", lost)
        with pytest.raises(PostgresUnavailable):
            prepare(lab)
    recovered = lab.controller.historical(lab.request, principals=lab.grants)
    assert recovered == prepare(lab)
    assert recovered.admission.receipt.admitted_at == NOW
    assert calls == ["mission"]


@pytest.mark.parametrize("budget", [1, 2])
def test_capacity_denies_worker_before_dispatch(lab, monkeypatch, budget):
    calls = synthetic_worker(monkeypatch)
    lab.request = lab.request.model_copy(
        update={"mission": lab.request.mission.model_copy(update={"max_steps": budget})}
    )
    with pytest.raises(BudgetExhausted):
        prepare(lab)
    assert not calls and len(lab.ledger.history("t", "mission")) == budget
    assert not lab.ledger.has_pending("t", "mission")
    no_pair(lab)


def test_resolution_capability_is_not_a_preparation_grant(lab, monkeypatch):
    calls = synthetic_worker(monkeypatch)
    lab.grants.pop(Capability.EXPERIMENT)
    with pytest.raises(PolicyDenied):
        prepare(lab)
    assert not calls


def test_concurrent_prepare_sees_busy_and_cannot_consume_active_reservation(lab, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from zero_day.ledger import MissionBusy

    entered, release = threading.Event(), threading.Event()

    def worker(*args, **kw):
        entered.set()
        assert release.wait(5)
        return one_hypothesis()

    monkeypatch.setattr(IsolatedSynthesizer, "_synthesize", worker)
    with ThreadPoolExecutor(max_workers=1) as pool:
        result = pool.submit(prepare, lab)
        try:
            assert entered.wait(3)
            with pytest.raises(MissionBusy):
                prepare(lab)
            assert lab.ledger.has_pending("t", "mission")
        finally:
            release.set()
        original = result.result(timeout=5)
    assert lab.controller.historical(lab.request, principals=lab.grants) == original


def test_missing_companion_never_repairs_or_redispatches(lab, monkeypatch):
    from zero_day.source_controller import _prefix_payloads, source_preparation_digest

    calls = synthetic_worker(monkeypatch)
    definition = source_preparation_digest(lab.request)
    start, selected = _prefix_payloads(lab.request, definition)
    lab.ledger.register("t", "mission", definition, max_steps=3)
    lab.ledger.append("t", "mission", "started", Stage.STARTED, start)
    lab.ledger.append("t", "mission", "scouted", Stage.SCOUTED, selected)
    lab.ledger.append("t", "mission", "synthesized", Stage.SYNTHESIZED, {"format_version": 3})
    with pytest.raises(PhaseDenied, match="no durable forecast"):
        prepare(lab)
    with pytest.raises(PhaseDenied):
        lab.controller.historical(lab.request, principals=lab.grants)
    no_pair(lab)
    assert not calls


def test_late_foreign_manifest_denied_without_new_ledger_events(lab, monkeypatch):
    calls = synthetic_worker(monkeypatch)
    original = lab.request.manifest.refs[0]
    foreign = original.scope.model_copy(update={"database": "genesis_lab_other"})
    lab.request = lab.request.model_copy(
        update={"manifest": SourceManifest(refs=(original.model_copy(update={"scope": foreign}),))}
    )
    with pytest.raises(PhaseDenied):
        prepare(lab)
    assert not calls
    with pytest.raises(LedgerConflict):
        lab.ledger.history("t", "mission")


def test_cutoff_crossed_during_reservation_keeps_charge_without_startup(lab, monkeypatch):
    reserve = lab.ledger.reserve_execution

    # This test concerns the later charged Synthesizer boundary. Scout has
    # already completed before reservation and is tested separately.
    monkeypatch.setattr(
        IsolatedScout, "select", lambda self, mission, observations, **kwargs: observations
    )

    def charge(*args):
        reserve(*args)
        lab.clock[0] = lab.request.mission.cutoff + timedelta(microseconds=1)
        assert lab.clock[0] < lab.grants[Capability.SYNTHESIZE].expires_at

    monkeypatch.setattr(lab.ledger, "reserve_execution", charge)
    monkeypatch.setattr(
        lab.sandbox, "self_test", lambda *_: pytest.fail("startup reached after cutoff")
    )
    with pytest.raises(PhaseDenied, match="deadline"):
        prepare(lab)
    assert lab.ledger.has_pending("t", "mission")
    no_pair(lab)
    with pytest.raises(PhaseDenied, match="abandoned"):
        prepare(lab)
    assert not lab.ledger.has_pending("t", "mission")
    assert [event.stage for event in lab.ledger.history("t", "mission")] == [
        Stage.STARTED,
        Stage.SCOUTED,
        Stage.FAILED,
    ]


def test_cutoff_crossed_during_scout_does_not_append_stage_or_launch_synthesis(
    lab, monkeypatch
):
    synthesis_calls = synthetic_worker(monkeypatch)
    original_run = lab.sandbox.run
    scout_calls = []

    def late_scout(argv, **kwargs):
        result = original_run(argv, **kwargs)
        if any("genesis-scout-" in str(part) for part in argv):
            scout_calls.append(argv)
            lab.clock[0] = lab.request.mission.cutoff
        return result

    monkeypatch.setattr(lab.sandbox, "run", late_scout)
    with pytest.raises(PhaseDenied, match="after Scout dispatch"):
        prepare(lab)
    assert len(scout_calls) == 1 and not synthesis_calls
    assert [event.stage for event in lab.ledger.history("t", "mission")] == [Stage.STARTED]
    no_pair(lab)


def test_cutoff_crossed_during_post_scout_source_recheck_denies_stage(lab, monkeypatch):
    synthesis_calls = synthetic_worker(monkeypatch)
    original = lab.gate._gate._observations
    calls = 0

    def late_source(*args):
        nonlocal calls
        result = original(*args)
        calls += 1
        if calls == 2:
            lab.clock[0] = lab.request.mission.cutoff
        return result

    monkeypatch.setattr(lab.gate._gate, "_observations", late_source)
    with pytest.raises(PhaseDenied, match="before Scout stage append"):
        prepare(lab)
    assert calls == 2 and not synthesis_calls
    assert [event.stage for event in lab.ledger.history("t", "mission")] == [Stage.STARTED]
    no_pair(lab)


def test_source_retracted_during_scout_does_not_append_stage(lab, monkeypatch):
    synthesis_calls = synthetic_worker(monkeypatch)
    original_run = lab.sandbox.run

    def retract_during_scout(argv, **kwargs):
        result = original_run(argv, **kwargs)
        if any("genesis-scout-" in str(part) for part in argv):
            lab.evidence.retract("source", "t", authority=lab.ea)
        return result

    monkeypatch.setattr(lab.sandbox, "run", retract_during_scout)
    with pytest.raises((EvidenceDenied, PhaseDenied)):
        prepare(lab)
    assert not synthesis_calls
    assert [event.stage for event in lab.ledger.history("t", "mission")] == [Stage.STARTED]
    no_pair(lab)


def test_retraction_serializes_with_final_source_check_and_scout_stage(lab, monkeypatch):
    import zero_day.source_controller as source_boundary

    synthetic_worker(monkeypatch)
    entered_append = threading.Event()
    release_append = threading.Event()
    retraction_lock_entered = threading.Event()
    retraction_done = threading.Event()
    retraction_thread = [None]
    original_append = lab.ledger._append
    original_authorize = source_boundary.authorize
    original_lock_tenant = lab.evidence._lock_tenant

    def observed_tenant_lock(db, tenant):
        if threading.get_ident() == retraction_thread[0]:
            retraction_lock_entered.set()
        return original_lock_tenant(db, tenant)

    monkeypatch.setattr(lab.evidence, "_lock_tenant", observed_tenant_lock)

    def authorized_after_retraction(principal, mission, capability, now):
        if entered_append.is_set() and capability is Capability.SYNTHESIZE:
            assert retraction_done.wait(10), "retraction did not finish before synthesis"
        return original_authorize(principal, mission, capability, now)

    monkeypatch.setattr(source_boundary, "authorize", authorized_after_retraction)

    def paused_append(db, tenant, mission, event_id, stage, encoded):
        if stage is Stage.SCOUTED:
            entered_append.set()
            assert release_append.wait(10), "Scout stage pause was not released"
        return original_append(db, tenant, mission, event_id, stage, encoded)

    monkeypatch.setattr(lab.ledger, "_append", paused_append)

    def retract():
        retraction_thread[0] = threading.get_ident()
        try:
            return lab.evidence.retract("source", "t", authority=lab.ea)
        finally:
            retraction_done.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        preparation = pool.submit(prepare, lab)
        assert entered_append.wait(10), "Scout did not reach stage append"
        retraction = pool.submit(retract)
        assert retraction_lock_entered.wait(10), "retraction did not reach tenant lock"
        try:
            with pytest.raises(FutureTimeout):
                retraction.result(timeout=0.2)
        finally:
            release_append.set()
        retraction.result(timeout=10)
        with pytest.raises((EvidenceDenied, PhaseDenied)):
            preparation.result(timeout=10)

    assert [event.stage for event in lab.ledger.history("t", "mission")] == [
        Stage.STARTED,
        Stage.SCOUTED,
    ]
    no_pair(lab)


def test_source_preflight_denial_is_charged_and_never_redispatched(lab, monkeypatch):
    import zero_day.isolated_synthesis as boundary

    worker_launches = []
    original_run = lab.sandbox.run

    def observe_run(command, *args, **kwargs):
        if any("genesis-cognitive-" in str(part) for part in command):
            worker_launches.append(command)
            pytest.fail("denied source synthesis launched worker")
        return original_run(command, *args, **kwargs)

    monkeypatch.setattr(lab.sandbox, "run", observe_run)
    original_registry = boundary.primitive_registry

    def changed_registry():
        return tuple(
            definition.model_copy(update={"artifact_sha256": "0" * 64})
            if definition.name == "Synthesizer" else definition
            for definition in original_registry()
        )

    with monkeypatch.context() as patch:
        patch.setattr(boundary, "primitive_registry", changed_registry)
        with pytest.raises(ValueError, match="preflight denied"):
            prepare(lab)

    assert worker_launches == []
    assert lab.ledger.has_pending("t", "mission")
    assert [event.stage for event in lab.ledger.history("t", "mission")] == [
        Stage.STARTED,
        Stage.SCOUTED,
    ]
    no_pair(lab)

    with pytest.raises(PhaseDenied, match="abandoned source synthesis"):
        prepare(lab)
    assert worker_launches == []
    assert not lab.ledger.has_pending("t", "mission")
    assert [event.stage for event in lab.ledger.history("t", "mission")] == [
        Stage.STARTED,
        Stage.SCOUTED,
        Stage.FAILED,
    ]
    no_pair(lab)
