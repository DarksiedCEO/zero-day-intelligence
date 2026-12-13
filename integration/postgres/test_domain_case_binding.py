"""Durable synthetic domain binding, mixed replay, and held current use."""

from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from psycopg import sql

import zero_day.postgres_evidence as pg
from zero_day.evidence import BoundDomainCaseReceipt, EvidenceAuthority, EvidenceDenied
from zero_day.ledger import canonical
from zero_day.source_import import SourceImportDenied, SourceImporter, SourceImportFailed

NOW = datetime(2026, 12, 13, 10, 30, tzinfo=UTC)
SPORTS = canonical({
    "format_version": 1, "synthetic": True, "case_id": "sports_one",
    "quote_at": "2026-12-01T00:00:00Z", "event_start": "2026-12-02T00:00:00Z",
    "baseline_probability": 0.4,
}).encode()
ADVERTISING = canonical({
    "format_version": 1, "synthetic": True, "case_id": "ad_one",
    "exposure_at": "2026-12-02T00:00:00Z", "baseline_probability": 0.4,
}).encode()
OBSERVATION = (
    b'{"format_version":1,"synthetic":true,"statement":"existing",'
    b'"value":0.5,"baseline_probability":0.4}'
)


@pytest.fixture
def owner(pg_config):
    authority = EvidenceAuthority()
    return pg.PostgresEvidenceLedger(
        pg_config, schema="genesis_" + uuid4().hex, authority=authority
    ), authority


def rows(ledger: pg.PostgresEvidenceLedger, tenant: str = "t"):
    with ledger.config.connect() as db:
        return db.execute(
            sql.SQL("SELECT seq,operation,result,previous_hash,hash FROM {} "
                    "WHERE tenant=%s ORDER BY seq").format(ledger.table),
            (tenant,),
        ).fetchall()


def bound(owner, *, record="r", tenant="t", domain="sports", source=SPORTS,
          clock=lambda: NOW) -> BoundDomainCaseReceipt:
    ledger, authority = owner
    return SourceImporter(ledger, clock=clock).import_bound_domain_bytes(
        record, tenant, domain, source, hashlib.sha256(source).hexdigest(),
        authority=authority,
    )


def test_mixed_old_observation_and_new_domain_wire_reopen(owner, pg_config):
    ledger, authority = owner
    observation = SourceImporter(ledger, clock=lambda: NOW).import_bound_bytes(
        "old", "t", "obs", OBSERVATION, hashlib.sha256(OBSERVATION).hexdigest(),
        authority=authority,
    )
    sports = bound(owner, record="sports")
    advertising = bound(owner, record="advertising", domain="advertising", source=ADVERTISING)
    events = rows(ledger)
    assert len(events) == 12
    assert [json.loads(events[index][1])["operation"] for index in (3, 7, 11)] == [
        "bind_synthetic_observation", "bind_synthetic_domain_case",
        "bind_synthetic_domain_case",
    ]
    assert json.loads(events[7][1])["version"] == 4
    assert "observation_id" not in json.loads(events[7][1])
    fresh_authority = EvidenceAuthority()
    reopened = pg.PostgresEvidenceLedger(
        pg_config, schema=ledger.schema, authority=fresh_authority
    )
    assert reopened.historical_binding("old", "t", authority=fresh_authority) == observation
    assert reopened.verify_current_domain_binding(
        "t", sports, authority=fresh_authority
    ) == sports
    assert reopened.verify_current_domain_binding(
        "t", advertising, authority=fresh_authority
    ) == advertising
    with pytest.raises(EvidenceDenied):
        reopened.historical_domain_binding("sports", "t", authority=authority)


def test_scope_digest_domain_and_duplicate_are_denied_without_new_events(owner):
    ledger, authority = owner
    receipt = bound(owner)
    original = rows(ledger)
    assert receipt.case.source_sha256 == hashlib.sha256(SPORTS).hexdigest()
    for tenant, domain, source, digest in (
        ("t", "sports", SPORTS, "0" * 64),
        ("t", "advertising", SPORTS, hashlib.sha256(SPORTS).hexdigest()),
        ("t", "sports", SPORTS + b" ", hashlib.sha256(SPORTS).hexdigest()),
    ):
        with pytest.raises((SourceImportDenied, SourceImportFailed)):
            SourceImporter(ledger, clock=lambda: NOW).import_bound_domain_bytes(
                "new", tenant, domain, source, digest, authority=authority
            )
    with pytest.raises(SourceImportFailed):
        bound(owner)
    assert rows(ledger) == original
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_domain_binding("other", receipt, authority=authority)


def test_wrong_authority_and_invalid_clock_stop_before_storage(owner, monkeypatch):
    ledger, authority = owner

    def forbidden(*args, **kwargs):
        pytest.fail("invalid authority reached database or clock")

    with monkeypatch.context() as patch:
        patch.setattr(ledger.config.__class__, "connect", forbidden)
        with pytest.raises(EvidenceDenied):
            SourceImporter(ledger, clock=forbidden).import_bound_domain_bytes(
                "r", "t", "sports", SPORTS, hashlib.sha256(SPORTS).hexdigest(),
                authority=EvidenceAuthority(),
            )
    with pytest.raises(SourceImportDenied):
        bound(owner, clock=lambda: datetime(2026, 12, 13))
    assert rows(ledger) == []


def test_retraction_preserves_history_and_denies_current(owner):
    ledger, authority = owner
    receipt = bound(owner)
    ledger.retract("r", "t", authority=authority)
    assert ledger.historical_domain_binding("r", "t", authority=authority) == receipt
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_domain_binding("t", receipt, authority=authority)
    assert len(rows(ledger)) == 5


def test_lost_response_never_issues_receipt_or_retries_duplicate(owner, monkeypatch):
    ledger, authority = owner
    original = ledger._import_bound_domain_source

    def lost(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("lost committed response")

    with monkeypatch.context() as patch:
        patch.setattr(ledger, "_import_bound_domain_source", lost)
        with pytest.raises(SourceImportFailed):
            bound(owner)
    recovered = ledger.historical_domain_binding("r", "t", authority=authority)
    assert recovered.certification == "HELD"
    with pytest.raises(SourceImportFailed):
        bound(owner, clock=lambda: NOW + timedelta(days=1))
    assert len(rows(ledger)) == 4


def test_concurrent_duplicate_has_one_complete_history(owner):
    def attempt(_: int):
        try:
            return bound(owner)
        except SourceImportFailed:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))
    assert sum(item is not None for item in results) == 1
    assert len(rows(owner[0])) == 4


@pytest.mark.parametrize("slots", [0, 1, 2, 3, 4])
def test_capacity_failure_rolls_back_incomplete_domain_history(owner, monkeypatch, slots):
    ledger, authority = owner
    ledger.add_raw("existing", "t", b"existing", authority=authority)
    previous = rows(ledger)
    with monkeypatch.context() as patch:
        patch.setattr(pg, "MAX_EVENTS", slots + 1)
        if slots == 4:
            assert bound(owner).domain == "sports"
        else:
            with pytest.raises(SourceImportFailed):
                bound(owner)
    if slots == 4:
        assert len(rows(ledger)) == 5
    else:
        assert rows(ledger) == previous
        with pytest.raises(EvidenceDenied):
            ledger.get("r", "t")


def test_corrupted_persisted_binding_rolls_back_and_holds(owner, monkeypatch):
    ledger, authority = owner
    load = ledger._load
    calls = 0

    def unconfirmed(db, tenant):
        nonlocal calls
        replayed, seq, head, size = load(db, tenant)
        calls += 1
        if calls == 2:
            original = replayed.historical_domain_binding

            def altered(*args, **kwargs):
                return original(*args, **kwargs).model_copy(update={"case_sha256": "0" * 64})

            monkeypatch.setattr(replayed, "historical_domain_binding", altered)
        return replayed, seq, head, size

    with monkeypatch.context() as patch:
        patch.setattr(ledger, "_load", unconfirmed)
        with pytest.raises(SourceImportFailed):
            bound(owner)
    assert rows(ledger) == []
    with pytest.raises(EvidenceDenied):
        ledger.get("r", "t")


def test_damaged_domain_result_refuses_historical_and_current_reads(owner):
    ledger, authority = owner
    receipt = bound(owner)
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET result=%s WHERE tenant=%s AND seq=4").format(
                ledger.table
            ),
            ("{}", "t"),
        )
    with pytest.raises(EvidenceDenied):
        ledger.historical_domain_binding("r", "t", authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_domain_binding("t", receipt, authority=authority)


def test_self_consistent_interleaved_prefix_denies_domain_binding(owner):
    ledger, authority = owner
    bound(owner)
    ledger.add_raw("other", "t", b"other public source", authority=authority)
    initial = rows(ledger)
    assert len(initial) == 5
    interleaved = [initial[0], initial[1], initial[4], initial[2], initial[3]]
    previous, total = pg.GENESIS_HASH, 0
    with ledger.config.connect() as db:
        for seq, original in enumerate(interleaved, 1):
            encoded, result = original[1:3]
            digest = pg._event_digest("t", seq, encoded, result, previous)
            db.execute(
                sql.SQL(
                    "UPDATE {} SET operation=%s,result=%s,previous_hash=%s,hash=%s "
                    "WHERE tenant=%s AND seq=%s"
                ).format(ledger.table),
                (encoded, result, previous, digest, "t", seq),
            )
            total += len(encoded.encode()) + len(result.encode()) + pg.EVENT_DIGEST_BYTES
            previous = digest
        db.execute(
            sql.SQL(
                "UPDATE {} SET last_seq=%s,last_hash=%s,total_bytes=%s WHERE tenant=%s"
            ).format(ledger.head_table), (5, previous, total, "t"),
        )
    with pytest.raises(EvidenceDenied, match="domain binding requires three adjacent"):
        ledger.historical_domain_binding("r", "t", authority=authority)
