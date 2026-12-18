"""Fresh owned PostgreSQL + actual isolated deterministic worker, public cases only."""

import importlib
import json
import os
import selectors
import signal
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from psycopg import sql

from zero_day.contracts import Mission, Observation, Outcome
from zero_day.controller import laboratory_principals
from zero_day.forecast_book import (
    CaseProbability,
    ForecastBookDenied,
    ForecastBookMissing,
    OutcomeBundle,
    ResolutionAuthority,
    ResolvedOutcome,
    ScoringAuthority,
    SubmissionAuthority,
    outcome_digest,
)
from zero_day.isolated_adversary import IsolatedAdversary
from zero_day.isolated_scout import IsolatedScout
from zero_day.isolated_synthesis import IsolatedSynthesizer
from zero_day.isolation import SandboxRunner
from zero_day.ledger import Event, LedgerConflict, MissionBusy, Stage, _digest, canonical
from zero_day.policy import Capability, PolicyDenied
from zero_day.postgres import PostgresConfig, PostgresLedger
from zero_day.postgres_forecast_book import PostgresForecastBook


class Crash(BaseException):
    """Explicit injected interruption, not fabricated process-death evidence."""


def module():
    value = importlib.import_module("zero_day.phased_controller")
    assert hasattr(value, "PhasedController"), "phased engine not implemented"
    return value


def make(pg_config, monkeypatch, *, kind="positive", real_clock=False):
    api = module()
    clock = [datetime.now(UTC) if real_clock else datetime(2026, 1, 1, tzinfo=UTC)]
    tenant, identity = "tenant", "phase-" + uuid.uuid4().hex
    schema = "genesis_" + uuid.uuid4().hex
    mission = Mission(
        tenant_id=tenant,
        mission_id=identity,
        cutoff=clock[0] + timedelta(seconds=30 if real_clock else 60),
    )
    request = api.PreparationRequest(
        mission=mission,
        observations=tuple(
            Observation(
                observation_id=f"obs-{i:02d}",
                source_sha256="a" * 64,
                observed_at=clock[0],
                statement="Known public synthetic engineering signal",
                value=0.8 if kind == "positive" else 0.5,
                baseline_probability=0.5,
            )
            for i in range(24)
        ),
        dataset_sha256="b" * 64,
        baseline_name="public-cutoff-half",
        baseline=tuple(
            CaseProbability(case_id=f"case-{i:02d}", probability=0.5) for i in range(24)
        ),
    )
    principals = laboratory_principals(mission, now=clock[0])
    ledger = PostgresLedger(pg_config, schema=schema)
    submission, resolution, scoring = (
        SubmissionAuthority(),
        ResolutionAuthority(),
        ScoringAuthority(),
    )
    book = PostgresForecastBook(
        pg_config,
        schema=schema,
        submission_authority=submission,
        resolution_authority=resolution,
        scoring_authority=scoring,
    )
    calls = []
    original = IsolatedSynthesizer.synthesize

    def counted(service, *args):
        result = original(service, *args)
        calls.append(service.last_input)
        return result

    monkeypatch.setattr(IsolatedSynthesizer, "synthesize", counted)
    controller = api.PhasedController(
        ledger,
        book,
        SandboxRunner(),
        submission_authority=submission,
        resolution_authority=resolution,
        scoring_authority=scoring,
        clock=(lambda: datetime.now(UTC)) if real_clock else (lambda: clock[0]),
    )
    return api, request, principals, ledger, book, controller, clock, calls, submission


def completion(api, request, prepared, *, kind="positive", stamp=None):
    stamp = stamp or request.mission.cutoff + timedelta(seconds=1)
    return api.CompletionRequest(
        preparation=request,
        outcomes=OutcomeBundle(
            tenant_id=request.mission.tenant_id,
            mission_id=request.mission.mission_id,
            forecast_sha256=prepared.forecast_sha256,
            outcomes=tuple(
                ResolvedOutcome(
                    case_id=item.case_id,
                    outcome=1 if kind == "positive" else i % 2,
                    resolved_at=stamp,
                )
                for i, item in enumerate(request.baseline)
            ),
        ),
    )


@pytest.mark.parametrize(
    "kind,expected", [("positive", Outcome.HELD), ("negative", Outcome.NO_DISCOVERY)]
)
def test_prepare_and_complete_replay_retain_all_gates(pg_config, monkeypatch, kind, expected):
    api, request, grants, ledger, book, controller, clock, calls, _ = make(
        pg_config, monkeypatch, kind=kind
    )
    ready = controller.prepare(request, principals=grants)
    assert ready.status == "FROZEN" and len(ready.forecast_sha256) == 64
    assert ready.stage_history == ("STARTED", "SCOUTED", "SYNTHESIZED")
    assert controller.prepare(request, principals=grants) == ready
    assert len(calls) == 1 and "outcome" not in calls[0] and "resolved_at" not in calls[0]
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    resolved = completion(api, request, ready, kind=kind)
    packet = controller.complete(resolved, principals=grants)
    assert packet.outcome is expected and packet.certification == "HELD"
    assert packet.baseline_id == request.baseline_name and packet.schema_version == 2
    assert len(packet.stage_history) == 7
    assert controller.complete(resolved, principals=grants) == packet
    assert controller.prepare(request, principals=grants).forecast_sha256 == ready.forecast_sha256
    assert len(calls) == 1 and not ledger.has_pending(
        request.mission.tenant_id, request.mission.mission_id
    )


@pytest.mark.parametrize("fault", ["outcome", "timestamp", "forecast", "scope", "partial"])
def test_terminal_replay_validates_supplied_resolution_first(pg_config, monkeypatch, fault):
    api, request, grants, ledger, _, controller, clock, _, _ = make(pg_config, monkeypatch)
    ready = controller.prepare(request, principals=grants)
    clock[0] = request.mission.cutoff + timedelta(seconds=3)
    resolved = completion(api, request, ready)
    packet = controller.complete(resolved, principals=grants)
    value = resolved.outcomes.model_dump()
    if fault in {"outcome", "timestamp"}:
        first = value["outcomes"][0]
        first["outcome" if fault == "outcome" else "resolved_at"] = (
            0 if fault == "outcome" else request.mission.cutoff + timedelta(seconds=2)
        )
    elif fault == "forecast":
        value["forecast_sha256"] = "c" * 64
    elif fault == "scope":
        value["tenant_id"] = "other"
    else:
        value["outcomes"] = value["outcomes"][:-1]
    changed = api.CompletionRequest(
        preparation=request, outcomes=OutcomeBundle.model_validate(value)
    )
    with pytest.raises((ForecastBookDenied, api.PhaseDenied)):
        controller.complete(changed, principals=grants)
    assert controller.complete(resolved, principals=grants) == packet
    assert len(ledger.history(request.mission.tenant_id, request.mission.mission_id)) == 7


@pytest.mark.parametrize(
    "point",
    ["reserved", "synthesized", "frozen", "resolved", "experimented", "challenged", "arbitrated"],
)
def test_interruption_resumes_only_safe_suffix(pg_config, monkeypatch, point):
    api, request, grants, ledger, book, controller, clock, calls, _ = make(pg_config, monkeypatch)
    target = {
        "reserved": (ledger, "reserve_execution"),
        "synthesized": (ledger, "append"),
        "frozen": (book, "submit"),
        "resolved": (book, "resolve"),
        "experimented": (ledger, "append"),
        "challenged": (ledger, "append"),
        "arbitrated": (ledger, "append"),
    }[point]
    owner, name = target
    original = getattr(owner, name)

    def crash_after(*args, **kwargs):
        result = original(*args, **kwargs)
        wanted = {
            "synthesized": Stage.SYNTHESIZED,
            "experimented": Stage.EXPERIMENTED,
            "challenged": Stage.CHALLENGED,
            "arbitrated": Stage.ARBITRATED,
        }.get(point)
        if wanted is None or args[3] is wanted:
            raise Crash()
        return result

    if point in {"reserved", "synthesized", "frozen"}:
        monkeypatch.setattr(owner, name, crash_after)
        with pytest.raises(Crash):
            controller.prepare(request, principals=grants)
        monkeypatch.setattr(owner, name, original)
        if point == "frozen":
            clock[0] = request.mission.cutoff + timedelta(seconds=2)
        ready = controller.prepare(request, principals=grants)
        if point == "reserved":
            assert ready.status == "FAILED" and not calls
            assert ready.stage_history[-1] == "FAILED"
            assert controller.prepare(request, principals=grants).status == "FAILED"
            return
    else:
        ready = controller.prepare(request, principals=grants)
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    resolved = completion(api, request, ready)
    if point in {"resolved", "experimented", "challenged", "arbitrated"}:
        monkeypatch.setattr(owner, name, crash_after)
        with pytest.raises(Crash):
            controller.complete(resolved, principals=grants)
        monkeypatch.setattr(owner, name, original)
    packet = controller.complete(resolved, principals=grants)
    assert packet.outcome is Outcome.HELD and len(packet.stage_history) == 7
    assert len(calls) == 1


def test_absent_freeze_after_deadline_is_held_without_resubmission(pg_config, monkeypatch):
    _, request, grants, _, book, controller, clock, calls, _ = make(pg_config, monkeypatch)
    original = book.submit

    def interrupt(*args, **kwargs):
        raise Crash()

    monkeypatch.setattr(book, "submit", interrupt)
    with pytest.raises(Crash):
        controller.prepare(request, principals=grants)
    clock[0] = request.mission.cutoff + timedelta(seconds=1)
    monkeypatch.setattr(book, "submit", lambda *a, **k: pytest.fail("late freeze attempted"))
    ready = controller.prepare(request, principals=grants)
    assert ready.status == "HELD" and ready.reason == "freeze_deadline_missed"
    monkeypatch.setattr(book, "submit", original)
    assert controller.prepare(request, principals=grants) == ready and len(calls) == 1


def test_corrupt_freeze_is_not_treated_as_missing(pg_config, monkeypatch):
    _, request, grants, _, book, controller, _, _, _ = make(pg_config, monkeypatch)
    controller.prepare(request, principals=grants)

    def denied(*args, **kwargs):
        raise ForecastBookDenied("deliberate corruption control")

    monkeypatch.setattr(book, "frozen", denied)
    monkeypatch.setattr(book, "submit", lambda *a, **k: pytest.fail("corruption repaired"))
    with pytest.raises(ForecastBookDenied):
        controller.prepare(request, principals=grants)


def test_expired_grants_cannot_replay_and_definitions_cannot_change(pg_config, monkeypatch):
    _, request, grants, _, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    controller.prepare(request, principals=grants)
    with pytest.raises(LedgerConflict):
        controller.prepare(
            request.model_copy(update={"baseline_name": "changed"}), principals=grants
        )
    clock[0] += timedelta(minutes=6)
    with pytest.raises(PolicyDenied):
        controller.prepare(request, principals=grants)
    assert len(calls) == 1


def test_other_mission_outcomes_cannot_be_committed_by_current_scope(pg_config, monkeypatch):
    api, request, grants, _, book, controller, clock, _, _ = make(pg_config, monkeypatch)
    first = controller.prepare(request, principals=grants)
    other = request.model_copy(
        update={"mission": request.mission.model_copy(update={"mission_id": "other-phase"})}
    )
    other_grants = laboratory_principals(other.mission, now=clock[0])
    second = controller.prepare(other, principals=other_grants)
    assert first.forecast_sha256 != second.forecast_sha256
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    alien = completion(api, other, second)
    forged = api.CompletionRequest(preparation=request, outcomes=alien.outcomes)
    with pytest.raises((ForecastBookDenied, api.PhaseDenied)):
        controller.complete(forged, principals=grants)
    with pytest.raises(ForecastBookDenied):
        book.score(other.mission.tenant_id, other.mission.mission_id, authority=controller.scoring)


def test_unprepared_completion_never_dispatches_or_resolves(pg_config, monkeypatch):
    api, request, grants, ledger, book, controller, _, calls, _ = make(pg_config, monkeypatch)
    from types import SimpleNamespace

    resolved = completion(api, request, SimpleNamespace(forecast_sha256="c" * 64))
    monkeypatch.setattr(book, "resolve", lambda *a, **k: pytest.fail("unprepared resolved"))
    packet = controller.complete(resolved, principals=grants)
    assert packet.outcome is Outcome.HELD and packet.reason == "not_prepared"
    assert not calls and ledger.history(request.mission.tenant_id, request.mission.mission_id) == []


@pytest.mark.parametrize("failure", ["unavailable", "proof"])
def test_sandbox_failure_stays_held_on_replay_without_dispatch(pg_config, monkeypatch, failure):
    _, request, grants, _, _, controller, _, _, _ = make(pg_config, monkeypatch)
    from zero_day.isolated_synthesis import StartupProofFailed
    from zero_day.isolation import SandboxUnavailable

    calls = []

    def unavailable(*args, **kwargs):
        calls.append(1)
        error = SandboxUnavailable if failure == "unavailable" else StartupProofFailed
        raise error("deliberate test backend rejection")

    monkeypatch.setattr(IsolatedSynthesizer, "synthesize", unavailable)
    first = controller.prepare(request, principals=grants)
    replay = controller.prepare(request, principals=grants)
    assert first.status == replay.status == "HELD"
    assert first == replay and calls == [1]
    assert first.reason == (
        "sandbox_unavailable" if failure == "unavailable" else "startup_proof_failed"
    )


def test_cutoff_during_synthesis_cannot_backdate_freeze(pg_config, monkeypatch):
    _, request, grants, _, book, controller, clock, calls, _ = make(pg_config, monkeypatch)
    original = IsolatedSynthesizer.synthesize

    def advance(*args):
        result = original(*args)
        clock[0] = request.mission.cutoff + timedelta(seconds=1)
        return result

    monkeypatch.setattr(IsolatedSynthesizer, "synthesize", advance)
    monkeypatch.setattr(book, "submit", lambda *a, **k: pytest.fail("backdated late freeze"))
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "HELD" and prepared.reason == "freeze_deadline_missed"
    assert prepared.stage_history == ("STARTED", "SCOUTED", "FAILED")
    assert controller.prepare(request, principals=grants) == prepared and len(calls) == 1


def test_completion_budget_exhaustion_is_explicit_and_does_not_resolve(pg_config, monkeypatch):
    api, request, _, ledger, book, controller, clock, calls, _ = make(pg_config, monkeypatch)
    request = request.model_copy(
        update={"mission": request.mission.model_copy(update={"max_steps": 3})}
    )
    grants = laboratory_principals(request.mission, now=clock[0])
    ready = controller.prepare(request, principals=grants)
    assert ready.status == "FROZEN"
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    result = controller.complete(completion(api, request, ready), principals=grants)
    assert result.outcome is Outcome.FAILED and result.reason == "budget_exhausted"
    assert len(result.stage_history) == 3 and len(calls) == 1
    with pytest.raises(ForecastBookDenied):
        book.score(
            request.mission.tenant_id, request.mission.mission_id, authority=controller.scoring
        )
    assert not ledger.has_pending(request.mission.tenant_id, request.mission.mission_id)


@pytest.mark.parametrize("failure", ["unavailable", "invalid"])
def test_challenge_failure_after_resolution_preserves_gates(
    pg_config, monkeypatch, failure
):
    from zero_day.isolation import SandboxUnavailable, SandboxViolation

    api, request, _, ledger, book, controller, clock, _, _ = make(pg_config, monkeypatch)
    grants = laboratory_principals(request.mission, now=clock[0])
    ready = controller.prepare(request, principals=grants)
    assert ready.status == "FROZEN"
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    item = completion(api, request, ready)
    original = IsolatedAdversary.challenge
    error = (
        SandboxUnavailable("offline")
        if failure == "unavailable"
        else SandboxViolation("invalid")
    )
    with monkeypatch.context() as patch:
        patch.setattr(
            IsolatedAdversary,
            "challenge",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(error),
        )
        interrupted = controller.complete(item, principals=grants)
    assert interrupted.outcome is Outcome.HELD
    assert interrupted.reason == (
        "challenge_sandbox_unavailable"
        if failure == "unavailable"
        else "challenge_execution_rejected"
    )
    prefix = ("STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED")
    assert interrupted.stage_history == prefix
    assert not ledger.has_pending(request.mission.tenant_id, request.mission.mission_id)
    assert book.score(
        request.mission.tenant_id, request.mission.mission_id,
        authority=controller.scoring,
    ).outcomes_sha256 == outcome_digest(item.outcomes)
    assert IsolatedAdversary.challenge is original
    with pytest.raises((api.PhaseDenied, ForecastBookDenied)):
        controller.complete(completion(api, request, ready, kind="negative"), principals=grants)
    resumed = controller.complete(item, principals=grants)
    assert resumed.outcome is Outcome.HELD
    assert resumed.stage_history == (
        "STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED",
        "CHALLENGED", "ARBITRATED", "HELD",
    )
    assert controller.complete(item, principals=grants) == resumed


def test_challenge_session_expiry_after_worker_denies_stage(pg_config, monkeypatch):
    from zero_day.primitives import adversary

    api, request, _, ledger, _, controller, clock, _, _ = make(pg_config, monkeypatch)
    grants = laboratory_principals(request.mission, now=clock[0])
    ready = controller.prepare(request, principals=grants)
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    item = completion(api, request, ready)
    with monkeypatch.context() as patch:
        def expire_after_worker(_self, _mission, results, **_kwargs):
            clock[0] = grants[Capability.CHALLENGE].expires_at + timedelta(seconds=1)
            return adversary(results, synthetic=True)

        patch.setattr(IsolatedAdversary, "challenge", expire_after_worker)
        with pytest.raises(PolicyDenied):
            controller.complete(item, principals=grants)
    history = ledger.history(request.mission.tenant_id, request.mission.mission_id)
    assert tuple(event.stage.value for event in history) == (
        "STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED"
    )
    renewed = laboratory_principals(request.mission, now=clock[0])
    resumed = controller.complete(item, principals=renewed)
    assert resumed.outcome is Outcome.HELD
    assert resumed.stage_history[-3:] == ("CHALLENGED", "ARBITRATED", "HELD")


@pytest.mark.parametrize("steps,forbidden", [(3, "resolve"), (4, "adversary"), (5, "arbitrate")])
def test_stage_budget_admits_before_pure_computation(pg_config, monkeypatch, steps, forbidden):
    api, request, _, _, book, controller, clock, _, _ = make(pg_config, monkeypatch)
    request = request.model_copy(
        update={"mission": request.mission.model_copy(update={"max_steps": steps})}
    )
    grants = laboratory_principals(request.mission, now=clock[0])
    ready = controller.prepare(request, principals=grants)
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    if forbidden == "resolve":
        monkeypatch.setattr(book, "resolve", lambda *a, **k: pytest.fail("unbudgeted resolution"))
        monkeypatch.setattr(book, "score", lambda *a, **k: pytest.fail("unbudgeted score"))
    elif forbidden == "adversary":
        monkeypatch.setattr(
            IsolatedAdversary, "challenge", lambda *a, **k: pytest.fail("unbudgeted challenge")
        )
    else:
        monkeypatch.setattr(api, forbidden, lambda *a, **k: pytest.fail("unbudgeted primitive"))
    result = controller.complete(completion(api, request, ready), principals=grants)
    assert result.outcome is Outcome.FAILED and result.reason == "budget_exhausted"
    assert len(result.stage_history) == steps


def test_scout_budget_admits_before_pure_computation(pg_config, monkeypatch):
    api, request, _, _, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    request = request.model_copy(
        update={"mission": request.mission.model_copy(update={"max_steps": 1})}
    )
    grants = laboratory_principals(request.mission, now=clock[0])
    monkeypatch.setattr(IsolatedScout, "select", lambda *a, **k: pytest.fail("unbudgeted scout"))
    ready = controller.prepare(request, principals=grants)
    assert ready.status == "FAILED" and ready.reason == "budget_exhausted"
    assert ready.stage_history == ("STARTED",) and not calls


@pytest.mark.parametrize("wrong_role", ["submission", "resolution", "scoring"])
def test_constructor_rejects_wrong_book_role_before_any_io(pg_config, monkeypatch, wrong_role):
    api, _, _, ledger, book, controller, _, _, _ = make(pg_config, monkeypatch)
    roles = {
        "submission_authority": controller.submission,
        "resolution_authority": controller.resolution,
        "scoring_authority": controller.scoring,
    }
    roles[wrong_role + "_authority"] = {
        "submission": SubmissionAuthority,
        "resolution": ResolutionAuthority,
        "scoring": ScoringAuthority,
    }[wrong_role]()
    monkeypatch.setattr(PostgresConfig, "connect", lambda *a, **k: pytest.fail("role check did IO"))
    monkeypatch.setattr(
        IsolatedSynthesizer,
        "synthesize",
        lambda *a, **k: pytest.fail("role check dispatched worker"),
    )
    with pytest.raises(ForecastBookDenied):
        api.PhasedController(ledger, book, SandboxRunner(), **roles)


def test_invalid_worker_result_is_failed_once_not_left_retryable(pg_config, monkeypatch):
    _, request, grants, _, _, controller, _, _, _ = make(pg_config, monkeypatch)
    calls = []

    def invalid(*args, **kwargs):
        calls.append(1)
        raise ValueError("deliberately malformed cognitive envelope")

    monkeypatch.setattr(IsolatedSynthesizer, "synthesize", invalid)
    first = controller.prepare(request, principals=grants)
    replay = controller.prepare(request, principals=grants)
    assert first == replay and first.status == "FAILED" and calls == [1]
    assert first.reason == "execution_rejected"


def test_expiry_during_synthesis_requires_fresh_phase_grant(pg_config, monkeypatch):
    _, request, grants, _, book, controller, clock, calls, _ = make(pg_config, monkeypatch)
    grants[Capability.EXPERIMENT] = grants[Capability.EXPERIMENT].model_copy(
        update={"expires_at": clock[0] + timedelta(seconds=1)}
    )
    original = IsolatedSynthesizer.synthesize

    def advance(*args):
        result = original(*args)
        clock[0] += timedelta(seconds=2)
        return result

    monkeypatch.setattr(IsolatedSynthesizer, "synthesize", advance)
    original_submit = book.submit
    monkeypatch.setattr(book, "submit", lambda *a, **k: pytest.fail("expired grant submitted"))
    with pytest.raises(PolicyDenied):
        controller.prepare(request, principals=grants)
    monkeypatch.setattr(book, "submit", original_submit)
    fresh = laboratory_principals(request.mission, now=clock[0])
    assert controller.prepare(request, principals=fresh).status == "FROZEN"
    assert len(calls) == 1


def test_same_config_and_schema_required_without_mission_mutation(pg_config, monkeypatch):
    api, request, _, ledger, book, controller, _, _, _ = make(pg_config, monkeypatch)
    other = PostgresLedger(pg_config, schema="genesis_" + uuid.uuid4().hex)
    with pytest.raises(api.PhaseDenied):
        api.PhasedController(
            other,
            book,
            SandboxRunner(),
            submission_authority=controller.submission,
            resolution_authority=controller.resolution,
            scoring_authority=controller.scoring,
        )
    with pytest.raises(LedgerConflict):
        ledger.history(request.mission.tenant_id, request.mission.mission_id)


def test_concurrent_prepare_has_one_cognitive_attempt(pg_config, monkeypatch):
    _, request, grants, _, _, controller, _, calls, _ = make(pg_config, monkeypatch)
    entered, release = threading.Event(), threading.Event()
    original = IsolatedSynthesizer.synthesize

    def block_once(*args):
        entered.set()
        assert release.wait(timeout=10), "test failed to release owned worker attempt"
        return original(*args)

    monkeypatch.setattr(IsolatedSynthesizer, "synthesize", block_once)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(controller.prepare, request, principals=grants)
        try:
            assert entered.wait(timeout=5), "first prepare never acquired mission"
            with pytest.raises(MissionBusy):
                controller.prepare(request, principals=grants)
        finally:
            release.set()
        ready = first.result(timeout=20)
    assert ready.status == "FROZEN" and len(calls) == 1
    assert controller.prepare(request, principals=grants) == ready


def test_synthesis_has_durable_charge_before_dispatch(pg_config, monkeypatch):
    _, request, grants, ledger, _, controller, _, calls, _ = make(pg_config, monkeypatch)
    original = IsolatedSynthesizer.synthesize
    charged = []

    def require_charge(*args):
        assert ledger.has_pending(request.mission.tenant_id, request.mission.mission_id), (
            "cognitive dispatch lacks its durable pre-execution charge"
        )
        charged.append(1)
        return original(*args)

    monkeypatch.setattr(IsolatedSynthesizer, "synthesize", require_charge)
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "FROZEN"
    assert controller.prepare(request, principals=grants) == prepared
    assert charged == [1] and len(calls) == 1


def test_invalid_probability_is_denied_before_scout_and_stage(pg_config, monkeypatch):
    api, request, grants, ledger, _, controller, _, calls, _ = make(pg_config, monkeypatch)
    request = request.model_copy(
        update={
            "observations": (
                request.observations[0].model_copy(update={"value": -0.1}),
                *request.observations[1:],
            )
        }
    )
    with pytest.raises(api.PhaseDenied):
        controller.prepare(request, principals=grants)
    with pytest.raises(LedgerConflict, match="unknown mission"):
        ledger.history(request.mission.tenant_id, request.mission.mission_id)
    assert controller.last_cognitive_input == "" and not calls


def test_future_observations_reject_before_any_new_work(pg_config, monkeypatch):
    api, request, grants, ledger, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    request = request.model_copy(
        update={
            "observations": tuple(
                item.model_copy(update={"observed_at": clock[0] + timedelta(seconds=30)})
                for item in request.observations
            )
        }
    )
    monkeypatch.setattr(
        IsolatedScout, "select", lambda *a, **k: pytest.fail("future observations scouted")
    )
    monkeypatch.setattr(
        IsolatedSynthesizer,
        "synthesize",
        lambda *a, **k: pytest.fail("future observations dispatched"),
    )
    with pytest.raises(api.PhaseDenied):
        controller.prepare(request, principals=grants)
    with pytest.raises(LedgerConflict):
        ledger.history(request.mission.tenant_id, request.mission.mission_id)
    assert not calls


def test_prepare_and_complete_replays_never_run_scout(pg_config, monkeypatch):
    api, request, grants, _, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    prepared = controller.prepare(request, principals=grants)
    monkeypatch.setattr(
        IsolatedScout, "select", lambda *a, **k: pytest.fail("saved Scout stage reran")
    )
    assert controller.prepare(request, principals=grants) == prepared
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    resolved = completion(api, request, prepared)
    complete_grants = {
        key: grants[key]
        for key in (Capability.EXPERIMENT, Capability.CHALLENGE, Capability.ARBITRATE)
    }
    packet = controller.complete(resolved, principals=complete_grants)
    assert controller.complete(resolved, principals=complete_grants) == packet
    assert len(calls) == 1


@pytest.mark.parametrize("steps", [1, 16])
def test_empty_late_prepare_has_no_stages_or_scout(pg_config, monkeypatch, steps):
    api, request, _, ledger, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    request = request.model_copy(
        update={"mission": request.mission.model_copy(update={"max_steps": steps})}
    )
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    grants = laboratory_principals(request.mission, now=clock[0])
    monkeypatch.setattr(IsolatedScout, "select", lambda *a, **k: pytest.fail("late initial Scout"))
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "HELD" and prepared.reason == "freeze_deadline_missed"
    assert prepared.stage_history == () and not calls
    assert ledger.history(request.mission.tenant_id, request.mission.mission_id) == []


@pytest.mark.parametrize("prefix", [Stage.STARTED, Stage.SCOUTED])
def test_late_partial_prefix_never_runs_new_preparation_work(pg_config, monkeypatch, prefix):
    api, request, grants, ledger, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    original_append = ledger.append

    def interrupt(*args, **kwargs):
        result = original_append(*args, **kwargs)
        if args[3] == prefix:
            raise Crash()
        return result

    monkeypatch.setattr(ledger, "append", interrupt)
    with pytest.raises(Crash):
        controller.prepare(request, principals=grants)
    monkeypatch.setattr(ledger, "append", original_append)
    before = ledger.history(request.mission.tenant_id, request.mission.mission_id)
    assert before[-1].stage == prefix and not calls
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    monkeypatch.setattr(
        IsolatedScout, "select", lambda *a, **k: pytest.fail("late partial prefix scouted")
    )
    monkeypatch.setattr(
        IsolatedSynthesizer,
        "synthesize",
        lambda *a, **k: pytest.fail("late partial prefix synthesized"),
    )
    monkeypatch.setattr(
        ledger,
        "reserve_execution",
        lambda *a, **k: pytest.fail("late partial prefix reserved new work"),
    )
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "HELD" and prepared.reason == "freeze_deadline_missed"
    after = ledger.history(request.mission.tenant_id, request.mission.mission_id)
    assert after[: len(before)] == before
    assert all(event.stage == Stage.FAILED for event in after[len(before) :])
    assert controller.prepare(request, principals=grants) == prepared


def test_late_pending_attempt_replays_abandoned_failure_before_deadline_hold(
    pg_config, monkeypatch
):
    _, request, grants, ledger, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    original_reserve = ledger.reserve_execution

    def interrupt(*args, **kwargs):
        original_reserve(*args, **kwargs)
        raise Crash()

    monkeypatch.setattr(ledger, "reserve_execution", interrupt)
    with pytest.raises(Crash):
        controller.prepare(request, principals=grants)
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "FAILED" and prepared.reason == "abandoned_execution"
    assert prepared.stage_history == ("STARTED", "SCOUTED", "FAILED")
    assert not calls and not ledger.has_pending(
        request.mission.tenant_id, request.mission.mission_id
    )


def test_cutoff_crossing_during_start_commit_does_not_run_scout(pg_config, monkeypatch):
    api, request, grants, ledger, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    original_append = ledger.append

    def advance(*args, **kwargs):
        result = original_append(*args, **kwargs)
        if args[3] == Stage.STARTED:
            clock[0] = request.mission.cutoff + timedelta(seconds=2)
        return result

    monkeypatch.setattr(ledger, "append", advance)
    monkeypatch.setattr(IsolatedScout, "select", lambda *a, **k: pytest.fail("post-cutoff Scout"))
    monkeypatch.setattr(
        IsolatedSynthesizer, "synthesize", lambda *a, **k: pytest.fail("post-cutoff synthesis")
    )
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "HELD" and prepared.reason == "freeze_deadline_missed"
    assert prepared.stage_history == ("STARTED", "FAILED") and not calls


def test_cutoff_crossing_during_scout_does_not_commit_scouted(pg_config, monkeypatch):
    api, request, grants, _, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    original_scout = IsolatedScout.select

    def advance(*args, **kwargs):
        selected = original_scout(*args, **kwargs)
        clock[0] = request.mission.cutoff + timedelta(seconds=2)
        return selected

    monkeypatch.setattr(IsolatedScout, "select", advance)
    monkeypatch.setattr(
        IsolatedSynthesizer, "synthesize", lambda *a, **k: pytest.fail("post-cutoff synthesis")
    )
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "HELD" and prepared.reason == "freeze_deadline_missed"
    assert prepared.stage_history == ("STARTED", "FAILED") and not calls


def test_exact_cutoff_after_isolated_scout_does_not_stage_scouted(pg_config, monkeypatch):
    _, request, grants, _, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    original = IsolatedScout.select

    def reach_cutoff(*args, **kwargs):
        selected = original(*args, **kwargs)
        clock[0] = request.mission.cutoff
        return selected

    monkeypatch.setattr(IsolatedScout, "select", reach_cutoff)
    monkeypatch.setattr(
        IsolatedSynthesizer, "synthesize", lambda *a, **k: pytest.fail("at-cutoff synthesis")
    )
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "HELD" and prepared.reason == "freeze_deadline_missed"
    assert prepared.stage_history == ("STARTED", "FAILED") and not calls


@pytest.mark.parametrize(
    "failure,reason,status",
    [
        ("unavailable", "sandbox_unavailable", "HELD"),
        ("startup", "startup_proof_failed", "HELD"),
        ("output", "execution_rejected", "FAILED"),
        ("io", "execution_rejected", "FAILED"),
        ("preflight", "scout_preflight_denied", "FAILED"),
    ],
)
def test_isolated_scout_failure_is_terminal_without_stage_or_pending_execution(
    pg_config, monkeypatch, failure, reason, status
):
    api, request, grants, ledger, book, controller, _, calls, submission = make(
        pg_config, monkeypatch
    )
    from zero_day.isolated_scout import ScoutStartupProofFailed
    from zero_day.isolation import SandboxUnavailable
    from zero_day.specialist_qualification import SpecialistPreflightDenied

    error = {
        "unavailable": SandboxUnavailable,
        "startup": ScoutStartupProofFailed,
        "output": ValueError,
        "io": OSError,
        "preflight": SpecialistPreflightDenied,
    }[failure]
    dispatched = []

    def rejected(*args, **kwargs):
        dispatched.append(1)
        raise error("deliberate isolated Scout failure")

    monkeypatch.setattr(IsolatedScout, "select", rejected)
    first = controller.prepare(request, principals=grants)
    assert first.status == status and first.reason == reason
    assert first.stage_history == ("STARTED", "FAILED")
    assert controller.prepare(request, principals=grants) == first
    assert dispatched == [1] and not calls
    assert not ledger.has_pending(request.mission.tenant_id, request.mission.mission_id)
    with pytest.raises(ForecastBookMissing):
        book.frozen(request.mission.tenant_id, request.mission.mission_id, authority=submission)


def test_phased_scout_uses_bound_isolated_metadata_adapter(pg_config, monkeypatch):
    api, request, grants, _, _, controller, _, calls, _ = make(pg_config, monkeypatch)
    from zero_day.isolated_scout import scout_worker_sha256

    original = IsolatedScout.select
    observed = []

    def inspect(service, mission, observations, *, dispatch, expected_worker_sha256):
        assert expected_worker_sha256 == scout_worker_sha256()
        assert dispatch[0] == grants[Capability.OBSERVE]
        selected = original(
            service,
            mission,
            observations,
            dispatch=dispatch,
            expected_worker_sha256=expected_worker_sha256,
        )
        wire = json.loads(service.last_input)
        assert set(wire) == {"action", "cutoff", "observations"}
        assert all(set(item) == {"observation_id", "source_sha256", "observed_at"}
                   for item in wire["observations"])
        observed.append(tuple(item.observation_id for item in selected))
        return selected

    monkeypatch.setattr(IsolatedScout, "select", inspect)
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "FROZEN" and len(calls) == 1
    assert observed == [tuple(item.observation_id for item in request.observations)]


def test_changed_scout_worker_after_dispatch_never_commits_stage(pg_config, monkeypatch):
    api, request, grants, ledger, _, controller, _, calls, _ = make(pg_config, monkeypatch)
    original_digest = api.scout_worker_sha256
    original_select = IsolatedScout.select
    changed = [False]

    def digest():
        return "0" * 64 if changed[0] else original_digest()

    def change_after_select(*args, **kwargs):
        selected = original_select(*args, **kwargs)
        changed[0] = True
        return selected

    monkeypatch.setattr(api, "scout_worker_sha256", digest)
    monkeypatch.setattr(IsolatedScout, "select", change_after_select)
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "FAILED" and prepared.reason == "scout_preflight_denied"
    assert prepared.stage_history == ("STARTED", "FAILED") and not calls
    assert not ledger.has_pending(request.mission.tenant_id, request.mission.mission_id)
    changed[0] = False
    assert controller.prepare(request, principals=grants) == prepared


def test_scout_worker_digest_read_failure_is_terminal(pg_config, monkeypatch):
    api, request, grants, ledger, _, controller, _, calls, _ = make(pg_config, monkeypatch)
    original_digest = api.scout_worker_sha256
    reads = [0]

    def missing_worker():
        reads[0] += 1
        if reads[0] > 1:
            raise OSError("worker source unavailable after dispatch")
        return original_digest()

    monkeypatch.setattr(api, "scout_worker_sha256", missing_worker)
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "FAILED" and prepared.reason == "scout_preflight_denied"
    assert prepared.stage_history == ("STARTED", "FAILED") and not calls
    assert not ledger.has_pending(request.mission.tenant_id, request.mission.mission_id)


def test_scout_grant_expiry_after_dispatch_is_terminal(pg_config, monkeypatch):
    _, request, grants, ledger, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    original = IsolatedScout.select

    def expire_after_select(*args, **kwargs):
        selected = original(*args, **kwargs)
        clock[0] = request.mission.cutoff + timedelta(minutes=6)
        return selected

    monkeypatch.setattr(IsolatedScout, "select", expire_after_select)
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "FAILED" and prepared.reason == "scout_authority_denied"
    assert prepared.stage_history == ("STARTED", "FAILED") and not calls
    assert not ledger.has_pending(request.mission.tenant_id, request.mission.mission_id)


def test_changed_scout_worker_digest_denies_preparation_and_completion_replay(
    pg_config, monkeypatch
):
    api, request, grants, ledger, _, controller, clock, _, _ = make(pg_config, monkeypatch)
    original_definition = api.preparation_digest(request)
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "FROZEN"
    original_history = ledger.history(request.mission.tenant_id, request.mission.mission_id)
    monkeypatch.setattr(api, "scout_worker_sha256", lambda: "0" * 64)
    assert api.preparation_digest(request) != original_definition
    with pytest.raises(LedgerConflict):
        controller.prepare(request, principals=grants)
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    with pytest.raises(LedgerConflict):
        controller.complete(completion(api, request, prepared), principals=grants)
    assert ledger.history(request.mission.tenant_id, request.mission.mission_id) == original_history


def test_restored_book_cannot_commit_outcomes_that_conflict_with_saved_experiment(
    pg_config,
    monkeypatch,
):
    api, request, grants, ledger, book, controller, clock, _, submission = make(
        pg_config, monkeypatch
    )
    prepared = controller.prepare(request, principals=grants)
    original_forecast = book.frozen(
        request.mission.tenant_id, request.mission.mission_id, authority=submission
    )
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    resolved = completion(api, request, prepared)
    packet = controller.complete(resolved, principals=grants)
    with pg_config.connect() as db:
        db.execute(
            sql.SQL(
                "UPDATE {} SET outcomes=NULL,outcomes_sha256=NULL WHERE tenant=%s AND mission=%s"
            ).format(book.table),
            (request.mission.tenant_id, request.mission.mission_id),
        )
    value = resolved.outcomes.model_dump()
    value["outcomes"][0]["outcome"] = 0
    mismatch = api.CompletionRequest(
        preparation=request, outcomes=OutcomeBundle.model_validate(value)
    )
    writes = []
    original_resolve = book.resolve

    def tracked(*args, **kwargs):
        writes.append(1)
        return original_resolve(*args, **kwargs)

    monkeypatch.setattr(book, "resolve", tracked)
    with pytest.raises(api.PhaseDenied):
        controller.complete(mismatch, principals=grants)
    assert not writes, "incompatible restored resolution was written before ledger validation"
    with pg_config.connect() as db:
        row = db.execute(
            sql.SQL(
                "SELECT outcomes IS NULL,outcomes_sha256 IS NULL FROM {} "
                "WHERE tenant=%s AND mission=%s"
            ).format(book.table),
            (request.mission.tenant_id, request.mission.mission_id),
        ).fetchone()
    assert row == (True, True)
    assert (
        book.frozen(request.mission.tenant_id, request.mission.mission_id, authority=submission)
        == original_forecast
    )
    # Explicitly supported repair is exact previously bound content, never a
    # different outcome inferred from a stale or partially restored checkpoint.
    assert controller.complete(resolved, principals=grants) == packet
    assert len(ledger.history(request.mission.tenant_id, request.mission.mission_id)) == 7


def test_synthesize_reauthorizes_after_reservation_before_dispatch(pg_config, monkeypatch):
    _, request, grants, ledger, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    grants[Capability.SYNTHESIZE] = grants[Capability.SYNTHESIZE].model_copy(
        update={"expires_at": clock[0] + timedelta(seconds=1)}
    )
    original_reserve = ledger.reserve_execution

    def advance(*args, **kwargs):
        result = original_reserve(*args, **kwargs)
        clock[0] += timedelta(seconds=2)
        return result

    monkeypatch.setattr(ledger, "reserve_execution", advance)
    monkeypatch.setattr(
        IsolatedSynthesizer,
        "synthesize",
        lambda *a, **k: pytest.fail("expired post-reservation dispatch"),
    )
    with pytest.raises(PolicyDenied):
        controller.prepare(request, principals=grants)
    history = ledger.history(request.mission.tenant_id, request.mission.mission_id)
    assert tuple(e.stage for e in history) == (Stage.STARTED, Stage.SCOUTED, Stage.FAILED)
    assert not ledger.has_pending(request.mission.tenant_id, request.mission.mission_id)
    fresh = laboratory_principals(request.mission, now=clock[0])
    assert controller.prepare(request, principals=fresh).status == "FAILED" and not calls


@pytest.mark.parametrize("fault", ["extra_capability", "wrong_definition"])
def test_phased_synthesis_preflight_denies_before_worker_launch(pg_config, monkeypatch, fault):
    import zero_day.isolated_synthesis as boundary

    _, request, grants, ledger, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    if fault == "extra_capability":
        grants[Capability.SYNTHESIZE] = grants[Capability.SYNTHESIZE].model_copy(
            update={"capabilities": frozenset({Capability.SYNTHESIZE, Capability.ARBITRATE})}
        )
    else:
        original_registry = boundary.primitive_registry

        def changed_registry():
            return tuple(
                item.model_copy(update={"artifact_sha256": "0" * 64})
                if item.name == "Synthesizer"
                else item
                for item in original_registry()
            )

        monkeypatch.setattr(boundary, "primitive_registry", changed_registry)
    original_run = controller.sandbox.run

    def deny_worker(command, *args, **kwargs):
        if (any(str(part).endswith("worker.py") for part in command)
                and not any("genesis-scout-" in str(part) for part in command)):
            pytest.fail("unqualified phased worker launched")
        return original_run(command, *args, **kwargs)

    monkeypatch.setattr(controller.sandbox, "run", deny_worker)
    prepared = controller.prepare(request, principals=grants)
    assert prepared.status == "FAILED" and prepared.reason == "execution_rejected"
    history = ledger.history(request.mission.tenant_id, request.mission.mission_id)
    assert tuple(e.stage for e in history) == (
        Stage.STARTED,
        Stage.SCOUTED,
        Stage.FAILED,
    )
    assert not ledger.has_pending(request.mission.tenant_id, request.mission.mission_id)
    assert not calls
    fresh = laboratory_principals(request.mission, now=clock[0])
    assert controller.prepare(request, principals=fresh) == prepared


def test_phased_synthesis_rechecks_cutoff_after_registry_before_launch(pg_config, monkeypatch):
    import zero_day.isolated_synthesis as boundary

    _, request, grants, ledger, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    original_registry = boundary.primitive_registry

    def delayed_registry():
        result = original_registry()
        clock[0] = request.mission.cutoff
        return result

    monkeypatch.setattr(boundary, "primitive_registry", delayed_registry)
    original_run = controller.sandbox.run

    def deny_worker(command, *args, **kwargs):
        if (any(str(part).endswith("worker.py") for part in command)
                and not any("genesis-scout-" in str(part) for part in command)):
            pytest.fail("post-cutoff phased worker launched")
        return original_run(command, *args, **kwargs)

    monkeypatch.setattr(controller.sandbox, "run", deny_worker)
    with pytest.raises(PolicyDenied, match="cutoff expired"):
        controller.prepare(request, principals=grants)
    history = ledger.history(request.mission.tenant_id, request.mission.mission_id)
    assert tuple(e.stage for e in history) == (
        Stage.STARTED,
        Stage.SCOUTED,
        Stage.FAILED,
    )
    assert not ledger.has_pending(request.mission.tenant_id, request.mission.mission_id)
    assert not calls
    fresh = laboratory_principals(request.mission, now=clock[0])
    replay = controller.prepare(request, principals=fresh)
    assert replay.status == "FAILED" and replay.reason == "dispatch_authority_denied"


def test_experiment_reauthorizes_after_resolution_before_scoring(pg_config, monkeypatch):
    api, request, _, ledger, book, controller, clock, calls, _ = make(pg_config, monkeypatch)
    prepared = controller.prepare(
        request, principals=laboratory_principals(request.mission, now=clock[0])
    )
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    grants = laboratory_principals(request.mission, now=clock[0])
    grants[Capability.EXPERIMENT] = grants[Capability.EXPERIMENT].model_copy(
        update={"expires_at": clock[0] + timedelta(seconds=1)}
    )
    resolved = completion(api, request, prepared)
    original_resolve, original_score = book.resolve, book.score

    def advance(*args, **kwargs):
        result = original_resolve(*args, **kwargs)
        clock[0] += timedelta(seconds=2)
        return result

    monkeypatch.setattr(book, "resolve", advance)
    monkeypatch.setattr(book, "score", lambda *a, **k: pytest.fail("expired post-resolution score"))
    with pytest.raises(PolicyDenied):
        controller.complete(resolved, principals=grants)
    assert len(ledger.history(request.mission.tenant_id, request.mission.mission_id)) == 3
    monkeypatch.setattr(book, "score", original_score)
    fresh = laboratory_principals(request.mission, now=clock[0])
    assert controller.complete(resolved, principals=fresh).outcome is Outcome.HELD
    assert len(calls) == 1


def rewrite_checkpoint_event(ledger, request, target_stage, change):
    """Forge only this test's owned chain, so application validation is reached.

    This does not claim authentication against a malicious database owner.
    """
    tenant, identity = request.mission.tenant_id, request.mission.mission_id
    events = ledger.history(tenant, identity)
    with ledger._db() as db:
        definition = db.execute(
            "SELECT definition FROM missions WHERE tenant=? AND mission=?", (tenant, identity)
        ).fetchone()[0]
        previous = "0" * 64
        for event in events:
            payload = json.loads(event.payload_json)
            if event.stage == target_stage:
                change(payload)
            rewritten = Event(
                event.sequence, event.event_id, event.stage, canonical(payload), previous, ""
            )
            digest = _digest(tenant, identity, definition, rewritten)
            db.execute(
                "UPDATE events SET payload=?,previous_hash=?,hash=? "
                "WHERE tenant=? AND mission=? AND seq=?",
                (rewritten.payload_json, previous, digest, tenant, identity, event.sequence),
            )
            previous = digest
        db.execute(
            "UPDATE missions SET last_hash=? WHERE tenant=? AND mission=?",
            (previous, tenant, identity),
        )
    assert len(ledger.history(tenant, identity)) == len(events)


def test_saved_forecast_before_observations_rejects_before_book_access(pg_config, monkeypatch):
    api, request, grants, ledger, book, controller, clock, _, _ = make(pg_config, monkeypatch)
    prepared = controller.prepare(request, principals=grants)

    def earlier(payload):
        payload["forecast_at"] = (
            request.observations[0].observed_at - timedelta(seconds=1)
        ).isoformat()

    rewrite_checkpoint_event(ledger, request, Stage.SYNTHESIZED, earlier)
    monkeypatch.setattr(
        book, "frozen", lambda *a, **k: pytest.fail("invalid saved chronology read book")
    )
    with pytest.raises(api.PhaseDenied):
        controller.prepare(request, principals=grants)
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    with pytest.raises(api.PhaseDenied):
        controller.complete(completion(api, request, prepared), principals=grants)


def test_malformed_saved_experiment_rejects_before_restored_book_write(pg_config, monkeypatch):
    api, request, grants, ledger, book, controller, clock, _, _ = make(pg_config, monkeypatch)
    prepared = controller.prepare(request, principals=grants)
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    resolved = completion(api, request, prepared)
    controller.complete(resolved, principals=grants)

    def malformed(payload):
        payload["results"][0]["summary"]["count"] = "24"

    rewrite_checkpoint_event(ledger, request, Stage.EXPERIMENTED, malformed)
    with pg_config.connect() as db:
        db.execute(
            sql.SQL(
                "UPDATE {} SET outcomes=NULL,outcomes_sha256=NULL WHERE tenant=%s AND mission=%s"
            ).format(book.table),
            (request.mission.tenant_id, request.mission.mission_id),
        )
    monkeypatch.setattr(
        book, "resolve", lambda *a, **k: pytest.fail("malformed ledger rewrote book")
    )
    with pytest.raises(api.PhaseDenied):
        controller.complete(resolved, principals=grants)


@pytest.mark.parametrize("operation", ["prepare", "complete"])
def test_initial_denial_does_not_register_or_dispatch(pg_config, monkeypatch, operation):
    api, request, grants, ledger, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    capability = Capability.SYNTHESIZE if operation == "prepare" else Capability.EXPERIMENT
    grants[capability] = grants[capability].model_copy(update={"expires_at": clock[0]})
    monkeypatch.setattr(
        ledger, "register", lambda *a, **k: pytest.fail("denied mission registered")
    )
    if operation == "prepare":
        with pytest.raises(PolicyDenied):
            controller.prepare(request, principals=grants)
    else:
        from types import SimpleNamespace

        resolved = completion(api, request, SimpleNamespace(forecast_sha256="a" * 64))
        with pytest.raises(PolicyDenied):
            controller.complete(resolved, principals=grants)
    assert not calls


def test_equivalent_timestamp_roundtrip_completes_same_frozen_mission(pg_config, monkeypatch):
    api, request, grants, _, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    prepared = controller.prepare(request, principals=grants)
    zone = timezone(timedelta(hours=2))
    equivalent = request.model_copy(
        update={
            "mission": request.mission.model_copy(
                update={"cutoff": request.mission.cutoff.astimezone(zone)}
            ),
            "observations": tuple(
                item.model_copy(update={"observed_at": item.observed_at.astimezone(zone)})
                for item in request.observations
            ),
        }
    )
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    packet = controller.complete(completion(api, equivalent, prepared), principals=grants)
    assert packet.outcome is Outcome.HELD and len(calls) == 1
    assert controller.complete(completion(api, request, prepared), principals=grants) == packet


def test_concurrent_conflicting_completions_have_one_resolution(pg_config, monkeypatch):
    api, request, grants, ledger, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    ready = controller.prepare(request, principals=grants)
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    first = completion(api, request, ready)
    value = first.outcomes.model_dump()
    value["outcomes"][0]["outcome"] = 0
    second = api.CompletionRequest(
        preparation=request, outcomes=OutcomeBundle.model_validate(value)
    )
    barrier = threading.Barrier(2)

    def compete(value):
        barrier.wait(timeout=5)
        try:
            return controller.complete(value, principals=grants)
        except (MissionBusy, ForecastBookDenied) as exc:
            return exc

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(compete, (first, second)))
    packets = [r for r in results if isinstance(r, api.PhasedIntelligencePacket)]
    assert len(packets) == 1 and len(calls) == 1
    assert len(ledger.history(request.mission.tenant_id, request.mission.mission_id)) == 7
    winner = first if isinstance(results[0], api.PhasedIntelligencePacket) else second
    assert controller.complete(winner, principals=grants) == packets[0]


@pytest.mark.parametrize("point", ["reserved", "frozen"])
def test_owned_client_sigkill_preserves_phase_boundary(pg_config, monkeypatch, point):
    api, request, grants, ledger, _, controller, clock, calls, _ = make(pg_config, monkeypatch)
    root = Path(__file__).resolve().parents[2]
    config = {
        "socket_dir": str(pg_config.socket_dir),
        "data_dir": str(pg_config.data_dir),
        "owned_root": str(pg_config.owned_root),
        "database": pg_config.database,
        "user": pg_config.user,
        "port": pg_config.port,
        "lab_id": pg_config.lab_id,
    }
    code = f"""
import sys,json,time
from pathlib import Path
sys.path.insert(0,{str(root / "src")!r})
from zero_day.phased_controller import PreparationRequest,PhasedController
from zero_day.postgres import PostgresConfig,PostgresLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.forecast_book import SubmissionAuthority,ResolutionAuthority,ScoringAuthority
from zero_day.controller import laboratory_principals
from zero_day.isolation import SandboxRunner
data=json.loads(sys.argv[1])
for key in ('socket_dir','data_dir','owned_root'):data[key]=Path(data[key])
config=PostgresConfig(**data)
request=PreparationRequest.model_validate_json(sys.argv[3])
ledger=PostgresLedger(config,schema=sys.argv[2])
s,r,c=SubmissionAuthority(),ResolutionAuthority(),ScoringAuthority()
book=PostgresForecastBook(config,schema=sys.argv[2],submission_authority=s,
                         resolution_authority=r,scoring_authority=c)
owner,name=(ledger,'reserve_execution') if sys.argv[4]=='reserved' else (book,'submit')
original=getattr(owner,name)
def pause(*args,**kwargs):
 result=original(*args,**kwargs)
 print('PHASE_BOUNDARY_COMMITTED',flush=True)
 time.sleep(60)
 return result
setattr(owner,name,pause)
clock=lambda:request.observations[0].observed_at
controller=PhasedController(ledger,book,SandboxRunner(),submission_authority=s,
                           resolution_authority=r,scoring_authority=c,clock=clock)
controller.prepare(request,principals=laboratory_principals(request.mission,now=clock()))
"""
    child = subprocess.Popen(  # noqa: S603 -- own fixed public-synthetic helper only
        [
            sys.executable,
            "-I",
            "-c",
            code,
            json.dumps(config),
            ledger.schema,
            request.model_dump_json(),
            point,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
        text=True,
    )
    try:
        assert child.stdout is not None
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            assert selector.select(timeout=10), "owned phase helper never reached boundary"
        assert child.stdout.readline().strip() == "PHASE_BOUNDARY_COMMITTED"
        os.kill(child.pid, signal.SIGKILL)
        assert child.wait(timeout=5) == -signal.SIGKILL
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
        if child.stdout:
            child.stdout.close()
        if child.stderr:
            child.stderr.close()
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    prepared = controller.prepare(request, principals=grants)
    assert not calls  # The parent never reruns the helper's cognitive attempt.
    if point == "reserved":
        assert prepared.status == "FAILED" and prepared.reason == "abandoned_execution"
    else:
        assert prepared.status == "FROZEN"
        packet = controller.complete(completion(api, request, prepared), principals=grants)
        assert len(packet.stage_history) == 7 and packet.outcome is Outcome.HELD


def test_sigkill_after_resolution_commit_recovers_without_skipping_stages(pg_config, monkeypatch):
    api, request, grants, ledger, book, controller, clock, calls, _ = make(
        pg_config, monkeypatch
    )
    ready = controller.prepare(request, principals=grants)
    assert ready.status == "FROZEN"
    clock[0] = request.mission.cutoff + timedelta(seconds=2)
    resolved = completion(api, request, ready)
    root = Path(__file__).resolve().parents[2]
    config = {
        "socket_dir": str(pg_config.socket_dir),
        "data_dir": str(pg_config.data_dir),
        "owned_root": str(pg_config.owned_root),
        "database": pg_config.database,
        "user": pg_config.user,
        "port": pg_config.port,
        "lab_id": pg_config.lab_id,
    }
    code = f"""
import json,sys,time
from datetime import timedelta
from pathlib import Path
sys.path.insert(0,{str(root / "src")!r})
from zero_day.phased_controller import CompletionRequest,PhasedController
from zero_day.postgres import PostgresConfig,PostgresLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.forecast_book import SubmissionAuthority,ResolutionAuthority,ScoringAuthority
from zero_day.controller import laboratory_principals
from zero_day.isolation import SandboxRunner
data=json.loads(sys.argv[1])
for key in ('socket_dir','data_dir','owned_root'):data[key]=Path(data[key])
config=PostgresConfig(**data)
request=CompletionRequest.model_validate_json(sys.argv[3])
ledger=PostgresLedger(config,schema=sys.argv[2])
s,r,c=SubmissionAuthority(),ResolutionAuthority(),ScoringAuthority()
book=PostgresForecastBook(config,schema=sys.argv[2],submission_authority=s,
                          resolution_authority=r,scoring_authority=c)
original=book.resolve
def pause(*args,**kwargs):
 result=original(*args,**kwargs)
 print('RESOLUTION_COMMITTED',flush=True)
 time.sleep(60)
 return result
book.resolve=pause
clock=lambda:request.preparation.mission.cutoff+timedelta(seconds=2)
controller=PhasedController(ledger,book,SandboxRunner(),submission_authority=s,
                            resolution_authority=r,scoring_authority=c,clock=clock)
grants=laboratory_principals(request.preparation.mission,
                             now=request.preparation.observations[0].observed_at)
controller.complete(request,principals=grants)
"""
    child = subprocess.Popen(  # noqa: S603 -- fixed child against this owned PostgreSQL session
        [sys.executable, "-I", "-c", code, json.dumps(config), ledger.schema,
         resolved.model_dump_json()],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
        text=True,
    )
    try:
        assert child.stdout is not None
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            assert selector.select(timeout=10), "owned child never committed resolution"
        assert child.stdout.readline().strip() == "RESOLUTION_COMMITTED"
        os.kill(child.pid, signal.SIGKILL)
        assert child.wait(timeout=5) == -signal.SIGKILL
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
        if child.stdout:
            child.stdout.close()
        if child.stderr:
            child.stderr.close()

    tenant, identity = request.mission.tenant_id, request.mission.mission_id
    assert tuple(event.stage for event in ledger.history(tenant, identity)) == (
        Stage.STARTED, Stage.SCOUTED, Stage.SYNTHESIZED
    )
    stored = book.score(tenant, identity, authority=controller.scoring)
    assert stored.forecast_sha256 == ready.forecast_sha256
    assert stored.outcomes_sha256 == outcome_digest(resolved.outcomes)

    # A new controller and book must resume the exact stored resolution; the
    # previous child and its in-memory state are gone.
    submission, resolution, scoring = (
        SubmissionAuthority(), ResolutionAuthority(), ScoringAuthority()
    )
    fresh_ledger = PostgresLedger(pg_config, schema=ledger.schema)
    fresh_book = PostgresForecastBook(
        pg_config, schema=ledger.schema, submission_authority=submission,
        resolution_authority=resolution, scoring_authority=scoring,
    )
    fresh = api.PhasedController(
        fresh_ledger, fresh_book, SandboxRunner(),
        submission_authority=submission, resolution_authority=resolution,
        scoring_authority=scoring, clock=lambda: clock[0],
    )
    changed_data = resolved.outcomes.model_dump()
    changed_data["outcomes"][0]["outcome"] = 0
    changed = api.CompletionRequest(
        preparation=request, outcomes=OutcomeBundle.model_validate(changed_data)
    )
    with pytest.raises((ForecastBookDenied, api.PhaseDenied)):
        fresh.complete(changed, principals=grants)
    packet = fresh.complete(resolved, principals=grants)
    assert packet.outcome is Outcome.HELD and packet.certification == "HELD"
    assert len(packet.stage_history) == 7 and len(calls) == 1
    assert fresh.complete(resolved, principals=grants) == packet
    with pytest.raises((ForecastBookDenied, api.PhaseDenied)):
        fresh.complete(changed, principals=grants)


def test_book_absence_has_a_distinct_error(pg_config):
    api = importlib.import_module("zero_day.forecast_book")
    assert hasattr(api, "ForecastBookMissing"), "missing and corrupt freezes must differ"
    submission, resolution, scoring = (
        SubmissionAuthority(),
        ResolutionAuthority(),
        ScoringAuthority(),
    )
    book = PostgresForecastBook(
        pg_config,
        schema="genesis_" + uuid.uuid4().hex,
        submission_authority=submission,
        resolution_authority=resolution,
        scoring_authority=scoring,
    )
    with pytest.raises(api.ForecastBookMissing):
        book.frozen("tenant", "absent", authority=submission)


@pytest.mark.parametrize("kind", ["positive", "negative"])
def test_actual_clock_phase_loop(pg_config, monkeypatch, kind):
    api, request, grants, _, _, controller, _, calls, _ = make(
        pg_config, monkeypatch, kind=kind, real_clock=True
    )
    ready = controller.prepare(request, principals=grants)
    assert ready.status == "FROZEN"
    deadline = time.monotonic() + 45
    while datetime.now(UTC) <= request.mission.cutoff:
        assert time.monotonic() < deadline, "actual cutoff wait exceeded bounded test window"
        time.sleep(0.05)
    stamp = datetime.now(UTC)
    packet = controller.complete(
        completion(api, request, ready, kind=kind, stamp=stamp), principals=grants
    )
    assert packet.outcome is (Outcome.HELD if kind == "positive" else Outcome.NO_DISCOVERY)
    assert len(calls) == 1 and packet.certification == "HELD"
