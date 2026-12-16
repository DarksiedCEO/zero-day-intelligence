"""Focused legacy-controller controls for the isolated Adversary boundary."""

from __future__ import annotations

from datetime import timedelta

import pytest

import zero_day.controller as module
from zero_day.contracts import Outcome
from zero_day.controller import Controller, laboratory_principals
from zero_day.fixtures import synthetic_fixture
from zero_day.isolation import SandboxRunner, SandboxUnavailable
from zero_day.ledger import Ledger, Stage
from zero_day.policy import Capability
from zero_day.primitives import PrimitiveError, adversary, synthesize


def _controller(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> tuple[Controller, object, object, object]:
    # Unit-only shortcut: preserve the real Scout, Experimenter, ledger, and
    # challenge boundary while replacing the separately tested synthesis worker.
    monkeypatch.setattr(
        Controller, "_synthesize", lambda self, mission, selected: synthesize(selected, mission)
    )
    mission, observations, cases = synthetic_fixture("positive")
    controller = Controller(Ledger(tmp_path / "ledger.sqlite"), SandboxRunner())
    return controller, mission, observations, cases


def _stages(controller: Controller, mission) -> tuple[str, ...]:
    return tuple(
        event.stage.value
        for event in controller.ledger.history(mission.tenant_id, mission.mission_id)
    )


def test_challenge_sandbox_unavailable_is_durable_and_never_falls_back(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    controller, mission, observations, cases = _controller(monkeypatch, tmp_path)
    calls = 0

    class Unavailable:
        def __init__(self, _sandbox):
            pass

        def challenge(self, *_args, **_kwargs):
            nonlocal calls
            calls += 1
            raise SandboxUnavailable("deliberate challenge backend outage")

    monkeypatch.setattr(module, "IsolatedAdversary", Unavailable)
    grants = laboratory_principals(mission, now=mission.cutoff)
    first = controller.run(mission, observations, cases, principals=grants, now=mission.cutoff)
    assert first.outcome is Outcome.HELD and first.reason == "sandbox_unavailable"
    assert _stages(controller, mission) == (
        "STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED", "FAILED"
    )
    assert not controller.ledger.has_pending(mission.tenant_id, mission.mission_id)
    again = controller.run(mission, observations, cases, principals=grants, now=mission.cutoff)
    assert again == first and calls == 1


def test_expired_challenge_grant_after_worker_does_not_append_stage(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    controller, mission, observations, cases = _controller(monkeypatch, tmp_path)
    ticks = iter((0, 1_000, 100_000))
    monkeypatch.setattr(controller, "_clock_ns", lambda: next(ticks))
    grants = laboratory_principals(mission, now=mission.cutoff)
    grants[Capability.CHALLENGE] = grants[Capability.CHALLENGE].model_copy(
        update={"expires_at": mission.cutoff + timedelta(microseconds=50)}
    )
    calls = 0

    class CompletesAfterExpiry:
        def __init__(self, _sandbox):
            pass

        def challenge(self, _mission, results, *, principal, clock):
            nonlocal calls
            calls += 1
            assert principal.capabilities == frozenset({Capability.CHALLENGE})
            return adversary(results, synthetic=True)

    monkeypatch.setattr(module, "IsolatedAdversary", CompletesAfterExpiry)
    packet = controller.run(mission, observations, cases, principals=grants, now=mission.cutoff)
    assert packet.outcome is Outcome.FAILED and packet.reason == "policy_denied"
    assert "CHALLENGED" not in _stages(controller, mission)
    assert _stages(controller, mission)[-1] == "FAILED"
    assert calls == 1


def test_removed_challenge_grant_after_worker_fails_closed(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    controller, mission, observations, cases = _controller(monkeypatch, tmp_path)
    grants = laboratory_principals(mission, now=mission.cutoff)

    class RemovesGrant:
        def __init__(self, _sandbox):
            pass

        def challenge(self, _mission, results, *, principal, clock):
            grants.pop(Capability.CHALLENGE)
            return adversary(results, synthetic=True)

    monkeypatch.setattr(module, "IsolatedAdversary", RemovesGrant)
    packet = controller.run(mission, observations, cases, principals=grants, now=mission.cutoff)
    assert packet.outcome is Outcome.FAILED and packet.reason == "policy_denied"
    assert "CHALLENGED" not in _stages(controller, mission)
    assert _stages(controller, mission)[-1] == "FAILED"


def test_mismatched_challenge_never_advances_and_does_not_retry(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    controller, mission, observations, cases = _controller(monkeypatch, tmp_path)
    calls = 0

    class Mismatch:
        def __init__(self, _sandbox):
            pass

        def challenge(self, *_args, **_kwargs):
            nonlocal calls
            calls += 1
            raise PrimitiveError("worker differs from trusted computation")

    monkeypatch.setattr(module, "IsolatedAdversary", Mismatch)
    grants = laboratory_principals(mission, now=mission.cutoff)
    first = controller.run(mission, observations, cases, principals=grants, now=mission.cutoff)
    assert first.outcome is Outcome.FAILED and first.reason == "execution_rejected"
    assert "CHALLENGED" not in _stages(controller, mission)
    second = controller.run(mission, observations, cases, principals=grants, now=mission.cutoff)
    assert second == first and calls == 1


def test_interrupted_challenge_reservation_prevents_relaunch(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    controller, mission, observations, cases = _controller(monkeypatch, tmp_path)
    calls = 0

    class Interrupted:
        def __init__(self, _sandbox):
            pass

        def challenge(self, *_args, **_kwargs):
            nonlocal calls
            calls += 1
            raise KeyboardInterrupt("deliberate worker interruption")

    monkeypatch.setattr(module, "IsolatedAdversary", Interrupted)
    grants = laboratory_principals(mission, now=mission.cutoff)
    with pytest.raises(KeyboardInterrupt):
        controller.run(mission, observations, cases, principals=grants, now=mission.cutoff)
    assert controller.ledger.has_pending(mission.tenant_id, mission.mission_id)
    assert "CHALLENGED" not in _stages(controller, mission)
    packet = controller.run(mission, observations, cases, principals=grants, now=mission.cutoff)
    assert packet.outcome is Outcome.FAILED and packet.reason == "abandoned_execution"
    assert _stages(controller, mission)[-1] == "FAILED"
    assert calls == 1


@pytest.mark.parametrize("interrupted_stage", (Stage.ARBITRATED, Stage.HELD))
def test_committed_challenge_replays_without_relaunch(
    monkeypatch: pytest.MonkeyPatch, tmp_path, interrupted_stage: Stage
) -> None:
    controller, mission, observations, cases = _controller(monkeypatch, tmp_path)
    grants = laboratory_principals(mission, now=mission.cutoff)
    worker_calls = 0

    class FirstChallenge:
        def __init__(self, _sandbox):
            pass

        def challenge(self, _mission, results, *, principal, clock):
            nonlocal worker_calls
            worker_calls += 1
            return adversary(results, synthetic=True)

    monkeypatch.setattr(module, "IsolatedAdversary", FirstChallenge)
    append = controller.ledger.append

    def interrupt(tenant, mission_id, event_id, stage, payload):
        if stage is interrupted_stage:
            raise KeyboardInterrupt("controlled post-challenge interruption")
        return append(tenant, mission_id, event_id, stage, payload)

    monkeypatch.setattr(controller.ledger, "append", interrupt)
    with pytest.raises(KeyboardInterrupt):
        controller.run(mission, observations, cases, principals=grants, now=mission.cutoff)
    monkeypatch.setattr(controller.ledger, "append", append)
    assert worker_calls == 1
    assert not controller.ledger.has_pending(mission.tenant_id, mission.mission_id)
    assert _stages(controller, mission)[-1] == (
        "CHALLENGED" if interrupted_stage is Stage.ARBITRATED else "ARBITRATED"
    )

    class MustNotRelaunch:
        def __init__(self, _sandbox):
            pytest.fail("committed challenge must replay without a new worker")

    monkeypatch.setattr(module, "IsolatedAdversary", MustNotRelaunch)
    resumed = controller.run(mission, observations, cases, principals=grants, now=mission.cutoff)
    assert resumed.outcome is Outcome.HELD, (resumed.reason, _stages(controller, mission))
    assert _stages(controller, mission) == (
        "STARTED", "SCOUTED", "SYNTHESIZED", "EXPERIMENTED",
        "CHALLENGED", "ARBITRATED", "HELD",
    )
    assert worker_calls == 1


def test_extra_challenge_authority_is_denied_before_worker_launch(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    controller, mission, observations, cases = _controller(monkeypatch, tmp_path)
    grants = laboratory_principals(mission, now=mission.cutoff)
    grants[Capability.CHALLENGE] = grants[Capability.CHALLENGE].model_copy(
        update={"capabilities": frozenset({Capability.CHALLENGE, Capability.ARBITRATE})}
    )

    class MustNotLaunch(SandboxRunner):
        def self_test(self, _paths):
            pytest.fail("extra challenge authority must be denied before sandbox startup")

        def run(self, *_args, **_kwargs):
            pytest.fail("extra challenge authority must be denied before worker launch")

    controller.sandbox = MustNotLaunch()
    packet = controller.run(mission, observations, cases, principals=grants, now=mission.cutoff)
    assert packet.outcome is Outcome.FAILED and packet.reason == "policy_denied"
    assert "CHALLENGED" not in _stages(controller, mission)
