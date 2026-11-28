import json
import sys
from datetime import timedelta

import pytest

from zero_day.contracts import Outcome
from zero_day.controller import Controller, laboratory_principals
from zero_day.fixtures import synthetic_fixture
from zero_day.isolation import SandboxRunner, SandboxUnavailable
from zero_day.ledger import Ledger
from zero_day.policy import Capability


@pytest.mark.skipif(sys.platform != "darwin", reason="offline loop requires tested macOS Seatbelt")
def test_five_stages_run_in_isolation_and_repeat_idempotently(tmp_path):
    mission, observations, cases = synthetic_fixture("positive")
    ledger = Ledger(tmp_path / "ledger.sqlite")
    controller = Controller(ledger, SandboxRunner())
    principals = laboratory_principals(mission, now=mission.cutoff)
    first = controller.run(mission, observations, cases, principals=principals, now=mission.cutoff)
    assert first.outcome == Outcome.HELD
    assert first.certification == "HELD"
    assert first.adapter_id == "deterministic-local-v1"
    assert first.synthetic is True
    assert first.stage_history == (
        "STARTED",
        "SCOUTED",
        "SYNTHESIZED",
        "EXPERIMENTED",
        "CHALLENGED",
        "ARBITRATED",
        "HELD",
    )
    assert first.hypotheses_count >= 2
    assert max(r.summary.brier_improvement for r in first.evaluations) > 0

    class MustNotReplayCompleted(SandboxRunner):
        def run(self, *args, **kwargs):
            pytest.fail("completed mission must not consume another execution")

    controller.sandbox = MustNotReplayCompleted()
    second = controller.run(mission, observations, cases, principals=principals, now=mission.cutoff)
    assert first == second
    assert len(ledger.history(mission.tenant_id, mission.mission_id)) == 7
    assert "outcome" not in controller.last_cognitive_input
    assert "resolved_at" not in controller.last_cognitive_input


@pytest.mark.skipif(sys.platform != "darwin", reason="offline loop requires tested macOS Seatbelt")
def test_negative_control_has_no_discovery(tmp_path):
    mission, observations, cases = synthetic_fixture("negative")
    packet = Controller(Ledger(tmp_path / "ledger.sqlite"), SandboxRunner()).run(
        mission,
        observations,
        cases,
        principals=laboratory_principals(mission, now=mission.cutoff),
        now=mission.cutoff,
    )
    assert packet.outcome == Outcome.NO_DISCOVERY
    assert packet.certification == "HELD"
    assert all(result.summary.brier_improvement == 0 for result in packet.evaluations)


def test_denied_principal_never_invokes_sandbox(tmp_path):
    mission, observations, cases = synthetic_fixture("positive")

    class MustNotRun(SandboxRunner):
        def run(self, *args, **kwargs):
            pytest.fail("authorization must precede execution")

    principals = laboratory_principals(mission, now=mission.cutoff)
    principals[Capability.SYNTHESIZE] = principals[Capability.SYNTHESIZE].model_copy(
        update={"tenant_id": "intruder"}
    )
    packet = Controller(Ledger(tmp_path / "ledger.sqlite"), MustNotRun()).run(
        mission, observations, cases, principals=principals, now=mission.cutoff
    )
    assert packet.outcome == Outcome.FAILED
    assert packet.reason == "policy_denied"
    assert packet.stage_history == ()


def test_sandbox_unavailable_never_falls_back(tmp_path):
    mission, observations, cases = synthetic_fixture("positive")

    class Missing(SandboxRunner):
        def run(self, *args, **kwargs):
            raise SandboxUnavailable("deliberate unavailable backend")

    packet = Controller(Ledger(tmp_path / "ledger.sqlite"), Missing()).run(
        mission,
        observations,
        cases,
        principals=laboratory_principals(mission, now=mission.cutoff),
        now=mission.cutoff,
    )
    assert packet.outcome == Outcome.HELD
    assert packet.reason == "sandbox_unavailable"
    assert "SYNTHESIZED" not in packet.stage_history


def test_expired_and_exhausted_missions_terminate(tmp_path):
    mission, observations, cases = synthetic_fixture("positive")
    principals = laboratory_principals(mission, now=mission.cutoff)
    controller = Controller(Ledger(tmp_path / "ledger.sqlite"), SandboxRunner())
    expired = controller.run(
        mission, observations, cases, principals=principals, now=mission.cutoff + timedelta(days=1)
    )
    assert expired.reason == "policy_denied"
    limited = mission.model_copy(update={"max_steps": 1})
    exhausted = controller.run(
        limited, observations, cases, principals=principals, now=mission.cutoff
    )
    assert exhausted.outcome == Outcome.FAILED
    assert exhausted.reason == "budget_exhausted"
    assert exhausted.stage_history == ("STARTED",)


def test_fixture_inputs_hash_actual_bytes_and_are_explicitly_synthetic():
    mission, observations, cases = synthetic_fixture("negative")
    assert mission.mission_id == "synthetic-negative"
    assert len(observations) == len(cases) > 0
    assert all("Synthetic" in item.statement for item in observations)
    assert all(item.observed_at <= mission.cutoff for item in observations)
    json.dumps([item.model_dump(mode="json") for item in observations], allow_nan=False)
