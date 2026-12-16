"""Atomic v3 completion against one fixture-owned PostgreSQL service."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from zero_day.contracts import Hypothesis, Mission, Outcome
from zero_day.controller import laboratory_principals
from zero_day.durable_source_gate import DurableSourceGate
from zero_day.evidence import EvidenceAuthority, EvidenceDenied
from zero_day.forecast_book import (
    CaseProbability,
    ForecastBookConflict,
    ForecastBookDenied,
    OutcomeBundle,
    ResolutionAuthority,
    ResolvedOutcome,
    ScoringAuthority,
    SubmissionAuthority,
    outcome_digest,
)
from zero_day.isolated_adversary import IsolatedAdversary
from zero_day.isolated_synthesis import IsolatedSynthesizer
from zero_day.isolation import SandboxRunner, SandboxUnavailable, SandboxViolation
from zero_day.ledger import ORDER, BudgetExhausted, MissionBusy, Stage
from zero_day.phased_controller import PhaseDenied
from zero_day.policy import Capability, PolicyDenied
from zero_day.postgres import PostgresLedger, PostgresUnavailable
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.source_completion import (
    SourceCompletion,
    SourceCompletionPacket,
    SourceCompletionRequest,
)
from zero_day.source_controller import SourceController, SourcePreparationRequest
from zero_day.source_evaluation import SourceEvaluator
from zero_day.source_gate import ObservationRef, SourceManifest
from zero_day.source_import import SourceImporter

NOW = datetime(2026, 11, 29, 10, tzinfo=UTC)


@pytest.fixture
def build(pg_config, monkeypatch):
    def make(*, steps=7, probability=0.8, real_worker=False):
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
        raw = json.dumps(
            {
                "format_version": 1,
                "synthetic": True,
                "statement": "public signal",
                "value": probability,
                "baseline_probability": 0.5,
            }
        ).encode()
        binding = SourceImporter(evidence, clock=lambda: clock[0]).import_bound_bytes(
            "s", "t", "o", raw, hashlib.sha256(raw).hexdigest(), authority=ea
        )
        ledger = PostgresLedger(pg_config, schema=schema)
        preparation = SourceController(ledger, gate, SandboxRunner())
        mission = Mission(
            tenant_id="t",
            mission_id="m",
            cutoff=NOW + timedelta(seconds=1),
            max_steps=steps,
            max_generations=1,
            max_candidates=3,
        )
        grants = laboratory_principals(mission, now=NOW)
        source = SourcePreparationRequest(
            format_version=3,
            mission=mission,
            manifest=SourceManifest(refs=(ObservationRef.from_binding(gate.scope, binding),)),
            baseline_name="half",
            baseline=tuple(
                CaseProbability(case_id=f"case-{i:02}", probability=0.5) for i in range(24)
            ),
        )
        with monkeypatch.context() as patch:
            if not real_worker:
                patch.setattr(
                    IsolatedSynthesizer,
                    "_synthesize",
                    lambda *a, **kw: (
                        Hypothesis(
                            hypothesis_id="h",
                            observation_ids=("o",),
                            statement="public",
                            probability=probability,
                        ),
                    ),
                )
            prepared = preparation.prepare(source, principals=grants)
        monkeypatch.setattr(
            IsolatedSynthesizer,
            "_synthesize",
            lambda *a, **kw: pytest.fail("worker called during completion"),
        )
        clock[0] = mission.cutoff + timedelta(seconds=1)
        labels = OutcomeBundle(
            tenant_id="t",
            mission_id="m",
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
            outcomes=labels,
        )
        evaluator = SourceEvaluator(gate, resolution_authority=ra, scoring_authority=sc)
        service = SourceCompletion(preparation, evaluator)
        return SimpleNamespace(
            config=pg_config,
            schema=schema,
            clock=clock,
            book=book,
            ledger=ledger,
            evidence=evidence,
            ea=ea,
            ra=ra,
            sc=sc,
            gate=gate,
            evaluator=evaluator,
            prepared=prepared,
            preparation=preparation,
            service=service,
            request=request,
            grants=grants,
        )

    return make


def complete(lab):
    return lab.service.complete(lab.request, principals=lab.grants)


def historical(lab):
    return lab.service.historical_completion(
        lab.request, principals={Capability.OBSERVE: lab.grants[Capability.OBSERVE]}
    )


def unchanged(lab):
    assert tuple(e.stage for e in lab.ledger.history("t", "m")) == ORDER[:3]
    assert not lab.ledger.has_pending("t", "m")
    with lab.config.connect() as db:
        assert lab.book._unresolved(db, "t", "m")
    assert (
        lab.preparation.historical(lab.request.preparation, principals=lab.grants) == lab.prepared
    )


@pytest.mark.parametrize("probability,outcome", [(0.8, Outcome.HELD), (0.5, Outcome.NO_DISCOVERY)])
def test_real_prepare_original_guarded_decision_reopens_after_retraction(
    build, probability, outcome
):
    lab = build(probability=probability, real_worker=True)
    lab.evidence.add_raw("unrelated", "t", b"public", authority=lab.ea)
    packet = complete(lab)
    assert SourceCompletionPacket.model_validate_json(packet.model_dump_json()) == packet
    assert packet.arbitration.outcome == outcome and packet.evaluation.evaluated_at == lab.clock[0]
    assert packet.evaluation.evaluation_head_seq == packet.evaluation.admission_head_seq + 1
    events = lab.ledger.history("t", "m")
    assert packet.stage_history == tuple(e.stage for e in events) == (*ORDER, Stage(outcome.value))
    assert packet.ledger_head_sha256 == events[-1].sha256 != packet.checkpoint_sha256
    assert json.loads(events[3].payload_json)["evaluation"] == packet.evaluation.model_dump(
        mode="json"
    )
    assert packet.evaluation.score == lab.book.score("t", "m", authority=lab.sc)
    assert packet.evaluation.outcomes_sha256 == outcome_digest(lab.request.outcomes)
    assert lab.preparation.prepare(lab.request.preparation, principals=lab.grants) == lab.prepared
    lab.clock[0] += timedelta(seconds=30)
    lab.service = SourceCompletion(
        SourceController(PostgresLedger(lab.config, schema=lab.schema), lab.gate, SandboxRunner()),
        SourceEvaluator(lab.gate, resolution_authority=lab.ra, scoring_authority=lab.sc),
    )
    assert (
        historical(lab).model_dump_json()
        == packet.model_dump_json()
        == complete(lab).model_dump_json()
    )
    lab.evidence.retract("s", "t", authority=lab.ea)
    with pytest.raises(EvidenceDenied):
        complete(lab)
    assert historical(lab).model_dump_json() == packet.model_dump_json()
    assert (
        lab.preparation.historical(lab.request.preparation, principals=lab.grants) == lab.prepared
    )


@pytest.mark.parametrize("origin", ["book", "evaluator"])
def test_standalone_outcome_cannot_supply_missing_mission_decision(build, origin):
    lab = build()
    if origin == "book":
        lab.book.resolve(lab.request.outcomes, authority=lab.ra, now=lab.clock[0])
    else:
        lab.evaluator.evaluate(lab.request.outcomes)
    with pytest.raises(ForecastBookConflict):
        complete(lab)
    with pytest.raises(PhaseDenied):
        historical(lab)
    assert len(lab.ledger.history("t", "m")) == 3


@pytest.mark.parametrize(
    "field", ["definition_sha256", "checkpoint_sha256", "admission_sha256", "forecast", "label"]
)
def test_terminal_replay_requires_exact_incoming_request(build, field):
    lab = build()
    complete(lab)
    if field in ("forecast", "label"):
        bundle = lab.request.outcomes
        updates = (
            {"forecast_sha256": "f" * 64}
            if field == "forecast"
            else {
                "outcomes": (
                    bundle.outcomes[0].model_copy(update={"outcome": 0}),
                    *bundle.outcomes[1:],
                )
            }
        )
        lab.request = lab.request.model_copy(update={"outcomes": bundle.model_copy(update=updates)})
    else:
        lab.request = lab.request.model_copy(update={field: "f" * 64})
    with pytest.raises(PhaseDenied):
        complete(lab)
    with pytest.raises(PhaseDenied):
        historical(lab)


@pytest.mark.parametrize("steps", [3, 4, 5, 6])
def test_complete_preflights_four_slots_before_dml(build, monkeypatch, steps):
    lab = build(steps=steps)
    monkeypatch.setattr(lab.book, "_resolve", lambda *a, **kw: pytest.fail("resolution reached"))
    with pytest.raises(BudgetExhausted):
        complete(lab)
    unchanged(lab)


@pytest.mark.parametrize("cap", [Capability.EXPERIMENT, Capability.CHALLENGE, Capability.ARBITRATE])
def test_expired_grant_after_resolution_rolls_back(build, monkeypatch, cap):
    lab = build()
    original = lab.evaluator._resolve_locked
    expires = lab.clock[0] + timedelta(seconds=1)
    lab.grants[cap] = lab.grants[cap].model_copy(update={"expires_at": expires})

    def delayed(*args):
        result = original(*args)
        lab.clock[0] = expires
        return result

    monkeypatch.setattr(lab.evaluator, "_resolve_locked", delayed)
    with pytest.raises(PolicyDenied):
        complete(lab)
    unchanged(lab)


@pytest.mark.parametrize("failure", [SandboxUnavailable, SandboxViolation])
def test_isolated_challenge_failure_rolls_back_and_exact_retry_succeeds(
    build, monkeypatch, failure
):
    lab = build()
    with monkeypatch.context() as patch:
        def rejected(*_args, **_kwargs):
            raise failure("synthetic challenge failure")

        patch.setattr(IsolatedAdversary, "challenge", rejected)
        with pytest.raises(failure):
            complete(lab)
    unchanged(lab)
    with pytest.raises(PhaseDenied):
        historical(lab)
    packet = complete(lab)
    assert packet.stage_history == (*ORDER, Stage.HELD)
    assert complete(lab) == packet


def test_challenge_session_expiry_after_isolated_worker_rolls_back(build, monkeypatch):
    lab = build()
    original = IsolatedAdversary.challenge
    old = lab.grants[Capability.CHALLENGE]
    expires = lab.clock[0] + timedelta(seconds=1)
    lab.grants[Capability.CHALLENGE] = old.model_copy(update={"expires_at": expires})

    def delayed(service, *args, **kwargs):
        result = original(service, *args, **kwargs)
        lab.clock[0] = expires
        return result

    with monkeypatch.context() as patch:
        patch.setattr(IsolatedAdversary, "challenge", delayed)
        patch.setattr(
            lab.ledger,
            "_append",
            lambda *_args, **_kwargs: pytest.fail("stage append reached after challenge expiry"),
        )
        with pytest.raises(PolicyDenied, match="expired"):
            complete(lab)
    unchanged(lab)
    lab.grants[Capability.CHALLENGE] = old
    packet = complete(lab)
    assert packet.stage_history == (*ORDER, Stage.HELD)


@pytest.mark.parametrize("fault", ["past", "future", "sample", "retracted"])
def test_invalid_resolution_or_source_denies_before_any_terminal_decision(build, fault):
    lab = build()
    if fault == "retracted":
        lab.evidence.retract("s", "t", authority=lab.ea)
    else:
        data = lab.request.outcomes.outcomes
        if fault == "sample":
            changed = data[:-1]
        else:
            at = (
                lab.request.preparation.mission.cutoff
                if fault == "past"
                else lab.clock[0] + timedelta(seconds=1)
            )
            changed = tuple(x.model_copy(update={"resolved_at": at}) for x in data)
        lab.request = lab.request.model_copy(
            update={"outcomes": lab.request.outcomes.model_copy(update={"outcomes": changed})}
        )
    with pytest.raises((EvidenceDenied, ForecastBookDenied)):
        complete(lab)
    unchanged(lab)


@pytest.mark.parametrize("stage", ["EXPERIMENTED", "CHALLENGED", "ARBITRATED", "HELD"])
def test_suppressed_mission_write_rolls_back_resolution(build, stage):
    lab = build()
    with lab.config.connect() as db:
        fn = sql.Identifier(lab.schema, "fixture_skip_event")
        db.execute(
            sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS {}").format(
                fn, sql.Literal("BEGIN RETURN NULL; END;")
            )
        )
        db.execute(
            sql.SQL(
                "CREATE TRIGGER fixture_skip BEFORE INSERT ON {} FOR EACH ROW "
                "WHEN (NEW.stage={}) EXECUTE FUNCTION {}()"
            ).format(sql.Identifier(lab.schema, "events"), sql.Literal(stage), fn)
        )
    with pytest.raises(ValueError):
        complete(lab)
    unchanged(lab)


@pytest.mark.parametrize("effect", ["evidence", "outcome", "budget"])
def test_post_terminal_cross_owner_effect_rolls_back(build, effect):
    lab = build()
    with lab.config.connect() as db:
        if effect == "evidence":
            action = sql.SQL(
                "UPDATE {} SET result=overlay(result placing '[' from 1 for 1) "
                "WHERE tenant=NEW.tenant AND seq=1"
            ).format(lab.evidence.table)
        elif effect == "outcome":
            action = sql.SQL(
                "UPDATE {} SET outcomes_sha256=repeat('0',64) "
                "WHERE tenant=NEW.tenant AND mission=NEW.mission"
            ).format(lab.book.table)
        else:
            action = sql.SQL(
                "UPDATE {} SET max_steps=max_steps+1 "
                "WHERE tenant=NEW.tenant AND mission=NEW.mission"
            ).format(sql.Identifier(lab.schema, "missions"))
        fn = sql.Identifier(lab.schema, "fixture_terminal_effect")
        function = sql.Literal("BEGIN " + action.as_string(db) + "; RETURN NEW; END;")
        db.execute(
            sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS {}").format(
                fn, function
            )
        )
        db.execute(
            sql.SQL(
                "CREATE CONSTRAINT TRIGGER fixture_terminal_effect AFTER INSERT ON {} "
                "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (NEW.stage='HELD') "
                "EXECUTE FUNCTION {}()"
            ).format(sql.Identifier(lab.schema, "events"), fn)
        )
    with pytest.raises(ValueError):
        complete(lab)
    unchanged(lab)


def test_lost_commit_response_recovers_original_time_without_new_score_decision(build, monkeypatch):
    lab = build()
    original = type(lab.config).connect
    targeted = []
    original_write = lab.evaluator._resolve_locked

    def track(db, *args):
        targeted.append(db)
        return original_write(db, *args)

    monkeypatch.setattr(lab.evaluator, "_resolve_locked", track)

    @contextmanager
    def lost(config):
        with original(config) as db:
            yield db
        if targeted and db is targeted[0]:
            raise psycopg.OperationalError("lost completion commit reply")

    at = lab.clock[0]
    with monkeypatch.context() as patch:
        patch.setattr(type(lab.config), "connect", lost)
        with pytest.raises(PostgresUnavailable):
            complete(lab)
    lab.clock[0] += timedelta(seconds=10)
    recovered = historical(lab)
    assert recovered.evaluation.evaluated_at == at and complete(lab) == recovered
    assert len(targeted) == 1


def test_same_mission_busy_during_resolution(build, monkeypatch):
    lab = build()
    entered, release = Event(), Event()
    original = lab.evaluator._resolve_locked

    def hold(*args):
        entered.set()
        assert release.wait(5)
        return original(*args)

    monkeypatch.setattr(lab.evaluator, "_resolve_locked", hold)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(complete, lab)
        try:
            assert entered.wait(3)
            with pytest.raises(MissionBusy):
                complete(lab)
        finally:
            release.set()
        assert future.result(timeout=5) == historical(lab)


@pytest.mark.parametrize("late_stage", ["resolution", "terminal"])
def test_exact_event_at_wrong_origin_cannot_be_adopted(build, monkeypatch, late_stage):
    import zero_day.source_completion as module

    lab = build()
    writes = 0
    original = lab.ledger._append
    if late_stage == "resolution":
        calculate = module._Decision.payloads

        def injected(decision):
            nonlocal writes
            result = calculate(decision)
            if writes == 0:
                writes += 1
                stage, wire = result[0]
                original(adapter[0], "t", "m", stage.value.lower(), stage, wire)
            return result

        adapter = []
        state = lab.preparation._state

        def remember(db, *args):
            adapter.append(db)
            return state(db, *args)

        monkeypatch.setattr(lab.preparation, "_state", remember)
        monkeypatch.setattr(module._Decision, "payloads", injected)
    else:

        def injected(db, tenant, mission, identifier, stage, encoded):
            nonlocal writes
            event = original(db, tenant, mission, identifier, stage, encoded)
            if stage == Stage.ARBITRATED:
                from zero_day.ledger import canonical

                writes += 1
                original(
                    db,
                    tenant,
                    mission,
                    "held",
                    Stage.HELD,
                    canonical(
                        {
                            "format_version": 3,
                            "outcome": "HELD",
                            "certification": "HELD",
                            "qualification": "UNQUALIFIED_LABORATORY",
                        }
                    ),
                )
            return event

        monkeypatch.setattr(lab.ledger, "_append", injected)
    with pytest.raises(PhaseDenied, match="mission changed"):
        complete(lab)
    assert writes == 1
    unchanged(lab)


def test_prepare_cannot_adopt_a_partial_completion_tail(build):
    lab = build()
    lab.ledger.append("t", "m", "experimented", Stage.EXPERIMENTED, {"format_version": 3})
    with pytest.raises(PhaseDenied):
        complete(lab)
    with pytest.raises(PhaseDenied):
        historical(lab)
    with pytest.raises(PhaseDenied):
        lab.preparation.historical(lab.request.preparation, principals=lab.grants)
    with lab.config.connect() as db:
        assert lab.book._unresolved(db, "t", "m")


def test_original_evaluation_anchor_checked_after_later_append(build):
    lab = build()
    lab.evidence.add_raw("other", "t", b"second", authority=lab.ea)
    result = complete(lab)
    assert result.evaluation.evaluation_head_seq > result.evaluation.admission_head_seq
    lab.evidence.add_raw("third", "t", b"third", authority=lab.ea)
    assert historical(lab) == result
    with lab.config.connect() as db:
        db.execute(
            sql.SQL(
                "UPDATE {} SET result=overlay(result placing '[' from 1 for 1) "
                "WHERE tenant=%s AND seq=%s"
            ).format(lab.evidence.table),
            ("t", result.evaluation.evaluation_head_seq),
        )
    with pytest.raises(EvidenceDenied):
        historical(lab)


@pytest.mark.parametrize("first", ["completion", "retraction"])
def test_retraction_and_completion_serialize_in_both_orders(build, monkeypatch, first):
    import threading

    lab = build()
    winner_locked, contender_started, release = Event(), Event(), Event()
    active = threading.local()
    original = lab.evidence._lock_tenant

    def lock(db, tenant):
        if getattr(active, "name", "") != first:
            contender_started.set()
        original(db, tenant)
        if getattr(active, "name", "") == first and not winner_locked.is_set():
            winner_locked.set()
            assert release.wait(5)

    def invoke(name):
        active.name = name
        if name == "completion":
            return complete(lab)
        return lab.evidence.retract("s", "t", authority=lab.ea)

    monkeypatch.setattr(lab.evidence, "_lock_tenant", lock)
    second = "completion" if first == "retraction" else "retraction"
    with ThreadPoolExecutor(max_workers=2) as pool:
        winner = pool.submit(invoke, first)
        try:
            assert winner_locked.wait(3)
            other = pool.submit(invoke, second)
            assert contender_started.wait(3)
        finally:
            release.set()
        result = winner.result(timeout=5)
        if first == "completion":
            other.result(timeout=5)
            assert historical(lab) == result
        else:
            with pytest.raises(EvidenceDenied):
                other.result(timeout=5)
            unchanged(lab)


def test_source_scope_and_owner_handles_rechecked_before_io(build, monkeypatch):
    lab = build()
    monkeypatch.setattr(lab.evaluator, "_resolution", ResolutionAuthority())
    monkeypatch.setattr(type(lab.config), "connect", lambda *a: pytest.fail("unprivileged I/O"))
    with pytest.raises(ForecastBookDenied):
        complete(lab)
    with pytest.raises(ForecastBookDenied):
        historical(lab)


def test_clock_and_authority_checked_after_acquiring_mission_header(build, monkeypatch):
    lab = build()
    expires = lab.clock[0] + timedelta(seconds=1)
    lab.grants[Capability.EXPERIMENT] = lab.grants[Capability.EXPERIMENT].model_copy(
        update={"expires_at": expires}
    )
    state = lab.preparation._state

    def waited(*args):
        result = state(*args)
        lab.clock[0] = expires
        return result

    monkeypatch.setattr(lab.preparation, "_state", waited)
    monkeypatch.setattr(lab.book, "_resolve", lambda *a, **kw: pytest.fail("expired resolution"))
    with pytest.raises(PolicyDenied):
        complete(lab)
    unchanged(lab)


@pytest.mark.parametrize("field", ["evaluation_head_sha256", "evaluated_at"])
def test_guarded_receipt_must_match_locked_decision_time_and_head(build, monkeypatch, field):
    lab = build()
    lab.evidence.add_raw("unrelated", "t", b"public", authority=lab.ea)
    original = lab.evaluator._receipt

    def wrong(current, score, digest, now):
        result = original(current, score, digest, now)
        return result.model_copy(
            update={field: ("0" * 64 if field.endswith("sha256") else now + timedelta(seconds=1))}
        )

    monkeypatch.setattr(lab.evaluator, "_receipt", wrong)
    with pytest.raises(PhaseDenied):
        complete(lab)
    unchanged(lab)


@pytest.mark.parametrize(
    "operation,cap",
    [
        ("complete", Capability.EXPERIMENT),
        ("complete", Capability.CHALLENGE),
        ("complete", Capability.ARBITRATE),
        ("historical_completion", Capability.OBSERVE),
        ("prepare", Capability.EXPERIMENT),
        ("historical", Capability.OBSERVE),
    ],
)
def test_expired_while_reading_terminal_state_denied_before_tail(
    build, monkeypatch, operation, cap
):
    import zero_day.source_completion as completion

    lab = build()
    original_packet = complete(lab)
    state = lab.preparation._state
    expires = lab.clock[0] + timedelta(seconds=1)
    lab.grants[cap] = lab.grants[cap].model_copy(update={"expires_at": expires})

    def waited(*args):
        result = state(*args)
        assert lab.clock[0] < expires and result[0][-1].sha256 == original_packet.ledger_head_sha256
        lab.clock[0] = expires
        return result

    monkeypatch.setattr(lab.preparation, "_state", waited)
    monkeypatch.setattr(completion, "_read_tail", lambda *a: pytest.fail("expired terminal replay"))
    monkeypatch.setattr(lab.evaluator, "_score_locked", lambda *a: pytest.fail("expired score"))
    if operation in ("prepare", "historical"):
        service, req = lab.preparation, lab.request.preparation
    else:
        service, req = lab.service, lab.request
    with pytest.raises(PolicyDenied, match="expired"):
        getattr(service, operation)(req, principals=lab.grants)
    assert lab.ledger.history("t", "m")[-1].sha256 == original_packet.ledger_head_sha256


@pytest.mark.parametrize(
    "operation,cap",
    [("complete", Capability.EXPERIMENT), ("historical_completion", Capability.OBSERVE)],
)
def test_expiry_after_terminal_tail_denies_before_original_score(
    build, monkeypatch, operation, cap
):
    import zero_day.source_completion as completion

    lab = build()
    original = complete(lab)
    expires = lab.clock[0] + timedelta(seconds=1)
    lab.grants[cap] = lab.grants[cap].model_copy(update={"expires_at": expires})
    read = completion._read_tail

    def slow(*args):
        result = read(*args)
        lab.clock[0] = expires
        return result

    monkeypatch.setattr(completion, "_read_tail", slow)
    monkeypatch.setattr(lab.evaluator, "_score_locked", lambda *a: pytest.fail("expired score"))
    with pytest.raises(PolicyDenied, match="expired"):
        getattr(lab.service, operation)(lab.request, principals=lab.grants)
    assert lab.ledger.history("t", "m")[-1].sha256 == original.ledger_head_sha256
