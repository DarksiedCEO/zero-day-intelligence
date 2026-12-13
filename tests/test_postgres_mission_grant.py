"""Closed local grant contract and role identities."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from zero_day.contracts import Mission
from zero_day.policy import Capability, Principal
from zero_day.postgres_mission_grant import MissionGrant


def sample() -> MissionGrant:
    now = datetime(2026, 12, 13, 12, tzinfo=UTC)
    mission = Mission(tenant_id="t", mission_id="m", cutoff=now + timedelta(hours=2))
    principal = Principal(
        principal_id="controller",
        tenant_id="t",
        mission_id="m",
        capabilities=frozenset({Capability.EXPERIMENT}),
        expires_at=now + timedelta(hours=1),
    )
    return MissionGrant(
        mission=mission, principal=principal, issuer_id="local_owner", issued_at=now
    )


def test_closed_grant_identity_and_scope():
    grant = sample()
    assert len(grant.sha256()) == 64
    assert grant.certification == "HELD"
    assert MissionGrant.model_validate_json(grant.model_dump_json()) == grant
    for update in (
        {"format_version": True},
        {"certification": "CERTIFIED"},
        {"mission": grant.mission.model_copy(update={"tenant_id": "other"})},
        {"principal": grant.principal.model_copy(update={"mission_id": "other"})},
        {"issued_at": grant.principal.expires_at},
        {"extra": "value"},
    ):
        with pytest.raises(ValidationError):
            MissionGrant.model_validate(grant.model_dump() | update)
