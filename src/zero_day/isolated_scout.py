"""Bounded data-only Scout execution; the controller retains all authority."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from zero_day import cognitive_scout_worker as wire
from zero_day.contracts import Mission, Observation
from zero_day.isolation import SandboxRunner, SandboxViolation
from zero_day.ledger import canonical
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.primitives import scout
from zero_day.registry import primitive_registry
from zero_day.specialist_qualification import (
    SpecialistPreflightDenied,
    preflight_primitive_dispatch,
)
from zero_day.temporal import instant_microseconds


class ScoutStartupProofFailed(RuntimeError):
    """The required native sandbox startup checks failed before dispatch."""


@dataclass(frozen=True)
class ScoutSandboxPolicy:
    isolated_flag: str = "-I"
    read_roots: tuple[Path, ...] = ()
    timeout_seconds: int = 5
    max_output_bytes: int = 16384


SCOUT_SANDBOX_POLICY = ScoutSandboxPolicy()


def scout_worker_sha256() -> str:
    """Hash the current source-specific worker; this is no code signature."""
    worker = Path(__file__).with_name("cognitive_scout_worker.py")
    return hashlib.sha256(worker.read_bytes()).hexdigest()


def _metadata(observations: Sequence[Observation]) -> list[dict[str, str]]:
    return [
        {
            "observation_id": item.observation_id,
            "source_sha256": item.source_sha256,
            "observed_at": item.observed_at.isoformat(),
        }
        for item in observations
    ]


class IsolatedScout:
    """Run a fixed metadata worker with no source or database capability."""

    def __init__(self, sandbox: SandboxRunner):
        self.sandbox = sandbox
        self.last_input = ""

    def select(
        self,
        mission: Mission,
        observations: Sequence[Observation],
        *,
        dispatch: tuple[Principal, Callable[[], datetime]],
        expected_worker_sha256: str,
    ) -> tuple[Observation, ...]:
        if type(mission) is not Mission or type(dispatch) is not tuple or len(dispatch) != 2:
            raise ValueError("exact Scout controller contracts required")
        checked_mission = Mission.model_validate(mission.model_dump(warnings="error"))
        selected = scout(observations, checked_mission)
        if type(expected_worker_sha256) is not str or len(expected_worker_sha256) != 64:
            raise ValueError("bound Scout worker SHA-256 required")
        principal, clock = dispatch
        if type(principal) is not Principal or not callable(clock):
            raise ValueError("retained Scout dispatch authority required")
        report = self.sandbox.self_test([Path(__file__).with_name("fixtures.py")])
        if not report.passed:
            raise ScoutStartupProofFailed("Scout sandbox startup proof did not hold")
        request = {
            "action": wire.ACTION,
            "cutoff": checked_mission.cutoff.isoformat(),
            "observations": _metadata(selected),
        }
        if set(request) != wire.REQUEST_FIELDS:
            raise ValueError("Scout request fields differ")
        self.last_input = canonical(request)
        if len(self.last_input.encode()) > wire.MAX_INPUT_BYTES:
            raise ValueError("Scout request exceeds input capacity")
        source = Path(__file__).with_name("cognitive_scout_worker.py")
        with tempfile.TemporaryDirectory(prefix="genesis-scout-") as directory:
            work = Path(directory).resolve()
            input_path = work / "input.json"
            input_path.write_text(self.last_input)
            copied_worker = work / "worker.py"
            copied_worker.write_bytes(source.read_bytes())
            definitions = [item for item in primitive_registry() if item.name == "Scout"]
            if len(definitions) != 1:
                raise SpecialistPreflightDenied("exact Scout definition required")
            now = clock()
            preflight_primitive_dispatch(
                "Scout", definitions[0], checked_mission, principal, now=now
            )
            if hashlib.sha256(copied_worker.read_bytes()).hexdigest() != expected_worker_sha256:
                raise SpecialistPreflightDenied("copied Scout worker differs from source mission")
            now = clock()
            authorize(principal, checked_mission, Capability.OBSERVE, now)
            if instant_microseconds(now) >= instant_microseconds(checked_mission.cutoff):
                raise PolicyDenied("Scout cutoff expired before dispatch")
            policy = SCOUT_SANDBOX_POLICY
            if type(policy) is not ScoutSandboxPolicy or policy != ScoutSandboxPolicy():
                raise SandboxViolation("Scout sandbox invocation differs from fixed policy")
            response = self.sandbox.run(
                [str(Path(sys.executable).absolute()), policy.isolated_flag,
                 str(copied_worker), str(input_path)],
                read_roots=list(policy.read_roots), write_root=work,
                timeout_seconds=policy.timeout_seconds,
                max_output_bytes=policy.max_output_bytes,
            )
            if hashlib.sha256(copied_worker.read_bytes()).hexdigest() != expected_worker_sha256:
                raise SandboxViolation("Scout worker changed during execution")
        if response.returncode != 0:
            raise SandboxViolation("Scout execution did not complete")
        if len(response.stdout.encode("utf-8")) > policy.max_output_bytes:
            raise SandboxViolation("Scout output exceeds response capacity")
        raw = json.loads(response.stdout, object_pairs_hook=wire._pairs)
        if not isinstance(raw, dict) or set(raw) != wire.RESPONSE_FIELDS:
            raise ValueError("Scout response envelope differs")
        items = raw["selected"]
        if not isinstance(items, list) or items != request["observations"]:
            raise ValueError("Scout changed the declared ordered source sample")
        # The metadata echo has no authority: revalidate the complete typed
        # observations in the trusted caller after the untrusted process exits.
        return scout(selected, checked_mission)
