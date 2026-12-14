"""The SourceController Scout transport must fail closed on untrusted output."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from zero_day import cognitive_scout_worker as wire
from zero_day.contracts import Mission, Observation
from zero_day.isolated_scout import IsolatedScout, ScoutStartupProofFailed, scout_worker_sha256
from zero_day.isolation import (
    IsolationCheck,
    IsolationReport,
    SandboxResult,
    SandboxRunner,
    SandboxUnavailable,
    SandboxViolation,
)
from zero_day.policy import Capability, PolicyDenied, Principal
from zero_day.primitives import scout
from zero_day.specialist_qualification import SpecialistPreflightDenied


def _scope():
    now = datetime(2026, 12, 13, 12, tzinfo=UTC)
    mission = Mission(tenant_id="tenant", mission_id="mission", cutoff=now + timedelta(hours=1))
    principal = Principal(
        principal_id="scout", tenant_id="tenant", mission_id="mission",
        capabilities=frozenset({Capability.OBSERVE}), expires_at=now + timedelta(minutes=30),
    )
    observations = tuple(
        Observation(
            observation_id=f"o{i}", source_sha256=str(i + 1) * 64,
            observed_at=now, statement=f"public synthetic {i}",
            value=0.2 + i * 0.1, baseline_probability=0.5,
        )
        for i in range(2)
    )
    return mission, principal, observations, now


class _Sandbox:
    def __init__(self):
        self.launched = False
        self.response = None
        self.invocation = None

    def self_test(self, protected):
        return IsolationReport("test", (IsolationCheck("scope", True, "test"),))

    def run(self, argv, **kwargs):
        self.launched = True
        self.invocation = (argv, kwargs)
        request = json.loads(Path(argv[-1]).read_text())
        return SandboxResult(
            0,
            self.response if self.response is not None else json.dumps(
                wire.process_request(request)
            ),
            "",
        )


def test_real_worker_receives_only_reduced_metadata_under_native_sandbox():
    mission, principal, observations, now = _scope()
    service = IsolatedScout(SandboxRunner())
    assert service.select(
        mission, observations, dispatch=(principal, lambda: now),
        expected_worker_sha256=scout_worker_sha256(),
    ) == scout(observations, mission)
    assert set(json.loads(service.last_input)) == {"action", "cutoff", "observations"}
    assert all(
        set(item) == wire.OBSERVATION_FIELDS
        for item in json.loads(service.last_input)["observations"]
    )
    assert "statement" not in service.last_input and "value" not in service.last_input


def test_worker_checks_closed_metadata_without_authority():
    mission, _, observations, _ = _scope()
    request = {
        "action": "scout", "cutoff": mission.cutoff.isoformat(),
        "observations": [
            {"observation_id": item.observation_id, "source_sha256": item.source_sha256,
             "observed_at": item.observed_at.isoformat()}
            for item in observations
        ],
    }
    assert wire.process_request(request)["selected"] == request["observations"]
    with pytest.raises(ValueError):
        wire.process_request({**request, "observations": request["observations"] * 2})
    with pytest.raises(ValueError):
        wire.process_request({**request, "observations": [
            {**request["observations"][0], "outcome": 1},
        ]})


def test_scout_dispatch_is_bounded_and_uses_exact_copied_worker():
    mission, principal, observations, now = _scope()
    sandbox = _Sandbox()
    assert IsolatedScout(sandbox).select(
        mission, observations, dispatch=(principal, lambda: now),
        expected_worker_sha256=scout_worker_sha256(),
    ) == observations
    assert sandbox.invocation is not None
    argv, options = sandbox.invocation
    assert argv[1] == "-I" and Path(argv[2]).name == "worker.py"
    assert options["read_roots"] == [] and options["timeout_seconds"] == 5
    assert options["max_output_bytes"] == 16384


@pytest.mark.parametrize("fault", ["reordered", "omitted", "duplicate", "foreign", "hash",
                                    "time", "extra", "malformed"])
def test_untrusted_scout_output_cannot_change_ordered_sample(fault):
    mission, principal, observations, now = _scope()
    sandbox = _Sandbox()
    items = [
        {"observation_id": item.observation_id, "source_sha256": item.source_sha256,
         "observed_at": item.observed_at.isoformat()}
        for item in observations
    ]
    if fault == "reordered":
        items.reverse()
    elif fault == "omitted":
        items.pop()
    elif fault == "duplicate":
        items[1] = items[0]
    elif fault == "foreign":
        items[1]["observation_id"] = "foreign"
    elif fault == "hash":
        items[0]["source_sha256"] = "f" * 64
    elif fault == "time":
        items[0]["observed_at"] = (now + timedelta(seconds=1)).isoformat()
    elif fault == "extra":
        items[0]["outcome"] = 1
    sandbox.response = "{" if fault == "malformed" else json.dumps({"selected": items})
    with pytest.raises((ValueError, json.JSONDecodeError)):
        IsolatedScout(sandbox).select(
            mission, observations, dispatch=(principal, lambda: now),
            expected_worker_sha256=scout_worker_sha256(),
        )


def test_failed_startup_and_changed_copy_never_launch(monkeypatch):
    mission, principal, observations, now = _scope()
    sandbox = _Sandbox()
    monkeypatch.setattr(sandbox, "self_test", lambda *_: IsolationReport(
        "test", (IsolationCheck("scope", False, "denied"),)
    ))
    with pytest.raises(ScoutStartupProofFailed):
        IsolatedScout(sandbox).select(
            mission, observations, dispatch=(principal, lambda: now),
            expected_worker_sha256=scout_worker_sha256(),
        )
    assert not sandbox.launched
    monkeypatch.undo()
    original = Path.write_bytes

    def changed(path, data):
        if path.name == "worker.py":
            data += b"\n# changed\n"
        return original(path, data)

    monkeypatch.setattr(Path, "write_bytes", changed)
    with pytest.raises(SpecialistPreflightDenied):
        IsolatedScout(sandbox).select(
            mission, observations, dispatch=(principal, lambda: now),
            expected_worker_sha256=scout_worker_sha256(),
        )
    assert not sandbox.launched


def test_worker_changed_during_dispatch_denies_result(monkeypatch):
    mission, principal, observations, now = _scope()
    sandbox = _Sandbox()
    original_run = sandbox.run

    def changed_after_launch(argv, **kwargs):
        result = original_run(argv, **kwargs)
        copied = Path(argv[2])
        copied.write_bytes(copied.read_bytes() + b"\n# changed during run\n")
        return result

    monkeypatch.setattr(sandbox, "run", changed_after_launch)
    with pytest.raises(SandboxViolation, match="worker changed during execution"):
        IsolatedScout(sandbox).select(
            mission, observations, dispatch=(principal, lambda: now),
            expected_worker_sha256=scout_worker_sha256(),
        )
    assert sandbox.launched


def test_sandbox_failure_and_oversized_output_have_no_fallback(monkeypatch):
    mission, principal, observations, now = _scope()
    sandbox = _Sandbox()

    def unavailable(*args, **kwargs):
        raise SandboxUnavailable("injected native denial")

    monkeypatch.setattr(sandbox, "run", unavailable)
    with pytest.raises(SandboxUnavailable):
        IsolatedScout(sandbox).select(
            mission, observations, dispatch=(principal, lambda: now),
            expected_worker_sha256=scout_worker_sha256(),
        )
    monkeypatch.undo()
    sandbox.response = "x" * 16385
    with pytest.raises(SandboxViolation, match="response capacity"):
        IsolatedScout(sandbox).select(
            mission, observations, dispatch=(principal, lambda: now),
            expected_worker_sha256=scout_worker_sha256(),
        )


def test_clock_expiry_after_preflight_denies_worker_launch():
    mission, principal, observations, now = _scope()
    readings = [now, mission.cutoff]
    sandbox = _Sandbox()
    with pytest.raises(PolicyDenied):
        IsolatedScout(sandbox).select(
            mission, observations, dispatch=(principal, lambda: readings.pop(0)),
            expected_worker_sha256=scout_worker_sha256(),
        )
    assert not readings and not sandbox.launched


def test_source_mission_definition_binds_worker_bytes(monkeypatch):
    # Use the existing public source request fixture so only worker bytes vary.
    from tests.test_source_controller import request
    from zero_day.source_controller import source_preparation_digest

    original = Path.read_bytes
    normal = source_preparation_digest(request())

    def changed(path):
        body = original(path)
        if path.name == "cognitive_scout_worker.py":
            return body + b"\n# changed\n"
        return body

    monkeypatch.setattr(Path, "read_bytes", changed)
    assert source_preparation_digest(request()) != normal
