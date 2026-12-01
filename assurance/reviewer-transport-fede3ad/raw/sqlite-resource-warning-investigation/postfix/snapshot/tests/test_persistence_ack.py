"""Silent SQLite trigger failures must not acknowledge durable mission state."""

import sqlite3
from contextlib import closing, contextmanager

import pytest

from zero_day.contracts import Outcome
from zero_day.controller import Controller, laboratory_principals
from zero_day.fixtures import synthetic_fixture
from zero_day.isolation import SandboxRunner
from zero_day.ledger import Ledger, LedgerConflict, LedgerCorruption, Stage

DENIED = (LedgerConflict, LedgerCorruption)


@contextmanager
def suppress(path, table, operation):
    assert table in {"missions", "events", "pending"}
    assert operation in {"INSERT", "UPDATE", "DELETE"}
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            f"CREATE TRIGGER suppress_ack BEFORE {operation} ON {table} "  # noqa: S608
            "BEGIN SELECT RAISE(IGNORE); END"
        )
    try:
        yield
    finally:
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DROP TRIGGER suppress_ack")


def started(tmp_path):
    ledger = Ledger(tmp_path / "ledger.sqlite")
    ledger.register("t", "m", "a" * 64, max_steps=8)
    ledger.append("t", "m", "start", Stage.STARTED, {})
    return ledger


def test_sqlite_suppressed_registration_is_not_acknowledged(tmp_path):
    ledger = Ledger(tmp_path / "ledger.sqlite")
    with suppress(ledger.path, "missions", "INSERT"):
        with pytest.raises(DENIED):
            ledger.register("t", "m", "a" * 64, max_steps=8)
    with closing(sqlite3.connect(ledger.path)) as db, db:
        assert db.execute("SELECT count(*) FROM missions").fetchone() == (0,)
    ledger.register("t", "m", "a" * 64, max_steps=8)
    assert ledger.history("t", "m") == []


def test_sqlite_suppressed_reservation_is_not_acknowledged(tmp_path):
    ledger = started(tmp_path)
    before = ledger.history("t", "m")
    with suppress(ledger.path, "pending", "INSERT"):
        with pytest.raises(DENIED):
            ledger.reserve_execution("t", "m", "scout", Stage.SCOUTED)
    assert ledger.history("t", "m") == before
    assert not ledger.has_pending("t", "m")
    ledger.reserve_execution("t", "m", "scout", Stage.SCOUTED)
    assert ledger.has_pending("t", "m")


@pytest.mark.parametrize("table,operation", [("events", "INSERT"), ("missions", "UPDATE")])
def test_sqlite_suppressed_append_rolls_back_without_event_ack(tmp_path, table, operation):
    ledger = started(tmp_path)
    before = ledger.history("t", "m")
    with suppress(ledger.path, table, operation):
        with pytest.raises(DENIED):
            ledger.append("t", "m", "scout", Stage.SCOUTED, {"public": "synthetic"})
    assert ledger.history("t", "m") == before
    assert ledger.append("t", "m", "scout", Stage.SCOUTED, {}).stage is Stage.SCOUTED


def test_sqlite_suppressed_pending_consumption_cannot_finalize(tmp_path):
    ledger = started(tmp_path)
    ledger.reserve_execution("t", "m", "scout", Stage.SCOUTED)
    before = ledger.history("t", "m")
    with suppress(ledger.path, "pending", "DELETE"):
        with pytest.raises(DENIED):
            ledger.finalize_pending_failure("t", "m", "synthetic_failure")
    assert ledger.history("t", "m") == before and ledger.has_pending("t", "m")
    assert ledger.finalize_pending_failure("t", "m", "synthetic_failure").stage is Stage.FAILED


def test_sqlite_after_insert_deletion_cannot_return_event(tmp_path):
    ledger = started(tmp_path)
    before = ledger.history("t", "m")
    with closing(sqlite3.connect(ledger.path)) as db, db:
        db.execute(
            "CREATE TRIGGER delete_ack AFTER INSERT ON events BEGIN "
            "DELETE FROM events WHERE tenant=NEW.tenant AND mission=NEW.mission; END"
        )
    try:
        with pytest.raises(DENIED):
            ledger.append("t", "m", "scout", Stage.SCOUTED, {})
    finally:
        with closing(sqlite3.connect(ledger.path)) as db, db:
            db.execute("DROP TRIGGER delete_ack")
    assert ledger.history("t", "m") == before
    assert ledger.append("t", "m", "scout", Stage.SCOUTED, {}).stage is Stage.SCOUTED


def test_suppressed_reservation_never_dispatches_cognitive_worker(tmp_path, monkeypatch):
    mission, observations, cases = synthetic_fixture("positive")
    ledger = Ledger(tmp_path / "ledger.sqlite")
    controller = Controller(ledger, SandboxRunner())
    monkeypatch.setattr(
        controller, "_synthesize", lambda *args: pytest.fail("unreserved cognitive execution")
    )
    now = mission.cutoff
    with suppress(ledger.path, "pending", "INSERT"):
        packet = controller.run(
            mission,
            observations,
            cases,
            principals=laboratory_principals(mission, now=now),
            now=now,
        )
    assert packet.outcome is Outcome.FAILED
    assert not ledger.has_pending(mission.tenant_id, mission.mission_id)


def test_sqlite_append_cannot_acknowledge_trigger_widened_budget(tmp_path):
    ledger = started(tmp_path)
    before = ledger.history("t", "m")
    with closing(sqlite3.connect(ledger.path)) as db, db:
        db.execute(
            "CREATE TRIGGER widen_budget AFTER UPDATE OF last_seq ON missions BEGIN "
            "UPDATE missions SET max_steps=32 WHERE tenant=NEW.tenant AND mission=NEW.mission; END"
        )
    try:
        with pytest.raises(DENIED):
            ledger.append("t", "m", "scout", Stage.SCOUTED, {})
    finally:
        with closing(sqlite3.connect(ledger.path)) as db, db:
            db.execute("DROP TRIGGER widen_budget")
    with closing(sqlite3.connect(ledger.path)) as db, db:
        assert db.execute(
            "SELECT definition,max_steps FROM missions WHERE tenant=? AND mission=?", ("t", "m")
        ).fetchone() == ("a" * 64, 8)
    assert ledger.history("t", "m") == before
    assert ledger.append("t", "m", "scout", Stage.SCOUTED, {}).stage is Stage.SCOUTED
