"""Closed challenge wire and data-only isolation negative controls."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from zero_day.challenge_worker import process_request
from zero_day.contracts import Mission
from zero_day.evaluation import EvaluationSummary
from zero_day.isolated_adversary import IsolatedAdversary
from zero_day.isolation import SandboxResult, SandboxRunner
from zero_day.policy import Capability, PolicyDenied, Principal
from zero_day.primitives import CandidateResult, PrimitiveError, adversary


def _scope():
    now = datetime(2026, 12, 16, 12, tzinfo=UTC)
    mission = Mission(tenant_id="tenant", mission_id="mission", cutoff=now)
    principal = Principal(
        principal_id="adversary",
        tenant_id="tenant",
        mission_id="mission",
        capabilities=frozenset({Capability.CHALLENGE}),
        expires_at=now + timedelta(hours=1),
    )
    result = CandidateResult(
        hypothesis_id="h-1",
        summary=EvaluationSummary(
            count=24,
            brier=0.1,
            baseline_brier=0.25,
            log_loss=0.2,
            baseline_log_loss=0.3,
            brier_improvement=0.15,
        ),
    )
    return mission, principal, (result,), now + timedelta(seconds=1)


def test_worker_rejects_open_or_invalid_challenge_wire():
    request = {
        "action": "challenge",
        "synthetic": True,
        "results": [{"count": 24, "brier_improvement": 0.15}],
    }
    assert process_request(request)["candidate_count"] == 1
    with pytest.raises(ValueError):
        process_request({**request, "authority": "granted"})
    with pytest.raises(ValueError):
        process_request({**request, "results": [{"count": True, "brier_improvement": 0.15}]})
    with pytest.raises(ValueError):
        process_request({**request, "results": [{"count": 24, "brier_improvement": -2.0}]})


class _ResponseSandbox:
    def __init__(self, response):
        self.response = response
        self.launched = False

    def self_test(self, _protected):
        from zero_day.isolation import IsolationCheck, IsolationReport

        return IsolationReport("test", (IsolationCheck("positive", True, "test"),))

    def run(self, *_args, **_kwargs):
        self.launched = True
        return SandboxResult(0, self.response, "")


def test_adversary_rejects_worker_attempt_to_remove_counterevidence():
    mission, principal, results, now = _scope()
    sandbox = _ResponseSandbox(json.dumps({"concerns": [], "candidate_count": 1}))
    with pytest.raises(PrimitiveError, match="trusted computation"):
        IsolatedAdversary(sandbox).challenge(
            mission, results, principal=principal, clock=lambda: now
        )
    assert sandbox.launched


def test_adversary_denies_expired_session_before_worker_launch():
    mission, principal, results, now = _scope()
    sandbox = _ResponseSandbox(json.dumps(adversary(results, synthetic=True).model_dump()))
    with pytest.raises(PolicyDenied):
        IsolatedAdversary(sandbox).challenge(
            mission,
            results,
            principal=principal.model_copy(update={"expires_at": now - timedelta(seconds=1)}),
            clock=lambda: now,
        )
    assert not sandbox.launched


def test_adversary_denies_extra_capability_before_worker_launch():
    mission, principal, results, now = _scope()
    sandbox = _ResponseSandbox(json.dumps(adversary(results, synthetic=True).model_dump()))
    with pytest.raises(PolicyDenied, match="singular"):
        IsolatedAdversary(sandbox).challenge(
            mission,
            results,
            principal=principal.model_copy(
                update={"capabilities": frozenset({Capability.CHALLENGE, Capability.ARBITRATE})}
            ),
            clock=lambda: now,
        )
    assert not sandbox.launched


def test_real_isolated_adversary_runs_with_minimal_wire():
    mission, principal, results, now = _scope()
    service = IsolatedAdversary(SandboxRunner())
    result = service.challenge(mission, results, principal=principal, clock=lambda: now)
    assert result == adversary(results, synthetic=True)
    wire = json.loads(service.last_input)
    assert set(wire) == {"action", "synthetic", "results"}
    assert set(wire["results"][0]) == {"count", "brier_improvement"}
