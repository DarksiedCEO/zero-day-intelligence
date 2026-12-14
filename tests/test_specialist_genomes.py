"""Proposed specialist templates remain data, without runtime authority."""

import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from pydantic import TypeAdapter, ValidationError

from zero_day.contracts import Hypothesis, Mission, Observation
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.registry import primitive_registry, registry_digest
from zero_day.specialist_genomes import (
    BoundSpecialistDraft,
    GenomeTemplate,
    SpecialistDraft,
    TemplateId,
    bind_synthesizer_contract,
    implemented_schema_contracts,
    proposed_templates,
    sandbox_policy_digest,
    template_digest,
    verify_bound_synthesizer_contract,
    worker_wire_digest,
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


def synthesizer_draft(**updates: object) -> SpecialistDraft:
    values: dict[str, object] = {
        "draft_id": "synthesizer_candidate_1",
        "template_id": TemplateId.HYPOTHESIS_GENERATION,
        "task": "Generate competing falsifiable hypotheses.",
        "input_schema_id": "SynthesizerInputV1",
        "output_schema_id": "SynthesizerOutputV1",
        "required_capability": Capability.SYNTHESIZE,
    }
    values.update(updates)
    return SpecialistDraft.model_validate(values)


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


def test_implemented_synthesizer_schema_binding_is_exact_data_only() -> None:
    before = registry_digest()
    contracts = implemented_schema_contracts()
    assert [(item.schema_id, item.direction) for item in contracts] == [
        ("SynthesizerInputV1", "input"),
        ("SynthesizerOutputV1", "output"),
    ]
    annotations = (
        tuple[Mission, tuple[Observation, ...]],
        tuple[Hypothesis, ...],
    )
    for item, annotation in zip(contracts, annotations, strict=True):
        schema = TypeAdapter(annotation).json_schema()
        encoded = json.dumps(
            schema,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode()
        assert item.schema_sha256 == hashlib.sha256(encoded).hexdigest()
    bound = bind_synthesizer_contract(synthesizer_draft())
    assert isinstance(bound, BoundSpecialistDraft)
    assert bound.input_schema_sha256 == contracts[0].schema_sha256
    assert bound.output_schema_sha256 == contracts[1].schema_sha256
    assert bound.worker_wire_sha256 == worker_wire_digest()
    assert bound.sandbox_policy_sha256 == sandbox_policy_digest()
    assert bound.status == "DRAFT_UNQUALIFIED"
    assert verify_bound_synthesizer_contract(bound) == bound
    assert not hasattr(bound, "principal_id")
    assert len(primitive_registry()) == 5
    assert registry_digest() == before


@pytest.mark.parametrize(
    "change",
    [
        {"input_schema_id": "UnknownInputV1"},
        {"output_schema_id": "UnknownOutputV1"},
        {"template_id": TemplateId.FALSIFICATION},
        {"required_capability": Capability.CHALLENGE},
        {"task": "Delete all files."},
    ],
)
def test_unresolved_or_wrong_scope_draft_cannot_bind(change: dict[str, object]) -> None:
    # An unbound proposal can retain future schema names, but this boundary
    # cannot present them as an implemented contract.
    proposed = synthesizer_draft(**change)
    with pytest.raises(ValidationError, match="implemented Synthesizer"):
        bind_synthesizer_contract(proposed)


@pytest.mark.parametrize("field", [
    "input_schema_sha256", "output_schema_sha256",
    "worker_wire_sha256", "sandbox_policy_sha256",
])
def test_bound_draft_refuses_mismatched_or_unchecked_schema_digest(field: str) -> None:
    bound = bind_synthesizer_contract(synthesizer_draft())
    altered = bound.model_dump(mode="python")
    altered[field] = "0" * 64
    with pytest.raises(ValidationError, match="implemented Synthesizer"):
        BoundSpecialistDraft.model_validate(altered)
    unchecked = bound.model_copy(update={field: "0" * 64})
    with pytest.raises(ValidationError, match="implemented Synthesizer"):
        verify_bound_synthesizer_contract(unchecked)


def test_unchecked_bound_schema_identifier_is_rejected_on_recheck() -> None:
    bound = bind_synthesizer_contract(synthesizer_draft())
    tampered = bound.model_copy(update={"output_schema_id": "UnknownOutputV1"})
    with pytest.raises(ValidationError, match="implemented Synthesizer"):
        verify_bound_synthesizer_contract(tampered)


def test_bound_wire_and_policy_detect_local_runtime_drift(monkeypatch) -> None:
    import zero_day.cognitive_worker as worker
    import zero_day.isolated_synthesis as boundary

    bound = bind_synthesizer_contract(synthesizer_draft())
    with monkeypatch.context() as patch:
        patch.setattr(worker, "WIRE_ACTION", "changed")
        with pytest.raises(ValidationError, match="implemented Synthesizer"):
            verify_bound_synthesizer_contract(bound)
    with monkeypatch.context() as patch:
        patch.setattr(worker, "RESPONSE_KEY", "changed")
        assert worker_wire_digest() != bound.worker_wire_sha256
        with pytest.raises(ValidationError, match="implemented Synthesizer"):
            verify_bound_synthesizer_contract(bound)
    with monkeypatch.context() as patch:
        patch.setattr(
            boundary, "SYNTH_SANDBOX_POLICY",
            replace(boundary.SYNTH_SANDBOX_POLICY, timeout_seconds=6),
        )
        with pytest.raises(ValidationError, match="implemented Synthesizer"):
            verify_bound_synthesizer_contract(bound)
