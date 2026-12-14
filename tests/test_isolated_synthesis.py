import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from zero_day.fixtures import synthetic_fixture
from zero_day.isolated_synthesis import IsolatedSynthesizer, StartupProofFailed
from zero_day.isolation import IsolationReport, SandboxResult, SandboxRunner, SandboxViolation
from zero_day.policy import Capability, Principal
from zero_day.primitives import scout
from zero_day.registry import primitive_registry
from zero_day.specialist_qualification import SpecialistPreflightDenied


def _runtime_scope():
    from zero_day.contracts import Mission, Observation

    now = datetime(2026, 12, 13, 12, tzinfo=UTC)
    mission = Mission(tenant_id="tenant", mission_id="mission", cutoff=now + timedelta(hours=1))
    principal = Principal(
        principal_id="synthesizer",
        tenant_id="tenant",
        mission_id="mission",
        capabilities=frozenset({Capability.SYNTHESIZE}),
        expires_at=now + timedelta(minutes=30),
    )
    observation = Observation(
        observation_id="o",
        source_sha256="a" * 64,
        observed_at=now,
        statement="public synthetic observation",
        value=0.8,
        baseline_probability=0.5,
    )
    return mission, principal, observation, now


class _RuntimeSandbox:
    def __init__(self):
        self.launched = False
        self.invocation = None

    def self_test(self, protected):
        from zero_day.isolation import IsolationCheck

        return IsolationReport("test", (IsolationCheck("positive", True, "test"),))

    def run(self, *args, **kwargs):
        self.launched = True
        self.invocation = (args, kwargs)
        return SandboxResult(
            0,
            json.dumps(
                {
                    "hypotheses": [
                        {
                            "hypothesis_id": "h",
                            "observation_ids": ["o"],
                            "statement": "candidate",
                            "probability": 0.8,
                        }
                    ]
                }
            ),
            "",
        )


def test_source_dispatch_runs_only_after_exact_synthesizer_preflight():
    mission, principal, observation, now = _runtime_scope()
    sandbox = _RuntimeSandbox()
    hypotheses = IsolatedSynthesizer(sandbox)._synthesize(
        mission, (observation,), dispatch=(principal, lambda: now)
    )
    assert sandbox.launched
    assert hypotheses[0].observation_ids == ("o",)
    assert sandbox.invocation is not None
    argv = sandbox.invocation[0][0]
    options = sandbox.invocation[1]
    assert argv[1] == "-I"
    assert Path(argv[2]).name == "worker.py"
    assert Path(argv[3]).name == "input.json"
    assert options["read_roots"] == []
    assert options["timeout_seconds"] == 5
    assert options["max_output_bytes"] == 65536
    assert options["write_root"].name.startswith("genesis-cognitive-")


def test_changed_sandbox_invocation_policy_denies_before_launch(monkeypatch):
    from dataclasses import replace

    import zero_day.isolated_synthesis as boundary

    mission, principal, observation, now = _runtime_scope()
    sandbox = _RuntimeSandbox()
    monkeypatch.setattr(
        boundary, "SYNTH_SANDBOX_POLICY",
        replace(boundary.SYNTH_SANDBOX_POLICY, read_roots=(Path("/"),)),
    )
    with pytest.raises(SandboxViolation, match="fixed policy"):
        IsolatedSynthesizer(sandbox)._synthesize(
            mission, (observation,), dispatch=(principal, lambda: now)
        )
    assert not sandbox.launched


@pytest.mark.parametrize("fault", ["extra_capability", "wrong_definition", "copied_worker"])
def test_source_dispatch_preflight_denies_before_worker_launch(monkeypatch, fault):
    import zero_day.isolated_synthesis as boundary

    mission, principal, observation, now = _runtime_scope()
    if fault == "extra_capability":
        principal = principal.model_copy(
            update={
                "capabilities": frozenset(
                    {
                        Capability.SYNTHESIZE,
                        Capability.ARBITRATE,
                    }
                )
            }
        )
    elif fault == "wrong_definition":
        real_registry = primitive_registry()
        monkeypatch.setattr(
            boundary,
            "primitive_registry",
            lambda: tuple(
                item.model_copy(update={"artifact_sha256": "0" * 64})
                if item.name == "Synthesizer"
                else item
                for item in real_registry
            ),
        )
    else:
        original_write = Path.write_bytes

        def alter_copy(path, data):
            if path.name == "worker.py":
                data += b"\n# corrupted copy\n"
            return original_write(path, data)

        monkeypatch.setattr(Path, "write_bytes", alter_copy)
    sandbox = _RuntimeSandbox()
    with pytest.raises(SpecialistPreflightDenied):
        IsolatedSynthesizer(sandbox)._synthesize(
            mission, (observation,), dispatch=(principal, lambda: now)
        )
    assert not sandbox.launched


@pytest.mark.parametrize("expiry", ["cutoff", "session"])
def test_source_dispatch_rechecks_clock_after_registry_and_hash(monkeypatch, expiry):
    import zero_day.isolated_synthesis as boundary
    from zero_day.policy import PolicyDenied

    mission, principal, observation, now = _runtime_scope()
    if expiry == "cutoff":
        principal = principal.model_copy(
            update={"expires_at": mission.cutoff + timedelta(minutes=1)}
        )
        late = mission.cutoff + timedelta(microseconds=1)
    else:
        late = principal.expires_at
    readings = [now, late]
    original_registry = boundary.primitive_registry
    registry_seen = False

    def registry_after_stall():
        nonlocal registry_seen
        registry_seen = True
        return original_registry()

    monkeypatch.setattr(boundary, "primitive_registry", registry_after_stall)
    sandbox = _RuntimeSandbox()
    with pytest.raises(PolicyDenied, match="cutoff expired|session expired"):
        IsolatedSynthesizer(sandbox)._synthesize(
            mission, (observation,), dispatch=(principal, lambda: readings.pop(0))
        )
    assert registry_seen
    assert not readings
    assert not sandbox.launched


def test_real_isolated_synthesis_receives_no_labels():
    mission, observations, _ = synthetic_fixture("positive")
    service = IsolatedSynthesizer(SandboxRunner())
    result = service.synthesize(mission, scout(observations, mission))
    assert 1 <= len(result) <= mission.max_candidates
    assert "outcome" not in service.last_input and "resolved_at" not in service.last_input
    assert json.loads(service.last_input)["mission"] == {
        "max_candidates": mission.max_candidates,
        "max_generations": mission.max_generations,
    }


def test_failed_startup_does_not_launch_worker():
    class Denied:
        def self_test(self, protected):
            return IsolationReport("test", ())

        def run(self, *args, **kwargs):
            pytest.fail("failed startup dispatched worker")

    mission, observations, _ = synthetic_fixture("positive")
    with pytest.raises(StartupProofFailed):
        IsolatedSynthesizer(Denied()).synthesize(mission, observations)


@pytest.mark.parametrize("fault", ["duplicate", "foreign-source", "extra-authority", "failed"])
def test_bad_cognitive_envelopes_fail_closed(fault):
    class Response:
        def self_test(self, protected):
            from zero_day.isolation import IsolationCheck

            return IsolationReport("test", (IsolationCheck("positive", True, "test"),))

        def run(self, *args, **kwargs):
            item = {
                "hypothesis_id": "h",
                "observation_ids": ["obs-0"],
                "statement": "candidate",
                "probability": 0.8,
            }
            values = [item, item] if fault == "duplicate" else [item]
            if fault == "foreign-source":
                item["observation_ids"] = ["unregistered"]
            envelope = {"hypotheses": values}
            if fault == "extra-authority":
                envelope["authority"] = "grant"
            return SandboxResult(1 if fault == "failed" else 0, json.dumps(envelope), "")

    mission, observations, _ = synthetic_fixture("positive")
    with pytest.raises((ValueError, SandboxViolation)):
        IsolatedSynthesizer(Response()).synthesize(mission, observations)
