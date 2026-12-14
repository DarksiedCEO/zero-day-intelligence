"""Data-only proposals for specialist behavior; no runtime dispatch or authority."""

import hashlib
import json
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import Field, TypeAdapter, field_validator, model_validator

from zero_day import cognitive_scout_worker, cognitive_worker, isolated_scout
from zero_day.contracts import Hypothesis, Identifier, Mission, Observation, Statement, StrictModel
from zero_day.isolated_synthesis import sandbox_policy_contract
from zero_day.policy import Capability
from zero_day.registry import primitive_registry


class TemplateId(StrEnum):
    RETRIEVAL = "retrieval"
    EVIDENCE_EXAMINATION = "evidence_examination"
    ANOMALY_DETECTION = "anomaly_detection"
    HYPOTHESIS_GENERATION = "hypothesis_generation"
    CONTRADICTION_DETECTION = "contradiction_detection"
    COMPARATIVE_ANALYSIS = "comparative_analysis"
    PREDICTION = "prediction"
    DETERMINISTIC_COMPUTATION = "deterministic_computation"
    CREATIVE_GENERATION = "creative_generation"
    CREATIVE_EVALUATION = "creative_evaluation"
    CROSS_DOMAIN_SYNTHESIS = "cross_domain_synthesis"
    FALSIFICATION = "falsification"
    EXPERIMENT_DESIGN = "experiment_design"
    OUTCOME_EVALUATION = "outcome_evaluation"
    ADVERSARIAL_REVIEW = "adversarial_review"


_RESPONSIBILITIES: dict[TemplateId, str] = {
    TemplateId.RETRIEVAL: "Find bounded candidate sources.",
    TemplateId.EVIDENCE_EXAMINATION: "Examine provenance and support.",
    TemplateId.ANOMALY_DETECTION: "Identify deviations from a named baseline.",
    TemplateId.HYPOTHESIS_GENERATION: "Propose falsifiable explanations.",
    TemplateId.CONTRADICTION_DETECTION: "Identify incompatible claims.",
    TemplateId.COMPARATIVE_ANALYSIS: "Compare alternatives under fixed criteria.",
    TemplateId.PREDICTION: "Produce bounded forecasts.",
    TemplateId.DETERMINISTIC_COMPUTATION: "Compute specified quantities.",
    TemplateId.CREATIVE_GENERATION: "Generate clearly labeled creative candidates.",
    TemplateId.CREATIVE_EVALUATION: "Evaluate creative candidates under a rubric.",
    TemplateId.CROSS_DOMAIN_SYNTHESIS: "Propose cross-domain mechanisms.",
    TemplateId.FALSIFICATION: "Seek decisive counterexamples.",
    TemplateId.EXPERIMENT_DESIGN: "Specify a controlled experiment.",
    TemplateId.OUTCOME_EVALUATION: "Assess resolved outcomes against a baseline.",
    TemplateId.ADVERSARIAL_REVIEW: "Challenge a bounded claim or artifact.",
}


class GenomeTemplate(StrictModel):
    """Fixed vocabulary entry, not an executable agent implementation."""

    version: Literal[1] = 1
    template_id: TemplateId
    responsibility: str = Field(min_length=1, max_length=256)
    status: Literal["PROPOSED_ONLY"] = "PROPOSED_ONLY"

    @field_validator("version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("integer template version required")
        return value

    @model_validator(mode="after")
    def fixed_responsibility(self) -> Self:
        if self.responsibility != _RESPONSIBILITIES[self.template_id]:
            raise ValueError("template responsibility differs from the versioned proposal")
        return self


class SpecialistDraft(StrictModel):
    """One proposed task and declared capability; this grants no permission."""

    version: Literal[1] = 1
    draft_id: Identifier
    template_id: TemplateId
    task: Statement
    input_schema_id: Identifier
    output_schema_id: Identifier
    required_capability: Capability
    status: Literal["DRAFT_UNQUALIFIED"] = "DRAFT_UNQUALIFIED"

    @field_validator("version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("integer draft version required")
        return value


_SYNTHESIZER_INPUT_ID = "SynthesizerInputV1"
_SYNTHESIZER_OUTPUT_ID = "SynthesizerOutputV1"
_SYNTHESIZER_SCHEMAS: tuple[tuple[str, Literal["input", "output"], Any], ...] = (
    (_SYNTHESIZER_INPUT_ID, "input", tuple[Mission, tuple[Observation, ...]]),
    (_SYNTHESIZER_OUTPUT_ID, "output", tuple[Hypothesis, ...]),
)


class _ScoutMetadataObservation(StrictModel):
    observation_id: Identifier
    source_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-fA-F]{64}$")
    observed_at: str


class _ScoutMetadataInput(StrictModel):
    action: Literal["scout"]
    cutoff: str
    observations: list[_ScoutMetadataObservation] = Field(min_length=1, max_length=64)


class _ScoutMetadataOutput(StrictModel):
    selected: list[_ScoutMetadataObservation] = Field(min_length=1, max_length=64)


_SCOUT_SCHEMAS: tuple[tuple[str, Literal["input", "output"], Any], ...] = (
    ("ScoutMetadataInputV1", "input", _ScoutMetadataInput),
    ("ScoutMetadataOutputV1", "output", _ScoutMetadataOutput),
)


class SchemaContract(StrictModel):
    """Hash of an implemented Python service contract, never a skill proof."""

    schema_id: Identifier
    direction: Literal["input", "output"]
    schema_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")


def implemented_schema_contracts() -> tuple[SchemaContract, ...]:
    """Closed inventory of the implemented Synthesizer service envelopes."""
    return tuple(
        SchemaContract(
            schema_id=schema_id,
            direction=direction,
            schema_sha256=hashlib.sha256(
                json.dumps(
                    TypeAdapter(annotation).json_schema(),
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=True,
                ).encode()
            ).hexdigest(),
        )
        for schema_id, direction, annotation in _SYNTHESIZER_SCHEMAS
    )


def scout_metadata_schema_contracts() -> tuple[SchemaContract, ...]:
    """Structural shapes only; worker code enforces time, uniqueness and byte caps."""
    return tuple(
        SchemaContract(
            schema_id=schema_id,
            direction=direction,
            schema_sha256=hashlib.sha256(
                json.dumps(
                    TypeAdapter(annotation).json_schema(),
                    sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                ).encode()
            ).hexdigest(),
        )
        for schema_id, direction, annotation in _SCOUT_SCHEMAS
    )


def _local_contract_digest(domain: str, value: dict[str, object]) -> str:
    encoded = json.dumps(
        {"domain": domain, "contract": value},
        sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def worker_wire_digest() -> str:
    """Hash the current reduced worker envelope, not worker code or behavior."""
    return _local_contract_digest(
        "zero-day.synthesizer-worker-wire.v1", cognitive_worker.wire_contract()
    )


def sandbox_policy_digest() -> str:
    """Hash local invocation values, not an observed sandbox guarantee."""
    return _local_contract_digest(
        "zero-day.synthesizer-sandbox-invocation.v1", sandbox_policy_contract()
    )


def scout_worker_wire_digest() -> str:
    """Bind the closed metadata field sets and input cap used by the worker."""
    return _local_contract_digest(
        "zero-day.scout-worker-wire.v1",
        {
            "action": cognitive_scout_worker.ACTION,
            "request_fields": sorted(cognitive_scout_worker.REQUEST_FIELDS),
            "observation_fields": sorted(cognitive_scout_worker.OBSERVATION_FIELDS),
            "response_fields": sorted(cognitive_scout_worker.RESPONSE_FIELDS),
            "max_input_bytes": cognitive_scout_worker.MAX_INPUT_BYTES,
            "selection_order": "input_observation_order",
        },
    )


def _scout_wire_is_expected() -> bool:
    return (
        cognitive_scout_worker.ACTION == "scout"
        and cognitive_scout_worker.MAX_INPUT_BYTES == 131_072
        and cognitive_scout_worker.REQUEST_FIELDS
        == frozenset({"action", "cutoff", "observations"})
        and cognitive_scout_worker.OBSERVATION_FIELDS
        == frozenset({"observation_id", "source_sha256", "observed_at"})
        and cognitive_scout_worker.RESPONSE_FIELDS == frozenset({"selected"})
    )


def scout_sandbox_policy_digest() -> str:
    """Bind fixed local invocation values, not an observed sandbox guarantee."""
    policy = isolated_scout.SCOUT_SANDBOX_POLICY
    return _local_contract_digest(
        "zero-day.scout-sandbox-invocation.v1",
        {
            "isolated_flag": policy.isolated_flag,
            "read_roots": [str(path) for path in policy.read_roots],
            "timeout_seconds": policy.timeout_seconds,
            "max_output_bytes": policy.max_output_bytes,
            "copied_worker": True,
            "write_root_kind": "fresh_private_scratch",
        },
    )


class BoundSpecialistDraft(SpecialistDraft):
    """A proposed draft tied to current implemented schemas; no dispatch right."""

    input_schema_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    output_schema_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    worker_wire_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    sandbox_policy_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def exact_implemented_pair(self) -> Self:
        input_contract, output_contract = implemented_schema_contracts()
        definitions = tuple(item for item in primitive_registry() if item.name == "Synthesizer")
        if (
            len(definitions) != 1
            or self.template_id is not TemplateId.HYPOTHESIS_GENERATION
            or self.task != definitions[0].task
            or self.required_capability is not Capability.SYNTHESIZE
            or self.input_schema_id != input_contract.schema_id
            or self.output_schema_id != output_contract.schema_id
            or self.input_schema_sha256 != input_contract.schema_sha256
            or self.output_schema_sha256 != output_contract.schema_sha256
            or self.worker_wire_sha256 != worker_wire_digest()
            or self.sandbox_policy_sha256 != sandbox_policy_digest()
        ):
            raise ValueError("draft differs from implemented Synthesizer schema contract")
        return self


def bind_synthesizer_contract(draft: SpecialistDraft) -> BoundSpecialistDraft:
    """Revalidate one proposal at the data-only implemented-contract boundary."""
    if type(draft) is not SpecialistDraft:
        raise ValueError("exact unqualified specialist proposal required")
    checked = SpecialistDraft.model_validate(draft.model_dump(mode="python"))
    input_contract, output_contract = implemented_schema_contracts()
    return BoundSpecialistDraft(
        **checked.model_dump(mode="python"),
        input_schema_sha256=input_contract.schema_sha256,
        output_schema_sha256=output_contract.schema_sha256,
        worker_wire_sha256=worker_wire_digest(),
        sandbox_policy_sha256=sandbox_policy_digest(),
    )


def verify_bound_synthesizer_contract(candidate: BoundSpecialistDraft) -> BoundSpecialistDraft:
    """Recheck a proposed binding at a later data-only consumption boundary."""
    if type(candidate) is not BoundSpecialistDraft:
        raise ValueError("exact bound specialist proposal required")
    return BoundSpecialistDraft.model_validate(candidate.model_dump(mode="python"))


class BoundScoutDraft(SpecialistDraft):
    """A data-only Scout metadata proposal; it grants no dispatch authority."""

    input_schema_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    output_schema_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    worker_wire_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    worker_code_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    sandbox_policy_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def exact_scout_metadata_path(self) -> Self:
        input_contract, output_contract = scout_metadata_schema_contracts()
        definitions = tuple(item for item in primitive_registry() if item.name == "Scout")
        policy = isolated_scout.SCOUT_SANDBOX_POLICY
        if (
            len(definitions) != 1
            or not _scout_wire_is_expected()
            or type(policy) is not isolated_scout.ScoutSandboxPolicy
            or policy != isolated_scout.ScoutSandboxPolicy()
            or self.template_id is not TemplateId.RETRIEVAL
            or self.task != definitions[0].task
            or self.required_capability is not Capability.OBSERVE
            or self.input_schema_id != input_contract.schema_id
            or self.output_schema_id != output_contract.schema_id
            or self.input_schema_sha256 != input_contract.schema_sha256
            or self.output_schema_sha256 != output_contract.schema_sha256
            or self.worker_wire_sha256 != scout_worker_wire_digest()
            or self.worker_code_sha256 != isolated_scout.scout_worker_sha256()
            or self.worker_code_sha256 != hashlib.sha256(
                Path(__file__).with_name("cognitive_scout_worker.py").read_bytes()
            ).hexdigest()
            or self.sandbox_policy_sha256 != scout_sandbox_policy_digest()
        ):
            raise ValueError("draft differs from implemented Scout metadata contract")
        return self


def bind_scout_contract(draft: SpecialistDraft) -> BoundScoutDraft:
    """Revalidate one proposed Scout metadata binding without activating it."""
    if type(draft) is not SpecialistDraft:
        raise ValueError("exact unqualified specialist proposal required")
    checked = SpecialistDraft.model_validate(draft.model_dump(mode="python"))
    input_contract, output_contract = scout_metadata_schema_contracts()
    return BoundScoutDraft(
        **checked.model_dump(mode="python"),
        input_schema_sha256=input_contract.schema_sha256,
        output_schema_sha256=output_contract.schema_sha256,
        worker_wire_sha256=scout_worker_wire_digest(),
        worker_code_sha256=isolated_scout.scout_worker_sha256(),
        sandbox_policy_sha256=scout_sandbox_policy_digest(),
    )


def verify_bound_scout_contract(candidate: BoundScoutDraft) -> BoundScoutDraft:
    """Recheck a stored proposal against the current local Scout path."""
    if type(candidate) is not BoundScoutDraft:
        raise ValueError("exact bound Scout proposal required")
    return BoundScoutDraft.model_validate(candidate.model_dump(mode="python"))


def proposed_templates() -> tuple[GenomeTemplate, ...]:
    """Return exactly the fifteen blueprint proposals in canonical enum order."""
    return tuple(
        GenomeTemplate(template_id=template_id, responsibility=_RESPONSIBILITIES[template_id])
        for template_id in TemplateId
    )


def template_digest() -> str:
    """Hash canonical proposal data; this is not a code or qualification hash."""
    data = [template.model_dump(mode="json") for template in proposed_templates()]
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(encoded).hexdigest()
