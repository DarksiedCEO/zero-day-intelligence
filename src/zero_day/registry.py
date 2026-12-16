"""Versioned inventories of actual laboratory primitives, never qualifications."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from zero_day.policy import Capability

PrimitiveName = Literal["Scout", "Synthesizer", "Experimenter", "Adversary", "Arbiter"]
_SOURCE_ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class _Spec:
    name: PrimitiveName
    role: str
    task: str
    input_contract: str
    output_contract: str
    capability: Capability
    artifact: str


_SPECS = (
    _Spec(
        "Scout",
        "observation-scout",
        "Select bounded provenance-tagged observations.",
        "Sequence[Observation] + Mission",
        "tuple[Observation, ...]",
        Capability.OBSERVE,
        "primitives.py",
    ),
    _Spec(
        "Synthesizer",
        "hypothesis-synthesizer",
        "Generate competing falsifiable hypotheses.",
        "Sequence[Observation] + Mission",
        "tuple[Hypothesis, ...]",
        Capability.SYNTHESIZE,
        "cognitive_worker.py",
    ),
    _Spec(
        "Experimenter",
        "experiment-evaluator",
        "Measure candidate losses against a frozen baseline.",
        "Sequence[Hypothesis] + Sequence[EvaluationCase] + datetime",
        "tuple[CandidateResult, ...]",
        Capability.EXPERIMENT,
        "evaluation.py",
    ),
    _Spec(
        "Adversary",
        "counterevidence-adversary",
        "Flag score limitations and absent independent counterevidence.",
        "Sequence[CandidateResult] + synthetic: bool",
        "ChallengeResult",
        Capability.CHALLENGE,
        "challenge_worker.py",
    ),
    _Spec(
        "Arbiter",
        "disposition-arbiter",
        "Assign a policy-controlled laboratory disposition.",
        "Sequence[CandidateResult] + ChallengeResult",
        "Arbitration",
        Capability.ARBITRATE,
        "primitives.py",
    ),
)
_SPEC_BY_NAME = {spec.name: spec for spec in _SPECS}


class AgentDefinition(BaseModel):
    """One declared task and capability, with qualification permanently withheld.

    The capability documents a required permission. It does not grant that
    permission, create a Principal, or serve as authentication evidence.
    """

    model_config = ConfigDict(
        strict=True, frozen=True, extra="forbid", revalidate_instances="always"
    )

    name: PrimitiveName
    role: str = Field(min_length=1, max_length=64)
    task: str = Field(min_length=1, max_length=512)
    version: Literal["0.1.0"] = "0.1.0"
    adapter_id: Literal["deterministic-local-v1"] = "deterministic-local-v1"
    input_contract: str = Field(min_length=1, max_length=512)
    output_contract: str = Field(min_length=1, max_length=512)
    capability: Capability
    artifact_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"

    @model_validator(mode="after")
    def exact_primitive_contract(self) -> Self:
        specification = _SPEC_BY_NAME[self.name]
        for attribute in ("role", "task", "input_contract", "output_contract", "capability"):
            if getattr(self, attribute) != getattr(specification, attribute):
                raise ValueError(f"{attribute} does not match the versioned primitive definition")
        return self


def primitive_registry() -> tuple[AgentDefinition, ...]:
    """Inventory exactly five implemented primitives and hash primary source files.

    Missing or unreadable source files raise; there is no placeholder hash or
    fallback definition. These primary-file hashes are not a transitive SBOM,
    signed provenance, runtime identity, or independent qualification record.
    """
    return tuple(
        AgentDefinition(
            name=spec.name,
            role=spec.role,
            task=spec.task,
            input_contract=spec.input_contract,
            output_contract=spec.output_contract,
            capability=spec.capability,
            artifact_sha256=hashlib.sha256((_SOURCE_ROOT / spec.artifact).read_bytes()).hexdigest(),
        )
        for spec in _SPECS
    )


def registry_digest() -> str:
    """SHA-256 of ordered definitions serialized as canonical JSON data."""
    data = [definition.model_dump(mode="json") for definition in primitive_registry()]
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(encoded).hexdigest()
