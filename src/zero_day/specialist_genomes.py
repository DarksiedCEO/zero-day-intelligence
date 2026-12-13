"""Data-only proposals for specialist behavior; no runtime dispatch or authority."""

import hashlib
import json
from enum import StrEnum
from typing import Literal, Self

from pydantic import Field, field_validator, model_validator

from zero_day.contracts import Identifier, Statement, StrictModel
from zero_day.policy import Capability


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
