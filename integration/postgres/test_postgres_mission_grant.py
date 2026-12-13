"""Owned local grant persistence, current-use and tamper checks."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import Event
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

import zero_day.postgres_mission_grant as pg_grants
from zero_day.contracts import Mission
from zero_day.policy import Capability, Principal
from zero_day.postgres import PostgresUnavailable
from zero_day.postgres_mission_grant import (
    GrantConflict,
    GrantDenied,
    GrantIssueAuthority,
    GrantRevokeAuthority,
    MissionGrant,
    PostgresMissionGrantLedger,
)

START = datetime(2026, 12, 13, 12, tzinfo=UTC)


@pytest.fixture
def owner(pg_config):
    issue, revoke = GrantIssueAuthority(), GrantRevokeAuthority()
    ledger = PostgresMissionGrantLedger(
        pg_config,
        schema="genesis_" + uuid4().hex,
        issue_authority=issue,
        revoke_authority=revoke,
    )
    return ledger, issue, revoke


def grant(mission_id="m", tenant_id="t"):
    mission = Mission(tenant_id=tenant_id, mission_id=mission_id, cutoff=START + timedelta(hours=2))
    principal = Principal(
        principal_id="controller",
        tenant_id=tenant_id,
        mission_id=mission_id,
        capabilities=frozenset({Capability.EXPERIMENT}),
        expires_at=START + timedelta(hours=1),
    )
    return MissionGrant(
        mission=mission, principal=principal, issuer_id="local_owner", issued_at=START
    )


def test_issue_current_expiry_revoke_and_immutable_identity(owner):
    ledger, issue, revoke = owner
    value = grant()
    digest = ledger.issue(value, authority=issue)
    assert digest == value.sha256()
    assert (
        ledger.current(
            "t",
            "m",
            principal=value.principal,
            capability=Capability.EXPERIMENT,
            now=START + timedelta(minutes=5),
        )
        == value
    )
    with pytest.raises(GrantConflict):
        ledger.issue(value, authority=issue)
    for at in (
        START - timedelta(seconds=1),
        START + timedelta(hours=1),
        START + timedelta(hours=2),
    ):
        with pytest.raises(GrantDenied):
            ledger.current(
                "t", "m", principal=value.principal, capability=Capability.EXPERIMENT, now=at
            )
    ledger.revoke("t", "m", authority=revoke, at=START + timedelta(minutes=10))
    with pytest.raises(GrantDenied):
        ledger.current(
            "t",
            "m",
            principal=value.principal,
            capability=Capability.EXPERIMENT,
            now=START + timedelta(minutes=5),
        )
    with pytest.raises(GrantDenied):
        ledger.revoke("t", "m", authority=revoke, at=START + timedelta(minutes=10))


def test_wrong_roles_scope_and_capability_fail_closed(owner):
    ledger, issue, revoke = owner
    value = grant()
    with pytest.raises(GrantDenied):
        ledger.issue(value, authority=GrantIssueAuthority())
    ledger.issue(value, authority=issue)
    for tenant, mission, principal, capability in (
        ("other", "m", value.principal, Capability.EXPERIMENT),
        ("t", "other", value.principal, Capability.EXPERIMENT),
        (
            "t",
            "m",
            value.principal.model_copy(update={"tenant_id": "other"}),
            Capability.EXPERIMENT,
        ),
        ("t", "m", value.principal, Capability.ARBITRATE),
    ):
        with pytest.raises(GrantDenied):
            ledger.current(
                tenant,
                mission,
                principal=principal,
                capability=capability,
                now=START + timedelta(minutes=1),
            )
    with pytest.raises(GrantDenied):
        ledger.revoke("t", "m", authority=GrantRevokeAuthority(), at=START + timedelta(minutes=1))
    assert (
        ledger.current(
            "t",
            "m",
            principal=value.principal,
            capability=Capability.EXPERIMENT,
            now=START + timedelta(minutes=1),
        )
        == value
    )


def test_hostile_equality_and_unchecked_principal_copy_cannot_impersonate(owner):
    ledger, issue, _ = owner
    value = grant()
    ledger.issue(value, authority=issue)

    class EqualToEverything:
        def __eq__(self, other):
            return True

    hostile = EqualToEverything()
    invalid_copy = value.principal.model_copy(update={"capabilities": "EXPERIMENT"})
    for supplied in (hostile, invalid_copy):
        with pytest.raises(GrantDenied):
            ledger.current(
                "t",
                "m",
                principal=supplied,
                capability=Capability.EXPERIMENT,
                now=START + timedelta(minutes=1),
            )
        with ledger.config.connect() as db:
            with pytest.raises(GrantDenied):
                ledger.current_locked(
                    db,
                    "t",
                    "m",
                    principal=supplied,
                    capability=Capability.EXPERIMENT,
                    now=START + timedelta(minutes=1),
                )


def test_altered_body_or_digest_denies_current(owner):
    ledger, issue, _ = owner
    value = grant()
    ledger.issue(value, authority=issue)
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET digest=%s WHERE tenant='t' AND mission='m'").format(
                ledger.table
            ),
            ("0" * 64,),
        )
    with pytest.raises(GrantDenied):
        ledger.current(
            "t",
            "m",
            principal=value.principal,
            capability=Capability.EXPERIMENT,
            now=START + timedelta(minutes=1),
        )


def test_concurrent_duplicate_issue_has_one_winner(owner):
    ledger, issue, _ = owner
    value = grant()

    def attempt(_):
        try:
            ledger.issue(value, authority=issue)
            return True
        except GrantConflict:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(attempt, range(2))) == 1


def test_concurrent_distinct_missions_respect_tenant_cap(owner, monkeypatch):
    ledger, issue, _ = owner
    monkeypatch.setattr(pg_grants, "MAX_GRANTS_PER_TENANT", 1)

    def attempt(mission_id):
        try:
            ledger.issue(grant(mission_id), authority=issue)
            return True
        except GrantDenied:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(attempt, ("one", "two"))) == 1
    with ledger.config.connect() as db:
        assert db.execute(
            sql.SQL("SELECT count(*) FROM {} WHERE tenant=%s").format(ledger.table), ("t",)
        ).fetchone() == (1,)


def test_unconfirmed_issuance_rolls_back_without_success(owner, monkeypatch):
    ledger, issue, _ = owner
    original = ledger._load
    calls = 0

    def unconfirmed(db, tenant, mission):
        nonlocal calls
        calls += 1
        if calls == 2:
            return None
        return original(db, tenant, mission)

    with monkeypatch.context() as patch:
        patch.setattr(ledger, "_load", unconfirmed)
        with pytest.raises(GrantDenied):
            ledger.issue(grant(), authority=issue)
    with ledger.config.connect() as db:
        count = db.execute(sql.SQL("SELECT count(*) FROM {}").format(ledger.table)).fetchone()
        assert count == (0,)


def test_unconfirmed_revocation_rolls_back_without_success(owner, monkeypatch):
    ledger, issue, revoke = owner
    value = grant()
    ledger.issue(value, authority=issue)
    original = ledger._load
    calls = 0

    def unconfirmed(db, tenant, mission):
        nonlocal calls
        calls += 1
        result = original(db, tenant, mission)
        if calls == 2:
            return value, None
        return result

    with monkeypatch.context() as patch:
        patch.setattr(ledger, "_load", unconfirmed)
        with pytest.raises(GrantDenied):
            ledger.revoke("t", "m", authority=revoke, at=START + timedelta(minutes=10))
    assert (
        ledger.current(
            "t",
            "m",
            principal=value.principal,
            capability=Capability.EXPERIMENT,
            now=START + timedelta(minutes=1),
        )
        == value
    )


def test_reopen_rejects_public_column_update_grant(owner):
    ledger, issue, revoke = owner
    with ledger.config.connect() as db:
        db.execute(sql.SQL("GRANT UPDATE(body) ON {} TO PUBLIC").format(ledger.table))
    with pytest.raises(GrantDenied):
        PostgresMissionGrantLedger(
            ledger.config,
            schema=ledger.schema,
            issue_authority=issue,
            revoke_authority=revoke,
        )


def test_postcommit_lost_issuance_response_reports_uncertainty(owner, monkeypatch):
    ledger, issue, _ = owner
    value = grant()
    original = type(ledger.config).connect

    @contextmanager
    def lost_after_commit(config):
        with original(config) as db:
            yield db
        raise psycopg.OperationalError("lost committed response")

    with monkeypatch.context() as patch:
        patch.setattr(type(ledger.config), "connect", lost_after_commit)
        with pytest.raises(PostgresUnavailable):
            ledger.issue(value, authority=issue)
    assert (
        ledger.current(
            "t",
            "m",
            principal=value.principal,
            capability=Capability.EXPERIMENT,
            now=START + timedelta(minutes=1),
        )
        == value
    )


def test_current_transaction_blocks_concurrent_revocation(owner):
    ledger, issue, revoke = owner
    value = grant()
    ledger.issue(value, authority=issue)
    started = Event()

    def revoke_later():
        started.set()
        ledger.revoke("t", "m", authority=revoke, at=START + timedelta(minutes=10))

    with ThreadPoolExecutor(max_workers=1) as pool:
        with ledger.config.connect() as db:
            assert (
                ledger.current_locked(
                    db,
                    "t",
                    "m",
                    principal=value.principal,
                    capability=Capability.EXPERIMENT,
                    now=START + timedelta(minutes=1),
                )
                == value
            )
            future = pool.submit(revoke_later)
            assert started.wait(1)
            with pytest.raises(FutureTimeout):
                future.result(timeout=0.1)
        future.result(timeout=3)
    with pytest.raises(GrantDenied):
        ledger.current(
            "t",
            "m",
            principal=value.principal,
            capability=Capability.EXPERIMENT,
            now=START + timedelta(minutes=11),
        )


def test_revocation_single_field_tampering_cannot_reactivate(owner):
    ledger, issue, revoke = owner
    value = grant()
    ledger.issue(value, authority=issue)
    ledger.revoke("t", "m", authority=revoke, at=START + timedelta(minutes=10))
    for statement in (
        "UPDATE {} SET revoked_at=NULL WHERE tenant='t' AND mission='m'",
        "UPDATE {} SET revocation_sha256=NULL WHERE tenant='t' AND mission='m'",
    ):
        with pytest.raises(psycopg.Error):
            with ledger.config.connect() as db:
                db.execute(sql.SQL(statement).format(ledger.table))
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET revoked_at=%s WHERE tenant='t' AND mission='m'").format(
                ledger.table
            ),
            ((START + timedelta(minutes=11)).isoformat(),),
        )
    with pytest.raises(GrantDenied):
        with ledger.config.connect() as db:
            ledger._load(db, "t", "m")
    with pytest.raises(GrantDenied):
        ledger.current(
            "t",
            "m",
            principal=value.principal,
            capability=Capability.EXPERIMENT,
            now=START + timedelta(minutes=12),
        )
