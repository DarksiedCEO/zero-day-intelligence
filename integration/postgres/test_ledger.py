"""Explicit real-server profile: pg_config fixture must fail when unavailable."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from psycopg import sql

from zero_day.ledger import BudgetExhausted, LedgerConflict, LedgerCorruption, MissionBusy, Stage
from zero_day.postgres import PostgresConfig, PostgresLedger, PostgresScopeError, _ledger_shape


@pytest.fixture
def ledger(pg_config: PostgresConfig) -> PostgresLedger:
    return PostgresLedger(pg_config, schema="genesis_" + uuid4().hex)


def start(ledger: PostgresLedger, tenant: str = "t", steps: int = 4) -> None:
    ledger.register(tenant, "m", "a" * 64, max_steps=steps)
    ledger.append(tenant, "m", "start", Stage.STARTED, {})


@pytest.mark.parametrize(
    "fault",
    [
        "view", "table_grant", "column_grant", "extra_column", "many_columns",
        "default", "extra_check", "many_checks", "extra_index", "force_rls",
        "trigger", "marker_owner", "schema_owner", "schema_grant", "duplicate_row",
    ],
)
def test_reopen_rejects_counterfeit_shared_marker_without_repair(ledger, fault):
    marker = sql.Identifier(ledger.schema, "_genesis_owner")
    with ledger.config.connect() as db:
        if fault == "view":
            original = sql.Identifier(ledger.schema, "original_genesis_owner")
            db.execute(sql.SQL("ALTER TABLE {} RENAME TO original_genesis_owner").format(marker))
            db.execute(sql.SQL("CREATE VIEW {} AS SELECT owner,version FROM {}").format(
                marker, original
            ))
        elif fault == "table_grant":
            db.execute(sql.SQL("GRANT SELECT ON {} TO PUBLIC").format(marker))
        elif fault == "column_grant":
            db.execute(sql.SQL("GRANT SELECT (owner) ON {} TO PUBLIC").format(marker))
        elif fault == "extra_column":
            db.execute(sql.SQL("ALTER TABLE {} ADD COLUMN injected TEXT").format(marker))
        elif fault == "many_columns":
            for number in range(16):
                db.execute(sql.SQL("ALTER TABLE {} ADD COLUMN {} TEXT").format(
                    marker, sql.Identifier("injected_" + str(number))
                ))
        elif fault == "default":
            db.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN owner SET DEFAULT 'x'")
                       .format(marker))
        elif fault == "extra_check":
            db.execute(sql.SQL("ALTER TABLE {} ADD CONSTRAINT injected CHECK(length(owner)>0)")
                       .format(marker))
        elif fault == "many_checks":
            for number in range(16):
                db.execute(sql.SQL("ALTER TABLE {} ADD CONSTRAINT {} "
                                   "CHECK(length(owner)>0)").format(
                    marker, sql.Identifier("injected_" + str(number))
                ))
        elif fault == "extra_index":
            db.execute(sql.SQL("CREATE INDEX injected_marker ON {} (owner)").format(marker))
        elif fault == "force_rls":
            db.execute(sql.SQL("ALTER TABLE {} FORCE ROW LEVEL SECURITY").format(marker))
        elif fault == "trigger":
            function = sql.Identifier(ledger.schema, "injected_marker_trigger")
            db.execute(sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql "
                               "AS $$BEGIN RETURN NEW; END;$$").format(function))
            db.execute(sql.SQL("CREATE TRIGGER injected BEFORE INSERT ON {} FOR EACH ROW "
                               "EXECUTE FUNCTION {}()").format(marker, function))
        elif fault in ("marker_owner", "schema_owner"):
            role = sql.Identifier("injected_" + uuid4().hex)
            db.execute(sql.SQL("CREATE ROLE {}").format(role))
            if fault == "marker_owner":
                db.execute(sql.SQL("ALTER TABLE {} OWNER TO {}").format(marker, role))
            else:
                db.execute(sql.SQL("ALTER SCHEMA {} OWNER TO {}").format(
                    sql.Identifier(ledger.schema), role
                ))
        elif fault == "schema_grant":
            db.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO PUBLIC").format(
                sql.Identifier(ledger.schema)
            ))
        else:
            db.execute(sql.SQL("INSERT INTO {} VALUES ('zero-day-lab',1)").format(marker))
    with pytest.raises(PostgresScopeError, match="laboratory"):
        PostgresLedger(ledger.config, schema=ledger.schema)
    with ledger.config.connect() as db:
        original = (
            sql.Identifier(ledger.schema, "original_genesis_owner")
            if fault == "view" else marker
        )
        assert db.execute(sql.SQL("SELECT owner,version FROM {} LIMIT 2").format(
            original
        )).fetchone() == ("zero-day-lab", 1)


def test_counterfeit_marker_rejection_preserves_mission_rows(ledger):
    start(ledger)
    before = ledger.history("t", "m")
    with ledger.config.connect() as db:
        db.execute(sql.SQL("GRANT SELECT ON {} TO PUBLIC").format(
            sql.Identifier(ledger.schema, "_genesis_owner")
        ))
    with pytest.raises(PostgresScopeError, match="laboratory"):
        PostgresLedger(ledger.config, schema=ledger.schema)
    assert ledger.history("t", "m") == before


@pytest.mark.parametrize("name", ["missions", "events", "pending"])
@pytest.mark.parametrize(
    "fault",
    [
        "column", "many_columns", "check", "many_constraints", "index",
        "column_grant", "table_grant", "rls", "trigger", "rule", "owner", "view",
    ],
)
def test_reopen_rejects_ledger_relation_drift_without_repair(ledger, name, fault):
    table = sql.Identifier(ledger.schema, name)
    with ledger.config.connect() as db:
        if fault == "column":
            db.execute(sql.SQL("ALTER TABLE {} ADD COLUMN injected TEXT").format(table))
        elif fault == "many_columns":
            for number in range(16):
                db.execute(
                    sql.SQL("ALTER TABLE {} ADD COLUMN {} TEXT").format(
                        table, sql.Identifier("injected_" + str(number))
                    )
                )
        elif fault == "check":
            db.execute(
                sql.SQL("ALTER TABLE {} ADD CONSTRAINT injected CHECK(length(tenant)>0)")
                .format(table)
            )
        elif fault == "many_constraints":
            for number in range(16):
                db.execute(
                    sql.SQL("ALTER TABLE {} ADD CONSTRAINT {} CHECK(length(tenant)>0)")
                    .format(table, sql.Identifier("injected_" + str(number)))
                )
        elif fault == "index":
            db.execute(
                sql.SQL("CREATE INDEX {} ON {} (tenant)").format(
                    sql.Identifier("injected_" + name), table
                )
            )
        elif fault == "column_grant":
            db.execute(sql.SQL("GRANT SELECT (tenant) ON {} TO PUBLIC").format(table))
        elif fault == "table_grant":
            db.execute(sql.SQL("GRANT SELECT ON {} TO PUBLIC").format(table))
        elif fault == "rls":
            db.execute(sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY").format(table))
        elif fault == "trigger":
            function = sql.Identifier(ledger.schema, "injected_trigger")
            db.execute(
                sql.SQL(
                    "CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql "
                    "AS $$BEGIN RETURN NEW; END;$$"
                ).format(function)
            )
            db.execute(
                sql.SQL("CREATE TRIGGER injected BEFORE INSERT ON {} FOR EACH ROW "
                        "EXECUTE FUNCTION {}()").format(table, function)
            )
        elif fault == "rule":
            db.execute(
                sql.SQL("CREATE RULE injected AS ON INSERT TO {} DO INSTEAD NOTHING")
                .format(table)
            )
        elif fault == "owner":
            role = sql.Identifier("injected_" + uuid4().hex)
            db.execute(sql.SQL("CREATE ROLE {}").format(role))
            db.execute(sql.SQL("ALTER TABLE {} OWNER TO {}").format(table, role))
        else:
            original = sql.Identifier(ledger.schema, "original_" + name)
            db.execute(
                sql.SQL("ALTER TABLE {} RENAME TO {}").format(
                    table, sql.Identifier("original_" + name)
                )
            )
            db.execute(sql.SQL("CREATE VIEW {} AS SELECT * FROM {}").format(table, original))
    with pytest.raises(LedgerCorruption, match="ledger"):
        PostgresLedger(ledger.config, schema=ledger.schema)
    with ledger.config.connect() as db:
        row = db.execute(
            "SELECT c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname=%s AND c.relname=%s", (ledger.schema, name)
        ).fetchone()
        assert row is not None and row[0] == ("v" if fault == "view" else "r")


@pytest.mark.parametrize("name", ["events", "pending"])
@pytest.mark.parametrize(
    "fault",
    [
        "wrong_target", "wrong_keys", "cascade", "match_full", "deferred",
        "not_valid", "disabled_trigger",
    ],
)
def test_reopen_rejects_foreign_key_drift(ledger, name, fault):
    table = sql.Identifier(ledger.schema, name)
    with ledger.config.connect() as db:
        if fault == "disabled_trigger":
            db.execute(sql.SQL("ALTER TABLE {} DISABLE TRIGGER ALL").format(table))
        else:
            row = db.execute(
                "SELECT conname FROM pg_constraint WHERE conrelid=%s::regclass "
                "AND contype='f'",
                (ledger.schema + "." + name,),
            ).fetchone()
            assert row is not None
            db.execute(
                sql.SQL("ALTER TABLE {} DROP CONSTRAINT {}").format(
                    table, sql.Identifier(row[0])
                )
            )
            if fault == "wrong_target":
                target = sql.Identifier(ledger.schema, "other_missions")
                db.execute(
                    sql.SQL("CREATE TABLE {} (tenant TEXT, mission TEXT, "
                            "PRIMARY KEY(tenant,mission))").format(target)
                )
            else:
                target = sql.Identifier(ledger.schema, "missions")
            keys = sql.SQL("mission,tenant") if fault == "wrong_keys" else sql.SQL("tenant,mission")
            option = {
                "cascade": "ON DELETE CASCADE",
                "match_full": "MATCH FULL",
                "deferred": "DEFERRABLE INITIALLY DEFERRED",
                "not_valid": "NOT VALID",
            }.get(fault, "")
            db.execute(
                sql.SQL("ALTER TABLE {} ADD CONSTRAINT injected_fk "
                        "FOREIGN KEY({}) REFERENCES {}(tenant,mission) {}")
                .format(table, keys, target, sql.SQL(option))
            )
    with pytest.raises(LedgerCorruption, match="ledger"):
        PostgresLedger(ledger.config, schema=ledger.schema)


@pytest.mark.parametrize(
    "name,kind",
    [
        ("missions", "p"), ("events", "p"), ("events", "u"), ("events", "f"),
        ("pending", "p"), ("pending", "u"), ("pending", "f"),
    ],
)
def test_reopen_rejects_missing_ledger_constraint(ledger, name, kind):
    with ledger.config.connect() as db:
        row = db.execute(
            "SELECT conname FROM pg_constraint WHERE conrelid=%s::regclass "
            "AND contype=%s", (ledger.schema + "." + name, kind)
        ).fetchone()
        assert row is not None
        db.execute(
            sql.SQL("ALTER TABLE {} DROP CONSTRAINT {} {}").format(
                sql.Identifier(ledger.schema, name),
                sql.Identifier(row[0]),
                sql.SQL("CASCADE") if name == "missions" else sql.SQL(""),
            )
        )
    with pytest.raises(LedgerCorruption, match="ledger"):
        PostgresLedger(ledger.config, schema=ledger.schema)


def test_ledger_schema_drift_preserves_existing_rows(ledger):
    start(ledger)
    before = ledger.history("t", "m")
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL("ALTER TABLE {} ADD COLUMN injected TEXT").format(
                sql.Identifier(ledger.schema, "events")
            )
        )
    with pytest.raises(LedgerCorruption, match="unexpected ledger table shape"):
        PostgresLedger(ledger.config, schema=ledger.schema)
    assert ledger.history("t", "m") == before


@pytest.mark.parametrize("fault", ["default", "check", "index_expression", "index_predicate"])
def test_oversized_ledger_expression_rejected_without_rendering_or_repair(ledger, fault):
    start(ledger)
    before = ledger.history("t", "m")
    value = "".join(hashlib.sha256(str(i).encode()).hexdigest() for i in range(400))
    missions = sql.Identifier(ledger.schema, "missions")
    events = sql.Identifier(ledger.schema, "events")
    with ledger.config.connect() as db:
        if fault == "default":
            db.execute(
                sql.SQL("ALTER TABLE {} ALTER COLUMN last_seq SET DEFAULT length({})")
                .format(missions, sql.Literal(value))
            )
            relation = ledger.schema + ".missions"
            size = db.execute(
                "SELECT pg_column_size(d.adbin) FROM pg_attrdef d "
                "JOIN pg_attribute a ON (a.attrelid,a.attnum)=(d.adrelid,d.adnum) "
                "WHERE d.adrelid=to_regclass(%s) AND a.attname='last_seq'",
                (relation,),
            ).fetchone()
            assert size is not None and size[0] > 8192
            oid = db.execute("SELECT to_regclass(%s)::oid", (relation,)).fetchone()[0]
            shape = _ledger_shape(db, oid, oid)
            assert next(row for row in shape[0] if row[1] == "last_seq")[7] is None
        else:
            relation = ledger.schema + ".events"
            if fault == "check":
                db.execute(
                    sql.SQL("ALTER TABLE {} ADD CONSTRAINT oversized "
                            "CHECK(length(tenant || {})>0)")
                    .format(events, sql.Literal(value))
                )
                catalog = "pg_constraint"
                column = "conbin"
                predicate = "conname='oversized'"
            elif fault == "index_expression":
                db.execute(
                    sql.SQL("CREATE INDEX oversized ON {} ((length(stage || {})))")
                    .format(events, sql.Literal(value))
                )
                catalog = "pg_index"
                column = "indexprs"
                predicate = "indexrelid=to_regclass(%s)"
            else:
                db.execute(
                    sql.SQL("CREATE INDEX oversized ON {} (stage) "
                            "WHERE length(stage || {})>0")
                    .format(events, sql.Literal(value))
                )
                catalog = "pg_index"
                column = "indpred"
                predicate = "indexrelid=to_regclass(%s)"
            if fault == "check":
                size = db.execute(
                    "SELECT pg_column_size(conbin) FROM pg_constraint "
                    "WHERE conrelid=to_regclass(%s) AND conname='oversized'",
                    (relation,),
                ).fetchone()
            else:
                size = db.execute(
                    sql.SQL("SELECT pg_column_size({}) FROM {} WHERE {}")
                    .format(sql.Identifier(column), sql.Identifier(catalog), sql.SQL(predicate)),
                    (ledger.schema + ".oversized",),
                ).fetchone()
            assert size is not None and size[0] > 8192
            oid = db.execute("SELECT to_regclass(%s)::oid", (relation,)).fetchone()[0]
            mission_oid = db.execute(
                "SELECT to_regclass(%s)::oid", (ledger.schema + ".missions",)
            ).fetchone()[0]
            shape = _ledger_shape(db, oid, mission_oid)
            if fault == "check":
                assert next(row for row in shape[1] if row[0] == "c")[2] is None
            else:
                field = 14 if fault == "index_expression" else 15
                assert next(row for row in shape[2] if row[2] is False)[field] is None
    with pytest.raises(LedgerCorruption, match="ledger"):
        PostgresLedger(ledger.config, schema=ledger.schema)
    assert ledger.history("t", "m") == before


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
