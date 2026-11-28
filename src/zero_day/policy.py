"""Controller-owned authorization; cognitive output cannot grant capabilities."""

from datetime import datetime
from enum import StrEnum

from pydantic import AwareDatetime

from zero_day.contracts import Identifier, Mission, StrictModel
from zero_day.temporal import instant_microseconds


class Capability(StrEnum):
    OBSERVE = "OBSERVE"
    SYNTHESIZE = "SYNTHESIZE"
    EXPERIMENT = "EXPERIMENT"
    CHALLENGE = "CHALLENGE"
    ARBITRATE = "ARBITRATE"


class Principal(StrictModel):
    """Trusted controller input, never constructed from worker output."""

    principal_id: Identifier
    tenant_id: Identifier
    mission_id: Identifier
    capabilities: frozenset[Capability]
    expires_at: AwareDatetime


class PolicyDenied(Exception):
    """The requested operation lacks valid, scoped authority."""


def authorize(
    principal: Principal,
    mission: Mission,
    capability: Capability,
    now: datetime,
) -> None:
    """Allow only an explicit capability in an unexpired matching session."""
    if not isinstance(principal, Principal) or not isinstance(mission, Mission):
        raise PolicyDenied("validated principal and mission required")
    if not isinstance(capability, Capability):
        raise PolicyDenied("typed capability required")
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise PolicyDenied("aware authorization clock required")
    if principal.tenant_id != mission.tenant_id or principal.mission_id != mission.mission_id:
        raise PolicyDenied("principal scope mismatch")
    if instant_microseconds(principal.expires_at) <= instant_microseconds(now):
        raise PolicyDenied("principal session expired")
    if capability not in principal.capabilities:
        raise PolicyDenied("capability not granted")
