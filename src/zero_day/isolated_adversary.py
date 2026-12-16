"""Bounded isolated Adversary; the trusted controller owns all scoring and policy."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from zero_day import challenge_worker as wire
from zero_day.contracts import Mission
from zero_day.isolation import SandboxRunner, SandboxViolation
from zero_day.ledger import canonical
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.primitives import CandidateResult, ChallengeResult, PrimitiveError, adversary
from zero_day.registry import primitive_registry


class AdversaryStartupProofFailed(RuntimeError):
    """Mandatory sandbox startup proof was not available."""


@dataclass(frozen=True)
class AdversarySandboxPolicy:
    isolated_flag: str = "-I"
    read_roots: tuple[Path, ...] = ()
    timeout_seconds: int = 5
    max_output_bytes: int = 4096


ADVERSARY_SANDBOX_POLICY = AdversarySandboxPolicy()


class IsolatedAdversary:
    """Dispatch data-only challenge computation after current scoped authority checks."""

    def __init__(self, sandbox: SandboxRunner):
        self.sandbox = sandbox
        self.last_input = ""

    def challenge(
        self,
        mission: Mission,
        results: Sequence[CandidateResult],
        *,
        principal: Principal,
        clock: Callable[[], datetime],
    ) -> ChallengeResult:
        if type(mission) is not Mission or type(principal) is not Principal:
            raise PolicyDenied("exact challenge mission and principal required")
        if principal.capabilities != frozenset({Capability.CHALLENGE}):
            raise PolicyDenied("singular challenge capability required")
        checked_mission = Mission.model_validate(mission.model_dump())
        # The public synthetic profile is fixed. Never send outcome rows, names,
        # provenance, credentials, or the trusted score receipt to the worker.
        expected = adversary(results, synthetic=True)
        selected = tuple(results)
        payload = {
            "action": wire.WIRE_ACTION,
            "synthetic": True,
            "results": [
                {"count": item.summary.count,
                 "brier_improvement": item.summary.brier_improvement}
                for item in selected
            ],
        }
        if set(payload) != wire.REQUEST_FIELDS:
            raise PrimitiveError("challenge wire contract differs")
        self.last_input = canonical(payload)
        if len(self.last_input.encode()) > wire.MAX_INPUT_BYTES:
            raise PrimitiveError("challenge input capacity exceeded")
        report = self.sandbox.self_test([Path(__file__).with_name("fixtures.py")])
        if not report.passed:
            raise AdversaryStartupProofFailed("sandbox startup proof did not hold")
        source = Path(__file__).with_name("challenge_worker.py").resolve()
        definitions = [item for item in primitive_registry() if item.name == "Adversary"]
        if (
            len(definitions) != 1
            or hashlib.sha256(source.read_bytes()).hexdigest()
            != definitions[0].artifact_sha256
        ):
            raise PrimitiveError("challenge worker differs from current definition")
        policy = ADVERSARY_SANDBOX_POLICY
        if type(policy) is not AdversarySandboxPolicy or policy != AdversarySandboxPolicy():
            raise SandboxViolation("challenge sandbox invocation differs from fixed policy")
        with tempfile.TemporaryDirectory(prefix="genesis-challenge-") as directory:
            work = Path(directory).resolve()
            worker = work / "worker.py"
            worker.write_bytes(source.read_bytes())
            input_path = work / "input.json"
            input_path.write_text(self.last_input)
            if hashlib.sha256(worker.read_bytes()).hexdigest() != definitions[0].artifact_sha256:
                raise PrimitiveError("copied challenge worker differs from definition")
            # Challenge follows outcome resolution and thus follows mission cutoff.
            # Recheck session scope immediately before dispatch, never reuse a
            # preparation-time preflight that requires pre-cutoff execution.
            authorize(principal, checked_mission, Capability.CHALLENGE, clock())
            response = self.sandbox.run(
                [str(Path(sys.executable).absolute()), policy.isolated_flag,
                 str(worker), str(input_path)],
                read_roots=list(policy.read_roots),
                write_root=work,
                timeout_seconds=policy.timeout_seconds,
                max_output_bytes=policy.max_output_bytes,
            )
        if response.returncode != 0:
            raise SandboxViolation("challenge execution did not complete")
        try:
            raw = json.loads(response.stdout, object_pairs_hook=wire._unique_fields)
            if not isinstance(raw, dict) or set(raw) != wire.RESPONSE_FIELDS:
                raise ValueError("invalid challenge response")
            concerns = raw["concerns"]
            if not isinstance(concerns, list) or any(type(item) is not str for item in concerns):
                raise ValueError("invalid challenge concerns")
            challenge = ChallengeResult.model_validate(
                {"concerns": tuple(concerns), "candidate_count": raw["candidate_count"]}
            )
        except (ValueError, TypeError, RecursionError) as exc:
            raise PrimitiveError("invalid challenge response") from exc
        if challenge != expected:
            raise PrimitiveError("challenge differs from trusted computation")
        return challenge
