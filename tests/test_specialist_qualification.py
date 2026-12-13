"""Five primitive preflights never become specialist qualification or dispatch."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from zero_day.contracts import Mission
from zero_day.policy import Capability, Principal
from zero_day.registry import primitive_registry, registry_digest
from zero_day.specialist_qualification import (
    PrimitiveDispatchPreflight,
    SpecialistPreflightDenied,
    definition_digest,
    preflight_primitive_dispatch,
)

NOW = datetime(2026, 12, 13, 12, tzinfo=UTC)


def _scope(capability: Capability) -> tuple[Mission, Principal]:
    mission = Mission(tenant_id="tenant", mission_id="mission", cutoff=NOW + timedelta(hours=1))
    principal = Principal(
        principal_id="controller",
        tenant_id="tenant",
        mission_id="mission",
        capabilities=frozenset({capability}),
        expires_at=NOW + timedelta(minutes=30),
    )
    return mission, principal


def test_exact_five_preflights_remain_undispatched_and_unqualified() -> None:
    definitions = primitive_registry()
    assert len(definitions) == 5
    assert len({item.task for item in definitions}) == 5
    for definition in definitions:
        mission, principal = _scope(definition.capability)
        result = preflight_primitive_dispatch(
            definition.name, definition, mission, principal, now=NOW
        )
        assert result.definition_sha256 == definition_digest(definition)
        assert result.registry_sha256 == registry_digest()
        assert result.required_capability is definition.capability
        assert result.qualification == "UNQUALIFIED_LABORATORY"
        assert result.dispatch == "NOT_DISPATCHED"
        assert result.certification == "HELD"
        assert PrimitiveDispatchPreflight.model_validate_json(result.model_dump_json()) == result


def test_wrong_definition_and_extra_capability_fail_before_preflight() -> None:
    definition = primitive_registry()[0]
    mission, principal = _scope(definition.capability)
    with pytest.raises(SpecialistPreflightDenied):
        preflight_primitive_dispatch(
            "Arbiter", definition, mission, principal, now=NOW
        )
    changed = definition.model_copy(update={"artifact_sha256": "0" * 64})
    with pytest.raises(SpecialistPreflightDenied):
        preflight_primitive_dispatch(
            definition.name, changed, mission, principal, now=NOW
        )
    overpowered = principal.model_copy(
        update={"capabilities": frozenset({Capability.OBSERVE, Capability.ARBITRATE})}
    )
    with pytest.raises(SpecialistPreflightDenied):
        preflight_primitive_dispatch(
            definition.name, definition, mission, overpowered, now=NOW
        )
    underpowered = principal.model_copy(update={"capabilities": frozenset()})
    with pytest.raises(SpecialistPreflightDenied):
        preflight_primitive_dispatch(
            definition.name, definition, mission, underpowered, now=NOW
        )


@pytest.mark.parametrize("fault", ["tenant", "mission", "expiry", "cutoff"])
def test_wrong_scope_and_expired_times_fail_closed(fault: str) -> None:
    definition = primitive_registry()[0]
    mission, principal = _scope(definition.capability)
    if fault == "tenant":
        principal = principal.model_copy(update={"tenant_id": "other"})
    elif fault == "mission":
        principal = principal.model_copy(update={"mission_id": "other"})
    elif fault == "expiry":
        principal = principal.model_copy(update={"expires_at": NOW})
    else:
        mission = mission.model_copy(update={"cutoff": NOW})
    with pytest.raises(SpecialistPreflightDenied):
        preflight_primitive_dispatch(
            definition.name, definition, mission, principal, now=NOW
        )


def test_serialized_preflight_cannot_relabel_or_rebind_identity() -> None:
    definition = primitive_registry()[0]
    mission, principal = _scope(definition.capability)
    value = preflight_primitive_dispatch(definition.name, definition, mission, principal, now=NOW)
    for change in (
        {"definition_sha256": "0" * 64},
        {"registry_sha256": "0" * 64},
        {"required_capability": Capability.ARBITRATE},
        {"dispatch": "DISPATCHED"},
        {"qualification": "QUALIFIED"},
        {"certification": "CERTIFIED"},
        {"format_version": True},
        {"extra": "authority"},
    ):
        with pytest.raises((ValidationError, SpecialistPreflightDenied)):
            PrimitiveDispatchPreflight.model_validate(value.model_dump() | change)


def test_untrusted_type_or_missing_source_denies_without_fallback(tmp_path, monkeypatch) -> None:
    import zero_day.registry as registry

    definition = primitive_registry()[0]
    mission, principal = _scope(definition.capability)
    with pytest.raises(SpecialistPreflightDenied):
        preflight_primitive_dispatch(
            definition.name, definition, mission, object(), now=NOW  # type: ignore[arg-type]
        )
    monkeypatch.setattr(registry, "_SOURCE_ROOT", tmp_path)
    with pytest.raises(SpecialistPreflightDenied):
        preflight_primitive_dispatch(
            definition.name, definition, mission, principal, now=NOW
        )
