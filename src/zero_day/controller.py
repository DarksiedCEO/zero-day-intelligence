"""One-shot offline discovery orchestration with explicit held certification."""

from __future__ import annotations

import hashlib
import json
import logging
import sys
import tempfile
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from zero_day.contracts import Hypothesis, Mission, Observation, Outcome, StrictModel
from zero_day.evaluation import EvaluationCase
from zero_day.isolation import SandboxRunner, SandboxUnavailable, SandboxViolation
from zero_day.ledger import (
    BudgetExhausted,
    Ledger,
    LedgerConflict,
    LedgerCorruption,
    Stage,
    canonical,
)
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.primitives import CandidateResult, adversary, arbitrate, experiment, scout
from zero_day.registry import registry_digest

LOGGER = logging.getLogger(__name__)


class StartupProofFailed(RuntimeError):
    """A required sandbox control failed before cognitive dispatch."""


class IntelligencePacket(StrictModel):
    schema_version: Literal[1] = 1
    mission_id: str
    tenant_id: str
    outcome: Outcome
    reason: str
    certification: Literal["HELD"] = "HELD"
    synthetic: Literal[True] = True
    adapter_id: Literal["deterministic-local-v1"] = "deterministic-local-v1"
    baseline_id: Literal["provided-cutoff-probabilities"] = "provided-cutoff-probabilities"
    runtime_id: str
    code_sha256: str
    definition_sha256: str
    primitive_registry_sha256: str
    source_sha256: tuple[str, ...]
    observations_count: int = 0
    hypotheses_count: int = 0
    evaluations: tuple[CandidateResult, ...] = ()
    concerns: tuple[str, ...] = ()
    stage_history: tuple[str, ...] = ()
    ledger_head_sha256: str | None = None
    persistence_backend: Literal["sqlite-laboratory", "postgresql-laboratory"] = "sqlite-laboratory"
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"


def code_digest() -> str:
    files = sorted(Path(__file__).parent.glob("*.py"))
    digests = {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in files}
    return hashlib.sha256(canonical(digests).encode()).hexdigest()


def laboratory_principals(mission: Mission, *, now: datetime) -> dict[Capability, Principal]:
    """Create explicit local operator grants; never call this on model instruction."""
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("aware laboratory clock required")
    try:
        expires_at = now.astimezone(UTC) + timedelta(minutes=5)
    except OverflowError as exc:
        raise ValueError("laboratory session exceeds representable UTC range") from exc
    return {
        capability: Principal(
            principal_id=f"lab-{capability.value.lower()}",
            tenant_id=mission.tenant_id,
            mission_id=mission.mission_id,
            capabilities=frozenset({capability}),
            expires_at=expires_at,
        )
        for capability in Capability
    }


class Controller:
    def __init__(self, ledger: Ledger, sandbox: SandboxRunner):
        self.ledger = ledger
        self.sandbox = sandbox
        self.last_cognitive_input = ""
        self.backend: Literal["sqlite-laboratory", "postgresql-laboratory"]
        if ledger.backend == "sqlite-laboratory":
            self.backend = "sqlite-laboratory"
        elif ledger.backend == "postgresql-laboratory":
            self.backend = "postgresql-laboratory"
        else:
            raise ValueError("unrecognized explicit persistence backend")

    def _synthesize(
        self, mission: Mission, selected: Sequence[Observation]
    ) -> tuple[Hypothesis, ...]:
        report = self.sandbox.self_test([Path(__file__).with_name("fixtures.py")])
        if not report.passed:
            raise StartupProofFailed("sandbox startup proof did not hold")
        worker_input = {
            "action": "synthesize",
            "mission": {
                "max_candidates": mission.max_candidates,
                "max_generations": mission.max_generations,
            },
            "observations": [item.model_dump(mode="json") for item in selected],
        }
        self.last_cognitive_input = canonical(worker_input)
        worker = Path(__file__).with_name("cognitive_worker.py").resolve()
        with tempfile.TemporaryDirectory(prefix="genesis-cognitive-") as directory:
            work = Path(directory).resolve()
            input_path = work / "input.json"
            input_path.write_text(self.last_cognitive_input)
            isolated_worker = work / "worker.py"
            isolated_worker.write_bytes(worker.read_bytes())
            response = self.sandbox.run(
                [str(Path(sys.executable).absolute()), "-I", str(isolated_worker), str(input_path)],
                read_roots=[],
                write_root=work,
                timeout_seconds=5,
                max_output_bytes=65536,
            )
        if response.returncode != 0:
            raise SandboxViolation("cognitive execution did not complete")
        raw = json.loads(response.stdout)
        if not isinstance(raw, dict) or set(raw) != {"hypotheses"}:
            raise ValueError("invalid cognitive envelope")
        if (
            not isinstance(raw["hypotheses"], list)
            or not 1 <= len(raw["hypotheses"]) <= mission.max_candidates
        ):
            raise ValueError("candidate budget violated")
        hypotheses = tuple(
            Hypothesis.model_validate_json(json.dumps(item)) for item in raw["hypotheses"]
        )
        if len({item.hypothesis_id for item in hypotheses}) != len(hypotheses):
            raise ValueError("duplicate hypothesis identity")
        allowed_ids = {item.observation_id for item in selected}
        if any(not set(item.observation_ids) <= allowed_ids for item in hypotheses):
            raise ValueError("unknown provenance reference")
        return hypotheses

    def run(
        self,
        mission: Mission,
        observations: Sequence[Observation],
        cases: Sequence[EvaluationCase],
        *,
        principals: Mapping[Capability, Principal],
        now: datetime,
    ) -> IntelligencePacket:
        with self.ledger.exclusive(mission.tenant_id, mission.mission_id):
            return self._run(mission, observations, cases, principals=principals, now=now)

    def _run(
        self,
        mission: Mission,
        observations: Sequence[Observation],
        cases: Sequence[EvaluationCase],
        *,
        principals: Mapping[Capability, Principal],
        now: datetime,
    ) -> IntelligencePacket:
        # Revalidate at the boundary: frozen models still expose unsafe construct/copy APIs.
        mission = Mission.model_validate(mission.model_dump())
        if (
            not isinstance(observations, Sequence)
            or isinstance(observations, (str, bytes))
            or not 1 <= len(observations) <= 64
        ):
            raise ValueError("observations must be a bounded nonempty sequence (max 64)")
        if not isinstance(cases, Sequence) or isinstance(cases, (str, bytes)) or len(cases) > 10000:
            raise ValueError("evaluation cases must be a bounded sequence (max 10000)")
        observations = tuple(Observation.model_validate(item.model_dump()) for item in observations)
        cases = tuple(EvaluationCase.model_validate(item.model_dump()) for item in cases)
        source_hashes = tuple(sorted({item.source_sha256 for item in observations}))
        code_sha = code_digest()
        registry_sha = registry_digest()
        runtime_id = (
            f"CPython-{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        )
        definition = {
            "runtime_id": runtime_id,
            "persistence_backend": self.backend,
            "mission": mission.model_dump(mode="json"),
            "code_sha256": code_sha,
            "primitive_registry_sha256": registry_sha,
            "observations": [item.model_dump(mode="json") for item in observations],
            "evaluation": [item.model_dump(mode="json") for item in cases],
        }
        definition_sha = hashlib.sha256(canonical(definition).encode()).hexdigest()
        observed = 0
        hypotheses: tuple[Hypothesis, ...] = ()
        results: tuple[CandidateResult, ...] = ()
        concerns: tuple[str, ...] = ()
        registered = False

        def packet(outcome: Outcome, reason: str) -> IntelligencePacket:
            history = (
                self.ledger.history(mission.tenant_id, mission.mission_id) if registered else []
            )
            return IntelligencePacket(
                mission_id=mission.mission_id,
                tenant_id=mission.tenant_id,
                outcome=outcome,
                reason=reason,
                runtime_id=runtime_id,
                code_sha256=code_sha,
                definition_sha256=definition_sha,
                primitive_registry_sha256=registry_sha,
                persistence_backend=self.backend,
                source_sha256=source_hashes,
                observations_count=observed,
                hypotheses_count=len(hypotheses),
                evaluations=results,
                concerns=concerns,
                stage_history=tuple(event.stage.value for event in history),
                ledger_head_sha256=history[-1].sha256 if history else None,
            )

        def record(stage: Stage, payload: dict[str, object]) -> None:
            self.ledger.append(
                mission.tenant_id, mission.mission_id, stage.value.lower(), stage, payload
            )

        def failure(outcome: Outcome, reason: str) -> IntelligencePacket:
            if registered:
                finalized = self.ledger.finalize_pending_failure(
                    mission.tenant_id, mission.mission_id, reason
                )
                if finalized is None:
                    history = self.ledger.history(mission.tenant_id, mission.mission_id)
                    if history and history[-1].stage not in {
                        Stage.FAILED,
                        Stage.UNKNOWN,
                        Stage.HELD,
                        Stage.NO_DISCOVERY,
                    }:
                        try:
                            record(Stage.FAILED, {"reason": reason})
                        except BudgetExhausted:
                            # Preserve the exhausted tail; no more untrusted work may execute.
                            LOGGER.warning("failure_tail_budget_exhausted")
            return packet(outcome, reason)

        try:
            for capability in Capability:
                if capability not in principals:
                    raise PolicyDenied("missing scoped principal")
                principal = Principal.model_validate(principals[capability].model_dump())
                authorize(principal, mission, capability, now)
            self.ledger.register(
                mission.tenant_id, mission.mission_id, definition_sha, max_steps=mission.max_steps
            )
            registered = True
            existing = self.ledger.history(mission.tenant_id, mission.mission_id)
            saved = {event.stage: json.loads(event.payload_json) for event in existing}
            if Stage.SCOUTED in saved:
                observed = saved[Stage.SCOUTED]["count"]
            if Stage.SYNTHESIZED in saved:
                hypotheses = tuple(
                    Hypothesis.model_validate_json(json.dumps(item))
                    for item in saved[Stage.SYNTHESIZED]["hypotheses"]
                )
            if Stage.EXPERIMENTED in saved:
                results = tuple(
                    CandidateResult.model_validate_json(json.dumps(item))
                    for item in saved[Stage.EXPERIMENTED]["results"]
                )
            if Stage.CHALLENGED in saved:
                concerns = tuple(saved[Stage.CHALLENGED]["concerns"])
            if self.ledger.has_pending(mission.tenant_id, mission.mission_id):
                return failure(Outcome.FAILED, "abandoned_execution")
            if existing and existing[-1].stage in {Stage.FAILED, Stage.UNKNOWN}:
                reason = saved[existing[-1].stage].get("reason", "recorded_failure")
                outcome = (
                    Outcome.HELD
                    if reason in {"sandbox_unavailable", "startup_proof_failed"}
                    else Outcome(existing[-1].stage.value)
                )
                return packet(outcome, reason)
            if existing and existing[-1].stage in {Stage.HELD, Stage.NO_DISCOVERY}:
                return packet(Outcome(existing[-1].stage.value), saved[Stage.ARBITRATED]["reason"])
            record(Stage.STARTED, {"adapter": "deterministic-local-v1", "synthetic": True})
            self.ledger.ensure_capacity(mission.tenant_id, mission.mission_id, "scouted")
            selected = scout(observations, mission)
            observed = len(selected)
            record(Stage.SCOUTED, {"count": observed, "sources": list(source_hashes)})
            if Stage.SYNTHESIZED in saved:
                hypotheses = tuple(
                    Hypothesis.model_validate_json(json.dumps(item))
                    for item in saved[Stage.SYNTHESIZED]["hypotheses"]
                )
            else:
                self.ledger.reserve_execution(
                    mission.tenant_id, mission.mission_id, "synthesized", Stage.SYNTHESIZED
                )
                hypotheses = self._synthesize(mission, selected)
            record(
                Stage.SYNTHESIZED,
                {"hypotheses": [item.model_dump(mode="json") for item in hypotheses]},
            )
            self.ledger.ensure_capacity(mission.tenant_id, mission.mission_id, "experimented")
            results = experiment(hypotheses, cases, mission.cutoff)
            record(
                Stage.EXPERIMENTED, {"results": [item.model_dump(mode="json") for item in results]}
            )
            self.ledger.ensure_capacity(mission.tenant_id, mission.mission_id, "challenged")
            challenges = adversary(results, synthetic=True)
            concerns = challenges.concerns
            record(Stage.CHALLENGED, {"concerns": list(concerns)})
            self.ledger.ensure_capacity(mission.tenant_id, mission.mission_id, "arbitrated")
            disposition = arbitrate(results, challenges)
            record(
                Stage.ARBITRATED,
                {
                    "outcome": disposition.outcome.value,
                    "selected": disposition.selected_hypothesis_id,
                    "reason": disposition.reason,
                },
            )
            record(Stage(disposition.outcome.value), {"certification": "HELD"})
            return packet(disposition.outcome, disposition.reason)
        except PolicyDenied:
            return packet(Outcome.FAILED, "policy_denied")
        except SandboxUnavailable:
            return failure(Outcome.HELD, "sandbox_unavailable")
        except StartupProofFailed:
            return failure(Outcome.HELD, "startup_proof_failed")
        except BudgetExhausted:
            return packet(Outcome.FAILED, "budget_exhausted")
        except LedgerCorruption:
            # Never replay past corrupt history or claim an authenticated tail.
            registered = False
            return packet(Outcome.FAILED, "ledger_corrupt")
        except LedgerConflict:
            registered = False
            return packet(Outcome.FAILED, "ledger_conflict")
        except (ValueError, ValidationError, SandboxViolation) as exc:
            LOGGER.warning("mission_rejected", extra={"failure_type": type(exc).__name__})
            return failure(Outcome.FAILED, "execution_rejected")
