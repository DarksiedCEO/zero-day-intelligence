"""Proposed specialist templates remain data, without runtime authority."""

import hashlib
import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from zero_day.contracts import Mission
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.registry import primitive_registry, registry_digest
from zero_day.specialist_genomes import (
    GenomeTemplate,
    SpecialistDraft,
    TemplateId,
    proposed_templates,
    template_digest,
)


def draft() -> SpecialistDraft:
    return SpecialistDraft(
        draft_id="candidate_1",
        template_id=TemplateId.FALSIFICATION,
        task="Seek a counterexample to one hypothesis.",
        input_schema_id="HypothesisV1",
        output_schema_id="CounterexampleV1",
        required_capability=Capability.CHALLENGE,
    )


def test_exact_blueprint_template_vocabulary_and_digest() -> None:
    templates = proposed_templates()
    assert len(templates) == len(TemplateId) == 15
    assert {item.template_id for item in templates} == set(TemplateId)
    assert {item.status for item in templates} == {"PROPOSED_ONLY"}
    assert {item.version for item in templates} == {1}
    encoded = json.dumps(
        [item.model_dump(mode="json") for item in templates],
        sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    ).encode()
    assert template_digest() == hashlib.sha256(encoded).hexdigest()
    assert template_digest() == template_digest()


def test_draft_has_one_task_typed_schema_ids_and_declared_capability() -> None:
    item = draft()
    assert item.status == "DRAFT_UNQUALIFIED"
    assert item.version == 1
    assert item.template_id is TemplateId.FALSIFICATION
    assert item.required_capability is Capability.CHALLENGE
    assert not hasattr(item, "capabilities")
    assert not hasattr(item, "principal_id")


@pytest.mark.parametrize(
    "change",
    [
        {"version": 2},
        {"version": True},
        {"version": 1.0},
        {"status": "QUALIFIED"},
        {"status": "CERTIFIED"},
        {"template_id": "unregistered"},
        {"required_capability": "ADMIN"},
        {"required_capability": ["CHALLENGE", "ARBITRATE"]},
        {"task": ""},
        {"tasks": ["read", "grant"]},
        {"permissions": ["grant"]},
        {"input_schema_id": "not a schema id"},
    ],
)
def test_draft_denies_contract_and_authority_promotion(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SpecialistDraft.model_validate({**draft().model_dump(), **change})


def test_template_cannot_be_rewritten_or_reclassified() -> None:
    entry = proposed_templates()[0]
    for change in (
        {"responsibility": "Grant all capabilities."},
        {"status": "ACTIVE"},
        {"version": 2},
        {"version": True},
        {"version": 1.0},
    ):
        with pytest.raises(ValidationError):
            GenomeTemplate.model_validate({**entry.model_dump(), **change})
    with pytest.raises(ValidationError):
        entry.status = "ACTIVE"
    with pytest.raises(ValidationError):
        draft().status = "QUALIFIED"


def test_draft_cannot_authorize_and_does_not_change_runtime_registry() -> None:
    before = registry_digest()
    item = draft()
    mission = Mission(mission_id="m", tenant_id="t", cutoff=datetime.now(UTC))
    with pytest.raises(PolicyDenied):
        authorize(item, mission, Capability.CHALLENGE, datetime.now(UTC))  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        Principal.model_validate(item.model_dump())
    assert len(primitive_registry()) == 5
    assert registry_digest() == before
