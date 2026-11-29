"""Bound import tests run only on the existing newly owned PostgreSQL fixture."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from psycopg import sql

import zero_day.postgres_evidence as pg
from zero_day.contracts import EvidenceState
from zero_day.evidence import BoundObservationReceipt, EvidenceAuthority, EvidenceDenied
from zero_day.ledger import canonical
from zero_day.source_import import SourceImportDenied, SourceImporter, SourceImportFailed

SOURCE = (
    '{"synthetic":true, "format_version":1,"statement":"naïve",'
    '"baseline_probability":0.5,"value":-0.0}'
).encode()
SHA = hashlib.sha256(SOURCE).hexdigest()
NOW = datetime(2026, 11, 29, 12, 34, 56, 789012, tzinfo=UTC)


@pytest.fixture
def owner(pg_config):
    auth = EvidenceAuthority()
    return pg.PostgresEvidenceLedger(
        pg_config, schema="genesis_" + uuid4().hex, authority=auth
    ), auth


def run(owner, tenant="t", record="r", clock=lambda: NOW):
    ledger, auth = owner
    return SourceImporter(ledger, clock=clock).import_bound_bytes(
        record, tenant, "obs", SOURCE, SHA, authority=auth
    )


def rows(ledger, tenant="t"):
    with ledger.config.connect() as db:
        return db.execute(
            sql.SQL(
                "SELECT seq,operation,result,previous_hash,hash FROM {} "
                "WHERE tenant=%s ORDER BY seq"
            ).format(ledger.table),
            (tenant,),
        ).fetchall()


def test_new_and_old_wire_history_reopen(pg_config, owner):
    ledger, auth = owner
    legacy = pg.PostgresEvidenceLedger(pg_config, schema="genesis_" + uuid4().hex, authority=auth)
    old = SourceImporter(legacy, clock=lambda: NOW).import_bytes(
        "r", "t", "obs", SOURCE, SHA, authority=auth
    )
    before = rows(legacy)
    receipt = run(owner, clock=lambda: NOW.astimezone(timezone(timedelta(hours=-8))))
    assert type(receipt) is BoundObservationReceipt
    assert receipt.observation_sha256 == old.observation_sha256
    assert receipt.imported_at == receipt.observation.observed_at == NOW
    assert receipt.span.quote.encode() == SOURCE and receipt.span.end == len(SOURCE)
    events = rows(ledger)
    assert events[:3] == before and len(events) == 4
    operation, binding = (json.loads(v) for v in events[3][1:3])
    assert operation["version"] == 2 and operation["operation"] == "bind_synthetic_observation"
    assert operation["imported_at"] == "2026-11-29T12:34:56.789012Z"
    assert binding["observation_sha256"] == receipt.observation_sha256
    assert "observation" not in binding and "statement" not in operation
    new_auth = EvidenceAuthority()
    reopened = pg.PostgresEvidenceLedger(pg_config, schema=ledger.schema, authority=new_auth)
    assert reopened.historical_binding("r", "t", authority=new_auth) == receipt
    assert reopened.verify_current_binding("t", receipt, authority=new_auth) == receipt
    with pytest.raises(EvidenceDenied):
        reopened.historical_binding("r", "t", authority=auth)
    with pytest.raises(EvidenceDenied):
        legacy.historical_binding("r", "t", authority=auth)
    with pytest.raises(SourceImportFailed):
        run((legacy, auth))
    assert rows(legacy) == before


@pytest.mark.parametrize(
    "state",
    [
        EvidenceState.CONTESTED,
        EvidenceState.RETRACTED,
        EvidenceState.REJECTED,
        EvidenceState.UNKNOWN,
    ],
)
def test_disposition_denies_current_but_retains_history(owner, state):
    ledger, auth = owner
    original = run(owner)
    ledger.transition("r", "t", state, authority=auth)
    assert ledger.historical_binding("r", "t", authority=auth) == original
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_binding("t", original, authority=auth)
    with pytest.raises(SourceImportFailed):
        run(owner)
    assert len(rows(ledger)) == 5


def test_tenant_and_payload_identity(owner):
    ledger, auth = owner
    a, b = run(owner), run(owner, tenant="other")
    assert a.observation_sha256 == b.observation_sha256
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_binding("other", a, authority=auth)
    changed = a.observation.model_copy(update={"value": 0.0})
    altered = a.model_copy(
        update={
            "observation": changed,
            "observation_sha256": hashlib.sha256(
                canonical(changed.model_dump(mode="json")).encode()
            ).hexdigest(),
        }
    )
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_binding("t", altered, authority=auth)
    altered = a.model_copy(update={"imported_at": NOW - timedelta(microseconds=1)})
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_binding("t", altered, authority=auth)


def test_retained_authority_before_any_clock_or_io(owner, monkeypatch):
    ledger, auth = owner
    bound = run(owner)

    def forbidden(*args, **kwargs):
        pytest.fail("wrong authority reached clock or database")

    monkeypatch.setattr(ledger.config.__class__, "connect", forbidden)
    with pytest.raises(EvidenceDenied):
        run((ledger, EvidenceAuthority()), clock=forbidden)
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_binding("t", bound, authority=EvidenceAuthority())
    with pytest.raises(EvidenceDenied):
        ledger.historical_binding("r", "t", authority=EvidenceAuthority())


def test_bad_and_backwards_clock_never_changes_journal(owner):
    ledger, auth = owner
    times = iter([NOW, NOW - timedelta(microseconds=1), datetime(2026, 1, 1)])
    importer = SourceImporter(ledger, clock=lambda: next(times))
    importer.import_bound_bytes("first", "t", "obs", SOURCE, SHA, authority=auth)
    for record_id in ("past", "naive", "absent"):
        with pytest.raises(SourceImportDenied):
            importer.import_bound_bytes(record_id, "t", "obs", SOURCE, SHA, authority=auth)
    assert len(rows(ledger)) == 4


@pytest.mark.parametrize("slots", [0, 1, 2, 3, 4])
def test_capacity_rolls_back_every_incomplete_prefix(owner, monkeypatch, slots):
    ledger, auth = owner
    ledger.add_raw("existing", "t", b"existing", authority=auth)
    original = rows(ledger)
    with monkeypatch.context() as patch:
        patch.setattr(pg, "MAX_EVENTS", slots + 1)
        if slots == 4:
            run(owner)
        else:
            with pytest.raises(SourceImportFailed):
                run(owner)
    if slots == 4:
        assert len(rows(ledger)) == 5
    else:
        assert rows(ledger) == original
        assert ledger.get("existing", "t").version == 1
        with pytest.raises(EvidenceDenied):
            ledger.get("r", "t")


def test_lost_commit_response_recovered_without_duplicate_write(owner, monkeypatch):
    ledger, auth = owner
    original = ledger._import_bound_source

    def lost(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("simulated lost response after actual commit")

    with monkeypatch.context() as patch:
        patch.setattr(ledger, "_import_bound_source", lost)
        with pytest.raises(SourceImportFailed):
            run(owner)
    recovered = ledger.historical_binding("r", "t", authority=auth)
    assert recovered.imported_at == NOW
    with pytest.raises(SourceImportFailed):
        run(owner, clock=lambda: NOW + timedelta(days=1))
    assert rows(ledger)[-1][0] == 4
    assert ledger.historical_binding("r", "t", authority=auth) == recovered


def test_concurrent_duplicate_fresh_import_has_one_complete_history(owner):
    def attempt(_):
        try:
            return run(owner)
        except SourceImportFailed:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))
    assert sum(r is not None for r in results) == 1
    assert len(rows(owner[0])) == 4


def test_inconsistent_persisted_binding_is_rolled_back(owner, monkeypatch):
    ledger, auth = owner
    load = ledger._load
    calls = 0

    def unconfirmed(db, tenant):
        nonlocal calls
        replayed, seq, head, size = load(db, tenant)
        calls += 1
        if calls == 2:
            historical = replayed.historical_binding

            def mismatched(*args, **kwargs):
                return historical(*args, **kwargs).model_copy(
                    update={"observation_sha256": "0" * 64}
                )

            monkeypatch.setattr(replayed, "historical_binding", mismatched)
        return replayed, seq, head, size

    with monkeypatch.context() as patch:
        patch.setattr(ledger, "_load", unconfirmed)
        with pytest.raises(SourceImportFailed):
            run(owner)
    assert rows(ledger) == []
    with pytest.raises(EvidenceDenied):
        ledger.get("r", "t")


def test_damaged_binding_result_refuses_both_reads(owner):
    ledger, auth = owner
    receipt = run(owner)
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET result=%s WHERE tenant=%s AND seq=4").format(ledger.table),
            ("{}", "t"),
        )
    with pytest.raises(EvidenceDenied):
        ledger.historical_binding("r", "t", authority=auth)
    with pytest.raises(EvidenceDenied):
        ledger.verify_current_binding("t", receipt, authority=auth)


def test_final_ack_mismatch_yields_no_success_receipt_with_committed_history(owner, monkeypatch):
    ledger, auth = owner
    original = ledger._import_bound_source

    def mislabeled(*args, **kwargs):
        actual = original(*args, **kwargs)
        return actual.model_copy(update={"tenant_id": "different"})

    monkeypatch.setattr(ledger, "_import_bound_source", mislabeled)
    with pytest.raises(SourceImportFailed):
        run(owner)
    assert ledger.historical_binding("r", "t", authority=auth).tenant_id == "t"
    assert len(rows(ledger)) == 4


def test_cumulative_byte_failure_preserves_preexisting_legacy_history(owner, monkeypatch):
    ledger, auth = owner
    legacy = SourceImporter(ledger, clock=lambda: NOW)
    legacy.import_bytes("existing", "t", "obs", SOURCE, SHA, authority=auth)
    old = rows(ledger)
    legacy_size = sum(len(col.encode()) for row in old for col in row[1:])
    with monkeypatch.context() as patch:
        # Four new rows cannot fit into the budget for only three equivalent legacy rows.
        patch.setattr(pg, "MAX_JOURNAL_BYTES", 2 * legacy_size)
        with pytest.raises(SourceImportFailed):
            run(owner)
    assert rows(ledger) == old
    assert ledger.get("existing", "t").version == 3


@pytest.mark.parametrize("fault", ["imported_at", "observed_at", "binding_format"])
def test_corrupted_ack_after_real_commit_has_no_successful_receipt(owner, monkeypatch, fault):
    ledger, auth = owner
    original = ledger._import_bound_source

    def corrupted(*args, **kwargs):
        good = original(*args, **kwargs)
        if fault == "observed_at":
            return good.model_copy(update={
                "observation": good.observation.model_copy(update={
                    "observed_at": "2026-11-29T12:34:56.789012Z",
                }),
            })
        value = "2026-11-29T12:34:56.789012Z" if fault == "imported_at" else True
        return good.model_copy(update={fault: value})

    monkeypatch.setattr(ledger, "_import_bound_source", corrupted)
    with pytest.raises(SourceImportFailed):
        run(owner)
    assert len(rows(ledger)) == 4
    retained = ledger.historical_binding("r", "t", authority=auth)
    assert ledger.verify_current_binding("t", retained, authority=auth) == retained


def test_self_consistent_interleaved_prefix_denies_semantic_binding(owner):
    ledger, auth = owner
    run(owner)
    ledger.add_raw("other", "t", b"other public source", authority=auth)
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
    with pytest.raises(EvidenceDenied, match="adjacent fresh source events"):
        ledger.historical_binding("r", "t", authority=auth)
