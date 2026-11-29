"""Explicit real-server profile: pg_config fixture must fail when unavailable."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from psycopg import sql

from zero_day.ledger import BudgetExhausted, LedgerConflict, LedgerCorruption, MissionBusy, Stage
from zero_day.postgres import PostgresConfig, PostgresLedger, PostgresScopeError


@pytest.fixture
def ledger(pg_config: PostgresConfig) -> PostgresLedger:
    return PostgresLedger(pg_config, schema="genesis_" + uuid4().hex)


def start(ledger: PostgresLedger, tenant: str = "t", steps: int = 4) -> None:
    ledger.register(tenant, "m", "a" * 64, max_steps=steps)
    ledger.append(tenant, "m", "start", Stage.STARTED, {})


def test_roundtrip_idempotency_and_tenant(ledger: PostgresLedger) -> None:
    start(ledger)
    start(ledger, "other")
    event = ledger.append("t", "m", "scout", Stage.SCOUTED, {"n": 1})
    assert ledger.append("t", "m", "scout", Stage.SCOUTED, {"n": 1}) == event
    assert len(ledger.history("other", "m")) == 1
    with pytest.raises(LedgerConflict):
        ledger.append("t", "m", "scout", Stage.SCOUTED, {"n": 2})
    assert len(ledger.history("t", "m")) == 2


def test_pending_failure_charges_once_and_terminates(ledger: PostgresLedger) -> None:
    start(ledger, steps=2)
    ledger.reserve_execution("t", "m", "work", Stage.SCOUTED)
    with pytest.raises(LedgerConflict):
        ledger.reserve_execution("t", "m", "work", Stage.SCOUTED)
    failed = ledger.finalize_pending_failure("t", "m", "abandoned")
    assert failed is not None and failed.stage == Stage.FAILED
    assert not ledger.has_pending("t", "m")
    assert ledger.finalize_pending_failure("t", "m", "abandoned") is None
    with pytest.raises(BudgetExhausted):
        ledger.append("t", "m", "extra", Stage.UNKNOWN, {})


def test_concurrent_reservations_have_one_winner(ledger: PostgresLedger) -> None:
    start(ledger, steps=2)

    def reserve(number: int) -> bool:
        try:
            ledger.reserve_execution("t", "m", f"work{number}", Stage.SCOUTED)
            return True
        except LedgerConflict:
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(reserve, range(4))) == 1
    assert ledger.has_pending("t", "m")


def test_concurrent_registration_and_duplicates(ledger: PostgresLedger) -> None:
    def register(_: int) -> None:
        start(ledger)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(register, range(4)))
    assert len(ledger.history("t", "m")) == 1


def test_exclusive_is_nonblocking_and_released(ledger: PostgresLedger) -> None:
    with ledger.exclusive("t", "m"):
        with pytest.raises(MissionBusy), ledger.exclusive("t", "m"):
            pass
        with ledger.exclusive("other", "m"):
            pass
    with ledger.exclusive("t", "m"):
        pass


def test_corruption_rejects_and_failed_append_rolls_back(ledger: PostgresLedger) -> None:
    start(ledger)
    with pytest.raises(LedgerConflict):
        ledger.append("t", "m", "invalid", Stage.ARBITRATED, {})
    assert len(ledger.history("t", "m")) == 1
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET payload=%s").format(sql.Identifier(ledger.schema, "events")),
            ('{"tampered":true}',),
        )
    with pytest.raises(LedgerCorruption):
        ledger.history("t", "m")
    with pytest.raises(LedgerCorruption):
        ledger.append("t", "m", "scout", Stage.SCOUTED, {})


def test_foreign_schema_rejected_without_mutation(pg_config: PostgresConfig) -> None:
    schema = "genesis_" + uuid4().hex
    with pg_config.connect() as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    with pytest.raises(PostgresScopeError):
        PostgresLedger(pg_config, schema=schema)
    with pg_config.connect() as db:
        assert db.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema=%s", (schema,)
        ).fetchone() == (0,)


def test_readonly_server_cannot_report_schema_success(
    pg_config: PostgresConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from zero_day.postgres import PostgresUnavailable

    schema = "genesis_" + uuid4().hex
    original = PostgresConfig.connect

    def readonly(settings: PostgresConfig):
        db = original(settings)
        db.execute("SET default_transaction_read_only=on")
        db.commit()
        return db

    monkeypatch.setattr(PostgresConfig, "connect", readonly)
    with pytest.raises(PostgresUnavailable):
        PostgresLedger(pg_config, schema=schema)
    with original(pg_config) as db:
        assert (
            db.execute("SELECT 1 FROM pg_namespace WHERE nspname=%s", (schema,)).fetchone() is None
        )


def test_concurrent_constructor_serializes_schema_ddl(pg_config: PostgresConfig) -> None:
    schema = "genesis_" + uuid4().hex

    def construct(_: int) -> PostgresLedger:
        return PostgresLedger(pg_config, schema=schema)

    with ThreadPoolExecutor(max_workers=4) as pool:
        ledgers = list(pool.map(construct, range(4)))
    start(ledgers[0])
    assert len(ledgers[-1].history("t", "m")) == 1


def test_wrong_lab_identity_rejected(pg_config):
    import json

    # Isolate root-marker admission from the independent socket-alias defense.
    marker = pg_config.owned_root / ".genesis-postgres-lab.json"
    original = marker.read_bytes()
    value = json.loads(original)
    value["lab_id"] = "wrong_lab_identity"
    try:
        marker.write_text(json.dumps(value))
        with pytest.raises(PostgresScopeError):
            with pg_config.connect():
                pass
    finally:
        marker.write_bytes(original)
    with pg_config.connect() as db:
        assert db.execute("SELECT 1").fetchone() == (1,)


def test_wrong_existing_schema_owner_rejected(pg_config):
    schema = "genesis_" + uuid4().hex
    with pg_config.connect() as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        db.execute(
            sql.SQL("CREATE TABLE {} (owner TEXT, version INTEGER)").format(
                sql.Identifier(schema, "_genesis_owner")
            )
        )
        db.execute(
            sql.SQL("INSERT INTO {} VALUES ('foreign-owner', 1)").format(
                sql.Identifier(schema, "_genesis_owner")
            )
        )
    with pytest.raises(PostgresScopeError):
        PostgresLedger(pg_config, schema=schema)
    with pg_config.connect() as db:
        assert db.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema=%s", (schema,)
        ).fetchone() == (1,)
