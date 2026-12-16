"""One-shot offline discovery orchestration with explicit held certification."""

from __future__ import annotations

import hashlib
import json
import logging
import sys
import time
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from zero_day.contracts import Hypothesis, Mission, Observation, Outcome, StrictModel
from zero_day.evaluation import EvaluationCase
from zero_day.isolated_adversary import AdversaryStartupProofFailed, IsolatedAdversary
from zero_day.isolated_synthesis import IsolatedSynthesizer, StartupProofFailed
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
from zero_day.primitives import CandidateResult, ChallengeResult, arbitrate, experiment, scout
from zero_day.registry import registry_digest

LOGGER = logging.getLogger(__name__)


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

    @staticmethod
    def _clock_ns() -> int:
        return time.monotonic_ns()

    def _synthesize(
        self, mission: Mission, selected: Sequence[Observation]
    ) -> tuple[Hypothesis, ...]:
        service = IsolatedSynthesizer(self.sandbox)
        try:
            return service.synthesize(mission, selected)
        finally:
            if service.last_input:
                self.last_cognitive_input = service.last_input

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
        started_ns = self._clock_ns()

        def current_time() -> datetime:
            # Advance the trusted entry instant so slow workers cannot reuse
            # a grant after it expires during this run.
            elapsed_us = max(0, self._clock_ns() - started_ns) // 1000
            try:
                return now + timedelta(microseconds=elapsed_us)
            except (OverflowError, TypeError) as exc:
                raise PolicyDenied("authorization clock exceeds supported range") from exc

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
        validated_principals: dict[Capability, Principal] = {}

        def current_principal(capability: Capability) -> Principal:
            try:
                candidate = principals[capability]
                checked = Principal.model_validate(candidate.model_dump())
            except (KeyError, AttributeError, ValueError, TypeError) as exc:
                raise PolicyDenied("missing or invalid scoped principal") from exc
            previous = validated_principals.get(capability)
            if previous is not None and checked != previous:
                raise PolicyDenied("scoped principal changed during mission")
            return checked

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
                principal = current_principal(capability)
                authorize(principal, mission, capability, now)
                validated_principals[capability] = principal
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
            if Stage.CHALLENGED in saved:
                # This event already passed the isolated worker boundary.
                # Reconstruct the typed result; arbitrate() rechecks it against
                # the deterministic trusted computation before disposition.
                saved_concerns = saved[Stage.CHALLENGED]["concerns"]
                if type(saved_concerns) is not list or any(
                    type(item) is not str for item in saved_concerns
                ):
                    raise LedgerCorruption("invalid committed challenge")
                challenges = ChallengeResult.model_validate(
                    {"concerns": tuple(saved_concerns), "candidate_count": len(results)}
                )
            else:
                challenge_principal = current_principal(Capability.CHALLENGE)
                authorize(challenge_principal, mission, Capability.CHALLENGE, current_time())
                self.ledger.reserve_execution(
                    mission.tenant_id, mission.mission_id, "challenged", Stage.CHALLENGED
                )
                challenges = IsolatedAdversary(self.sandbox).challenge(
                    mission,
                    results,
                    principal=challenge_principal,
                    clock=current_time,
                )
                authorize(
                    current_principal(Capability.CHALLENGE),
                    mission,
                    Capability.CHALLENGE,
                    current_time(),
                )
            concerns = challenges.concerns
            record(Stage.CHALLENGED, {"concerns": list(concerns)})
            self.ledger.ensure_capacity(mission.tenant_id, mission.mission_id, "arbitrated")
            authorize(
                current_principal(Capability.ARBITRATE),
                mission,
                Capability.ARBITRATE,
                current_time(),
            )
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
            return failure(Outcome.FAILED, "policy_denied")
        except SandboxUnavailable:
            return failure(Outcome.HELD, "sandbox_unavailable")
        except (StartupProofFailed, AdversaryStartupProofFailed):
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
