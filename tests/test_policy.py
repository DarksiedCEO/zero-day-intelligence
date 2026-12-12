from datetime import UTC, datetime, timedelta, tzinfo

import pytest
from pydantic import ValidationError

from zero_day.contracts import Mission
from zero_day.policy import Capability, PolicyDenied, Principal, authorize

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def principal(**changes: object) -> Principal:
    values: dict[str, object] = {
        "principal_id": "scout1",
        "tenant_id": "tenant1",
        "mission_id": "mission1",
        "capabilities": frozenset({Capability.OBSERVE}),
        "expires_at": NOW + timedelta(hours=1),
    }
    return Principal.model_validate(values | changes)


def mission(**changes: object) -> Mission:
    return Mission.model_validate(
        {
            "mission_id": "mission1",
            "tenant_id": "tenant1",
            "cutoff": NOW,
        }
        | changes
    )


def test_scoped_unexpired_principal_can_observe() -> None:
    assert authorize(principal(), mission(), Capability.OBSERVE, NOW) is None


@pytest.mark.parametrize("changes", [{"tenant_id": "other"}, {"mission_id": "other"}])
def test_cross_tenant_and_cross_mission_authority_is_denied(changes: dict[str, object]) -> None:
    with pytest.raises(PolicyDenied):
        authorize(principal(), mission(**changes), Capability.OBSERVE, NOW)


@pytest.mark.parametrize("delta", [timedelta(0), timedelta(seconds=-1)])
def test_session_expiry_is_exclusive(delta: timedelta) -> None:
    with pytest.raises(PolicyDenied):
        authorize(principal(expires_at=NOW + delta), mission(), Capability.OBSERVE, NOW)


@pytest.mark.parametrize("capability", list(Capability))
def test_empty_capabilities_deny_every_operation(capability: Capability) -> None:
    with pytest.raises(PolicyDenied):
        authorize(principal(capabilities=frozenset()), mission(), capability, NOW)


def test_granted_observation_does_not_grant_other_operations() -> None:
    with pytest.raises(PolicyDenied):
        authorize(principal(), mission(), Capability.ARBITRATE, NOW)


@pytest.mark.parametrize("capability", ["OBSERVE", "observe", None, 1])
def test_runtime_strings_cannot_impersonate_capabilities(capability: object) -> None:
    with pytest.raises(PolicyDenied):
        authorize(principal(), mission(), capability, NOW)  # type: ignore[arg-type]


def test_naive_authorization_clock_is_denied() -> None:
    with pytest.raises(PolicyDenied):
        authorize(principal(), mission(), Capability.OBSERVE, NOW.replace(tzinfo=None))


@pytest.mark.parametrize("fault", [TypeError, RuntimeError])
def test_faulty_authorization_clock_denies_without_leaking_details(fault) -> None:
    class BrokenTimezone(tzinfo):
        def utcoffset(self, dt):
            raise fault("untrusted timezone detail")

        def dst(self, dt):
            return timedelta(0)

    hostile_now = datetime(2026, 1, 1, tzinfo=BrokenTimezone())
    with pytest.raises(PolicyDenied, match="aware authorization clock required") as exc:
        authorize(principal(), mission(), Capability.OBSERVE, hostile_now)
    assert "untrusted timezone detail" not in str(exc.value)


def test_authorization_clock_does_not_swallow_interrupt() -> None:
    class InterruptedTimezone(tzinfo):
        def utcoffset(self, dt):
            raise KeyboardInterrupt

        def dst(self, dt):
            return timedelta(0)

    with pytest.raises(KeyboardInterrupt):
        authorize(
            principal(), mission(), Capability.OBSERVE,
            datetime(2026, 1, 1, tzinfo=InterruptedTimezone()),
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"expires_at": NOW.replace(tzinfo=None)},
        {"expires_at": NOW.isoformat()},
        {"principal_id": "../admin"},
        {"tenant_id": ""},
        {"mission_id": "a" * 65},
        {"capabilities": [Capability.OBSERVE]},
        {"capabilities": frozenset({"OBSERVE"})},
        {"is_admin": True},
    ],
)
def test_principal_rejects_coercion_and_extra_authority(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        principal(**changes)


def test_principal_cannot_mutate_its_own_grants() -> None:
    p = principal()
    with pytest.raises(ValidationError):
        p.capabilities = frozenset({Capability.ARBITRATE})


@pytest.mark.parametrize(
    "changes",
    [
        {"capabilities": frozenset({"OBSERVE"})},
        {"expires_at": NOW.replace(tzinfo=None)},
        {"expires_at": NOW.isoformat()},
    ],
)
def test_authorization_revalidates_unchecked_principal_copies(changes) -> None:
    poisoned = principal().model_copy(update=changes)
    with pytest.raises(PolicyDenied):
        authorize(poisoned, mission(), Capability.OBSERVE, NOW)


def test_matching_unchecked_scope_cannot_bypass_identifier_contract() -> None:
    poisoned_principal = principal().model_copy(update={"mission_id": "../invalid"})
    poisoned_mission = mission().model_copy(update={"mission_id": "../invalid"})
    with pytest.raises(PolicyDenied):
        authorize(poisoned_principal, poisoned_mission, Capability.OBSERVE, NOW)
