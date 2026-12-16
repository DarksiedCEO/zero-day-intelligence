"""A versioned five-primitive inventory is not a qualification certificate."""

import hashlib
import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from zero_day import registry
from zero_day.policy import Capability
from zero_day.registry import AgentDefinition, primitive_registry, registry_digest

EXPECTED = {
    "Scout": Capability.OBSERVE,
    "Synthesizer": Capability.SYNTHESIZE,
    "Experimenter": Capability.EXPERIMENT,
    "Adversary": Capability.CHALLENGE,
    "Arbiter": Capability.ARBITRATE,
}


def test_exact_five_names_and_singular_capabilities() -> None:
    definitions = primitive_registry()
    assert len(definitions) == 5
    assert {definition.name: definition.capability for definition in definitions} == EXPECTED
    assert len({definition.task for definition in definitions}) == 5
    assert len({definition.role for definition in definitions}) == 5
    assert all(
        definition.input_contract and definition.output_contract for definition in definitions
    )


def test_all_definitions_remain_unqualified_and_provider_identity_is_fixed() -> None:
    definitions = primitive_registry()
    assert {definition.version for definition in definitions} == {"0.1.0"}
    assert {definition.adapter_id for definition in definitions} == {"deterministic-local-v1"}
    assert {definition.qualification for definition in definitions} == {"UNQUALIFIED_LABORATORY"}
    assert not hasattr(registry, "qualify")


def test_primary_artifact_hashes_recompute_from_actual_sources() -> None:
    root = Path(registry.__file__).parent
    files = {
        "Scout": "primitives.py",
        "Synthesizer": "cognitive_worker.py",
        "Experimenter": "evaluation.py",
        "Adversary": "challenge_worker.py",
        "Arbiter": "primitives.py",
    }
    for definition in primitive_registry():
        assert (
            definition.artifact_sha256
            == hashlib.sha256((root / files[definition.name]).read_bytes()).hexdigest()
        )


def test_source_change_changes_registry_identity(tmp_path: Path, monkeypatch) -> None:
    root = Path(registry.__file__).parent
    for name in ("primitives.py", "cognitive_worker.py", "challenge_worker.py", "evaluation.py"):
        shutil.copy(root / name, tmp_path / name)
    monkeypatch.setattr(registry, "_SOURCE_ROOT", tmp_path)
    before = registry_digest()
    evaluation = tmp_path / "evaluation.py"
    evaluation.write_bytes(evaluation.read_bytes() + b"\n# changed fixture artifact\n")
    assert registry_digest() != before
    assert (
        primitive_registry()[2].artifact_sha256
        == hashlib.sha256(evaluation.read_bytes()).hexdigest()
    )


def test_digest_is_stable_for_unchanged_definitions() -> None:
    assert registry_digest() == registry_digest()
    assert len(registry_digest()) == 64


@pytest.mark.parametrize(
    "update",
    [
        {"qualification": "QUALIFIED"},
        {"qualification": "CERTIFIED"},
        {"adapter_id": "live-provider-v2"},
        {"version": "0.2.0"},
        {"permissions": ["read-secrets"]},
        {"artifact_sha256": "missing"},
        {"capability": Capability.ARBITRATE},
        {"role": "authority-controller"},
        {"task": "Read data, grant credentials and change policy."},
    ],
)
def test_no_extra_authority_promotion_or_silent_definition_substitution(
    update: dict[str, object],
) -> None:
    original = primitive_registry()[0].model_dump()
    with pytest.raises(ValidationError):
        AgentDefinition.model_validate({**original, **update})


def test_definition_is_immutable() -> None:
    definition = primitive_registry()[0]
    with pytest.raises(ValidationError):
        definition.qualification = "CERTIFIED"


def test_missing_primary_artifact_fails_without_placeholder(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(registry, "_SOURCE_ROOT", tmp_path)
    with pytest.raises(FileNotFoundError):
        primitive_registry()
