"""One bounded OS-isolated synthesis boundary; caller owns authority and reservations."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from zero_day import cognitive_worker as wire
from zero_day.contracts import Hypothesis, Mission, Observation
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


class StartupProofFailed(RuntimeError):
    """A required sandbox control failed before cognitive dispatch."""


@dataclass(frozen=True)
class SynthSandboxPolicy:
    """Versioned local invocation values, without a grant or sandbox proof."""

    version: int = 1
    isolated_flag: str = "-I"
    read_roots: tuple[Path, ...] = ()
    timeout_seconds: int = 5
    max_output_bytes: int = 65536
    copied_worker: bool = True
    write_root_kind: str = "ephemeral_worker_directory"


SYNTH_SANDBOX_POLICY = SynthSandboxPolicy()


def sandbox_policy_contract() -> dict[str, object]:
    """Return the values used at the local sandbox call boundary."""
    policy = SYNTH_SANDBOX_POLICY
    return {
        "version": policy.version,
        "isolated_flag": policy.isolated_flag,
        "read_roots": [str(path) for path in policy.read_roots],
        "timeout_seconds": policy.timeout_seconds,
        "max_output_bytes": policy.max_output_bytes,
        "copied_worker": policy.copied_worker,
        "write_root_kind": policy.write_root_kind,
    }


class IsolatedSynthesizer:
    """No database or grant authority; never retries outside the mandatory sandbox.

    Input diagnostics contain observations only. The caller must authorize and
    durably reserve execution before invoking this service. Startup controls and
    byte/provenance validation remain enforced independently of that caller.
    """

    def __init__(
        self,
        sandbox: SandboxRunner,
        *,
        dispatch: tuple[Principal, Callable[[], datetime]] | None = None,
    ):
        self.sandbox = sandbox
        self._dispatch = dispatch
        self.last_input = ""

    def synthesize(
        self, mission: Mission, selected: Sequence[Observation]
    ) -> tuple[Hypothesis, ...]:
        return self._synthesize(mission, selected, dispatch=self._dispatch)

    def _synthesize(
        self,
        mission: Mission,
        selected: Sequence[Observation],
        *,
        dispatch: tuple[Principal, Callable[[], datetime]] | None,
    ) -> tuple[Hypothesis, ...]:
        if not isinstance(mission, Mission):
            raise ValueError("validated Mission required")
        mission = Mission.model_validate(mission.model_dump())
        selected = scout(selected, mission)
        if wire.RESPONSE_FIELDS != frozenset({wire.RESPONSE_KEY}):
            raise ValueError("response fields differ from worker contract")
        report = self.sandbox.self_test([Path(__file__).with_name("fixtures.py")])
        if not report.passed:
            raise StartupProofFailed("sandbox startup proof did not hold")
        worker_input = {
            "action": wire.WIRE_ACTION,
            "mission": {
                "max_candidates": mission.max_candidates,
                "max_generations": mission.max_generations,
            },
            "observations": [item.model_dump(mode="json") for item in selected],
        }
        if (
            set(worker_input) != wire.REQUEST_FIELDS
            or set(worker_input["mission"]) != wire.MISSION_FIELDS
        ):
            raise ValueError("reduced synthesis wire differs from worker contract")
        self.last_input = canonical(worker_input)
        if len(self.last_input.encode("utf-8")) > wire.MAX_INPUT_BYTES:
            raise ValueError("reduced synthesis wire exceeds worker byte cap")
        worker = Path(__file__).with_name("cognitive_worker.py").resolve()
        with tempfile.TemporaryDirectory(prefix="genesis-cognitive-") as directory:
            work = Path(directory).resolve()
            input_path = work / "input.json"
            input_path.write_text(self.last_input)
            isolated_worker = work / "worker.py"
            isolated_worker.write_bytes(worker.read_bytes())
            if dispatch is not None:
                principal, clock = dispatch
                now = clock()
                authorize(principal, mission, Capability.SYNTHESIZE, now)
                if instant_microseconds(now) > instant_microseconds(mission.cutoff):
                    raise PolicyDenied("source synthesis cutoff expired before dispatch")
                definitions = [item for item in primitive_registry() if item.name == "Synthesizer"]
                if len(definitions) != 1:
                    raise SpecialistPreflightDenied("exact Synthesizer definition required")
                checked = preflight_primitive_dispatch(
                    "Synthesizer", definitions[0], mission, principal, now=now
                )
                if (
                    hashlib.sha256(isolated_worker.read_bytes()).hexdigest()
                    != checked.definition.artifact_sha256
                ):
                    raise SpecialistPreflightDenied(
                        "copied cognitive worker differs from definition"
                    )
                # Registry reads and hashing may stall past either session expiry
                # or mission cutoff. Recheck at the last controller boundary.
                now = clock()
                authorize(principal, mission, Capability.SYNTHESIZE, now)
                if instant_microseconds(now) >= instant_microseconds(mission.cutoff):
                    raise PolicyDenied("source synthesis cutoff expired before dispatch")
            policy = SYNTH_SANDBOX_POLICY
            if type(policy) is not SynthSandboxPolicy or policy != SynthSandboxPolicy():
                raise SandboxViolation("synthesis sandbox invocation differs from fixed policy")
            response = self.sandbox.run(
                [str(Path(sys.executable).absolute()), policy.isolated_flag,
                 str(isolated_worker), str(input_path)],
                read_roots=list(policy.read_roots),
                write_root=work,
                timeout_seconds=policy.timeout_seconds,
                max_output_bytes=policy.max_output_bytes,
            )
        if response.returncode != 0:
            raise SandboxViolation("cognitive execution did not complete")
        raw = json.loads(response.stdout)
        if not isinstance(raw, dict) or set(raw) != wire.RESPONSE_FIELDS:
            raise ValueError("invalid cognitive envelope")
        if (
            not isinstance(raw[wire.RESPONSE_KEY], list)
            or not 1 <= len(raw[wire.RESPONSE_KEY]) <= mission.max_candidates
        ):
            raise ValueError("candidate budget violated")
        hypotheses = tuple(
            Hypothesis.model_validate_json(json.dumps(item)) for item in raw[wire.RESPONSE_KEY]
        )
        if len({item.hypothesis_id for item in hypotheses}) != len(hypotheses):
            raise ValueError("duplicate hypothesis identity")
        allowed_ids = {item.observation_id for item in selected}
        if any(not set(item.observation_ids) <= allowed_ids for item in hypotheses):
            raise ValueError("unknown provenance reference")
        return hypotheses
