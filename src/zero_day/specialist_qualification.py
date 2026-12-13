"""Closed preflight for five unqualified deterministic laboratory roles.

This module validates a proposed dispatch boundary. It launches no worker,
grants no capability, and cannot qualify or certify a specialist.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Literal, Self

from pydantic import ConfigDict, field_validator, model_validator

from zero_day.contracts import Mission, StrictModel
from zero_day.evidence import Digest
from zero_day.ledger import canonical
from zero_day.policy import Capability, PolicyDenied, Principal, authorize
from zero_day.registry import AgentDefinition, PrimitiveName, primitive_registry, registry_digest
from zero_day.temporal import LosslessAwareDatetime, instant_microseconds


class SpecialistPreflightDenied(ValueError):
    """A proposed primitive dispatch lacks an exact current local contract."""


def definition_digest(definition: AgentDefinition) -> Digest:
    """Hash the full closed definition, including its primary source hash."""
    if type(definition) is not AgentDefinition:
        raise SpecialistPreflightDenied("exact primitive definition required")
    try:
        checked = AgentDefinition.model_validate(
            {name: getattr(definition, name) for name in AgentDefinition.model_fields}
        )
        return hashlib.sha256(
            canonical(
                {
                    "domain": "zero-day.primitive-definition.v1",
                    "body": checked.model_dump(mode="json"),
                }
            ).encode()
        ).hexdigest()
    except (ValueError, TypeError, AttributeError) as exc:
        raise SpecialistPreflightDenied("invalid primitive definition") from exc


class PrimitiveDispatchPreflight(StrictModel):
    """Retained local observation, never an executable task or authority token."""

    model_config = ConfigDict(revalidate_instances="always", hide_input_in_errors=True)

    format_version: Literal[1] = 1
    definition: AgentDefinition
    definition_sha256: Digest
    registry_sha256: Digest
    mission: Mission
    principal: Principal
    checked_at: LosslessAwareDatetime
    required_capability: Capability
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    dispatch: Literal["NOT_DISPATCHED"] = "NOT_DISPATCHED"
    certification: Literal["HELD"] = "HELD"

    @field_validator("format_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("primitive preflight protocol 1 required")
        return value

    @model_validator(mode="after")
    def consistent_scope(self) -> Self:
        current = {item.name: item for item in primitive_registry()}
        if (
            len(current) != 5
            or self.definition.name not in current
            or canonical(self.definition.model_dump(mode="json"))
            != canonical(current[self.definition.name].model_dump(mode="json"))
            or self.definition_sha256 != definition_digest(self.definition)
            or self.registry_sha256 != registry_digest()
            or self.required_capability is not self.definition.capability
            or self.principal.capabilities != frozenset({self.required_capability})
            or instant_microseconds(self.checked_at) >= instant_microseconds(self.mission.cutoff)
        ):
            raise ValueError("primitive preflight identity or scope differs")
        authorize(self.principal, self.mission, self.required_capability, self.checked_at)
        return self


def preflight_primitive_dispatch(
    name: PrimitiveName,
    definition: AgentDefinition,
    mission: Mission,
    principal: Principal,
    *,
    now: datetime,
) -> PrimitiveDispatchPreflight:
    """Check current local identity, exact singular permission and session scope.

    This does not run or authorize a worker. Actual dispatch still needs an
    independently proven isolation and qualification boundary.
    """
    if (
        type(name) is not str
        or type(definition) is not AgentDefinition
        or type(mission) is not Mission
        or type(principal) is not Principal
    ):
        raise SpecialistPreflightDenied("exact controller contracts required")
    try:
        current = {item.name: item for item in primitive_registry()}
        if len(current) != 5 or name not in current:
            raise SpecialistPreflightDenied("unknown primitive role")
        checked = AgentDefinition.model_validate(
            {field: getattr(definition, field) for field in AgentDefinition.model_fields}
        )
        if canonical(checked.model_dump(mode="json")) != canonical(
            current[name].model_dump(mode="json")
        ):
            raise SpecialistPreflightDenied("definition differs from current registry")
        checked_mission = Mission.model_validate(
            {field: getattr(mission, field) for field in Mission.model_fields}
        )
        checked_principal = Principal.model_validate(
            {field: getattr(principal, field) for field in Principal.model_fields}
        )
        return PrimitiveDispatchPreflight(
            definition=checked,
            definition_sha256=definition_digest(checked),
            registry_sha256=registry_digest(),
            mission=checked_mission,
            principal=checked_principal,
            checked_at=now,
            required_capability=checked.capability,
        )
    except (ValueError, TypeError, AttributeError, OverflowError, PolicyDenied, OSError) as exc:
        raise SpecialistPreflightDenied("primitive preflight denied") from exc
