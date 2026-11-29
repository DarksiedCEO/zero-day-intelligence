"""Native ledger read limits under the PostgreSQL laboratory profile."""

from uuid import uuid4

import pytest
from psycopg import sql

from zero_day.ledger import LedgerCorruption, Stage
from zero_day.postgres import PostgresLedger, _LedgerSQL


@pytest.fixture
def started(pg_config):
    ledger = PostgresLedger(pg_config, schema="genesis_" + uuid4().hex)
    ledger.register("t", "m", "a" * 64, max_steps=2)
    ledger.append("t", "m", "start", Stage.STARTED, {})
    return ledger


@pytest.mark.parametrize("fault", ["multibyte_size", "event_id", "header", "pending", "count"])
def test_corrupt_pg_metadata_precedes_payload_transfer(started, monkeypatch, fault):
    ledger = started
    statements = {
        "multibyte_size": ("events", "UPDATE {} SET payload=repeat(%s,524289)", ("é",)),
        "event_id": ("events", "UPDATE {} SET event_id=repeat(%s,65)", ("i",)),
        "header": ("missions", "UPDATE {} SET max_steps=%s", (33,)),
        "pending": (
            "pending",
            "INSERT INTO {} VALUES (%s,%s,%s,%s)",
            ("t", "m", "invalid id", "SCOUTED"),
        ),
        "count": ("missions", "UPDATE {} SET last_seq=0,last_hash=%s", ("0" * 64,)),
    }
    table, query, values = statements[fault]
    with ledger.config.connect() as db:
        db.execute(sql.SQL(query).format(sql.Identifier(ledger.schema, table)), values)
    original = _LedgerSQL.execute
    seen = []

    def execute(adapter, query, parameters=()):
        if " FROM events " in query:
            assert fault != "header"
            assert "octet_length(payload)" in query
            assert "THEN payload END" not in query
            assert "stage,payload," not in query
            seen.append("event_metadata")
        return original(adapter, query, parameters)

    monkeypatch.setattr(_LedgerSQL, "execute", execute)
    with pytest.raises(LedgerCorruption):
        ledger.history("t", "m")
    assert seen == ([] if fault == "header" else ["event_metadata"])


def test_pg_exact_limit_reopens_and_preserves_chain(started):
    ledger = started
    value = {"v": "x" * (1_048_576 - len('{"v":""}'))}
    event = ledger.append("t", "m", "two", Stage.SCOUTED, value)
    assert len(event.payload_json.encode()) == 1_048_576
    assert PostgresLedger(ledger.config, schema=ledger.schema).history("t", "m")[-1] == event
