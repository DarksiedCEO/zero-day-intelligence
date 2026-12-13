import json
import os
import selectors
import signal
import sqlite3
import stat
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest

from zero_day.ledger import (
    _SCHEMA_DDL,
    BudgetExhausted,
    Ledger,
    LedgerConflict,
    LedgerCorruption,
    Stage,
)


def register(ledger, limit=16):
    ledger.register("tenant", "mission", "a" * 64, max_steps=limit)


def test_ledger_creates_private_regular_file(tmp_path):
    path = tmp_path / "run.sqlite"
    Ledger(path)
    info = path.lstat()
    assert stat.S_ISREG(info.st_mode)
    assert info.st_nlink == 1
    assert info.st_uid == os.getuid()
    assert stat.S_IMODE(info.st_mode) == 0o600


def test_reopens_previous_sqlite_ddl_whitespace_without_migration(tmp_path):
    path = tmp_path / "previous.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        for ddl in _SCHEMA_DDL:
            db.execute(ddl.replace("\n        ", "\n                "))
    path.chmod(0o600)
    ledger = Ledger(path)
    register(ledger)
    assert ledger.history("tenant", "mission") == []


@pytest.mark.parametrize("fault", ["column", "trigger", "index"])
def test_reopen_rejects_changed_sqlite_schema_without_repair(tmp_path, fault):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger)
    saved = ledger.append("tenant", "mission", "start", Stage.STARTED, {"synthetic": True})
    with closing(sqlite3.connect(path)) as db, db:
        if fault == "column":
            db.execute("ALTER TABLE events ADD COLUMN injected TEXT")
        elif fault == "trigger":
            db.execute(
                "CREATE TRIGGER injected AFTER INSERT ON events BEGIN SELECT 1; END"
            )
        else:
            db.execute("CREATE INDEX injected ON events(stage)")
    with pytest.raises(LedgerCorruption, match="ledger schema"):
        Ledger(path)
    assert ledger.history("tenant", "mission") == [saved]
    with closing(sqlite3.connect(path)) as db:
        objects = db.execute(
            "SELECT type,name FROM sqlite_schema WHERE name='injected'"
        ).fetchall()
    if fault == "column":
        assert objects == []
    else:
        assert objects == [(fault, "injected")]


@pytest.mark.parametrize(
    "fault", ["view", "missing_fk", "missing_unique", "missing_pk", "partial"]
)
def test_counterfeit_sqlite_ledger_fails_closed(tmp_path, fault):
    path = tmp_path / "run.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE sentinel (value TEXT NOT NULL)")
        db.execute("INSERT INTO sentinel VALUES ('intact')")
        definitions = list(_SCHEMA_DDL)
        if fault == "view":
            definitions[0] = "CREATE VIEW missions AS SELECT 'x' AS tenant, 'y' AS mission"
        elif fault == "missing_fk":
            clause = "FOREIGN KEY(tenant,mission) REFERENCES missions(tenant,mission)"
            assert clause in definitions[1]
            definitions[1] = definitions[1].replace(",\n        " + clause, "")
            assert clause not in definitions[1]
        elif fault == "missing_unique":
            clause = "UNIQUE(tenant,mission,event_id)"
            assert clause in definitions[1]
            definitions[1] = definitions[1].replace(", " + clause, "")
            assert clause not in definitions[1]
        elif fault == "missing_pk":
            clause = "PRIMARY KEY(tenant,mission)"
            assert clause in definitions[0]
            definitions[0] = definitions[0].replace(", " + clause, "")
            assert clause not in definitions[0]
        elif fault == "partial":
            definitions = definitions[:1]
        for ddl in definitions:
            db.execute(ddl)
    path.chmod(0o600)
    with pytest.raises(LedgerCorruption, match="ledger schema"):
        Ledger(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT value FROM sentinel").fetchall() == [("intact",)]
        if fault == "partial":
            assert db.execute(
                "SELECT name FROM sqlite_schema WHERE name IN ('events','pending')"
            ).fetchall() == []
        if fault == "view":
            assert db.execute(
                "SELECT type FROM sqlite_schema WHERE name='missions'"
            ).fetchall() == [("view",)]


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "permissive"])
def test_ledger_rejects_unsafe_existing_file_before_ddl(tmp_path, kind):
    target = tmp_path / "target.sqlite"
    with closing(sqlite3.connect(target)) as db, db:
        db.execute("CREATE TABLE sentinel (value TEXT NOT NULL)")
        db.execute("INSERT INTO sentinel VALUES ('intact')")
    path = tmp_path / "run.sqlite"
    if kind == "symlink":
        path.symlink_to(target)
    elif kind == "hardlink":
        target.chmod(0o600)
        os.link(target, path)
    else:
        path = target
        path.chmod(0o644)
    before = target.read_bytes()
    with pytest.raises(LedgerConflict, match="private regular laboratory ledger"):
        Ledger(path)
    assert target.read_bytes() == before
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT value FROM sentinel").fetchall() == [("intact",)]
        assert db.execute("SELECT name FROM sqlite_master WHERE name='missions'").fetchall() == []


def test_ledger_reopen_rejects_replaced_unsafe_file(tmp_path):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    replacement = tmp_path / "replacement.sqlite"
    with closing(sqlite3.connect(replacement)) as db, db:
        db.execute("CREATE TABLE sentinel (value INTEGER)")
    path.unlink()
    path.symlink_to(replacement)
    before = replacement.read_bytes()
    with pytest.raises(LedgerConflict, match="private regular laboratory ledger"):
        ledger.register("tenant", "mission", "a" * 64, max_steps=1)
    assert replacement.read_bytes() == before


def test_relative_ledger_path_does_not_drift_with_cwd(tmp_path, monkeypatch):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    monkeypatch.chdir(first)
    ledger = Ledger(Path("run.sqlite"))
    assert ledger.path == first / "run.sqlite"
    monkeypatch.chdir(second)
    register(ledger)
    assert (first / "run.sqlite").is_file()
    assert not (second / "run.sqlite").exists()


def test_chain_and_idempotent_stage(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger)
    first = ledger.append("tenant", "mission", "start", Stage.STARTED, {"synthetic": True})
    assert ledger.append("tenant", "mission", "start", Stage.STARTED, {"synthetic": True}) == first
    ledger.append("tenant", "mission", "scout", Stage.SCOUTED, {"observations": 2})
    events = ledger.history("tenant", "mission")
    assert len(events) == 2
    assert events[1].previous_sha256 == events[0].sha256
    assert ledger.backend == "sqlite-laboratory"


def test_transition_and_definition_conflicts(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger)
    with pytest.raises(LedgerConflict):
        ledger.register("tenant", "mission", "b" * 64, max_steps=16)
    with pytest.raises(LedgerConflict):
        ledger.append("tenant", "mission", "scout", Stage.SCOUTED, {})
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    with pytest.raises(LedgerConflict):
        ledger.append("tenant", "mission", "start", Stage.STARTED, {"changed": True})
    with pytest.raises(LedgerConflict):
        ledger.history("other-tenant", "mission")


def test_budget_atomic_under_concurrency(tmp_path, monkeypatch):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger, limit=1)

    def append():
        return Ledger(path).append("tenant", "mission", "start", Stage.STARTED, {})

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: append(), range(8)))
    assert len({event.sha256 for event in results}) == 1
    assert len(ledger.history("tenant", "mission")) == 1
    from contextlib import contextmanager
    from types import SimpleNamespace

    original_db = ledger._db
    write_attempts = []

    @contextmanager
    def observe_exhausted_append():
        with original_db() as db:
            def execute(query, parameters=()):
                # Observe the real SQLite DML boundary, not a fallback exception class.
                if query.startswith("INSERT INTO events "):
                    write_attempts.append(query)
                    pytest.fail("exhausted mission attempted an event INSERT before denial")
                return db.execute(query, parameters)
            yield SimpleNamespace(execute=execute)

    monkeypatch.setattr(ledger, "_db", observe_exhausted_append)
    with pytest.raises(BudgetExhausted):
        ledger.append("tenant", "mission", "scout", Stage.SCOUTED, {})
    assert write_attempts == []
    assert len(ledger.history("tenant", "mission")) == 1


def test_corrupt_payload_or_truncated_chain_fails_on_reopen(tmp_path):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    with closing(sqlite3.connect(path)) as db, db:
        # Keep valid canonical JSON so only the digest guard can detect this forgery.
        forged = json.dumps({"forged": True}, sort_keys=True, separators=(",", ":"))
        db.execute("UPDATE events SET payload=?", (forged,))
    with pytest.raises(LedgerCorruption):
        Ledger(path).history("tenant", "mission")


def test_nonfinite_and_unknown_mission_rejected(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger)
    with pytest.raises(ValueError):
        ledger.append("tenant", "mission", "start", Stage.STARTED, {"value": float("nan")})
    with pytest.raises(LedgerConflict):
        ledger.append("tenant", "missing", "start", Stage.STARTED, {})


def test_mission_execution_lock_is_nonblocking_and_releases(tmp_path):
    from zero_day.ledger import MissionBusy

    ledger = Ledger(tmp_path / "run.sqlite")
    with ledger.exclusive("tenant", "mission"):
        with pytest.raises(MissionBusy):
            with Ledger(ledger.path).exclusive("tenant", "mission"):
                pytest.fail("second runner acquired an active mission")
    with ledger.exclusive("tenant", "mission"):
        pass


def test_mission_lock_refuses_permissive_directory(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    directory = tmp_path / ".genesis-locks"
    directory.mkdir()
    directory.chmod(0o777)
    with pytest.raises(LedgerConflict, match="private mission lock directory"):
        with ledger.exclusive("tenant", "mission"):
            pytest.fail("permissive lock directory was accepted")
    assert list(directory.iterdir()) == []


@pytest.mark.parametrize("kind", ["permissive", "fifo"])
def test_mission_lock_refuses_unsafe_file(tmp_path, kind):
    ledger = Ledger(tmp_path / "run.sqlite")
    with ledger.exclusive("tenant", "mission"):
        pass
    lock = next((tmp_path / ".genesis-locks").glob("*.lock"))
    if kind == "permissive":
        lock.chmod(0o666)
    else:
        lock.unlink()
        os.mkfifo(lock, 0o600)
        source = Path(__file__).resolve().parents[1] / "src"
        code = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from zero_day.ledger import Ledger, LedgerConflict
try:
    with Ledger(Path(sys.argv[2])).exclusive('tenant', 'mission'):
        raise SystemExit(2)
except LedgerConflict:
    raise SystemExit(0)
"""
        try:
            result = subprocess.run(  # noqa: S603 -- trusted local regression probe
                [sys.executable, "-I", "-c", code, str(source), str(ledger.path)],
                capture_output=True,
                text=True,
                timeout=3,
            )
        except subprocess.TimeoutExpired:
            pytest.fail("FIFO lock open blocked past the regression deadline")
        assert result.returncode == 0, result.stderr
        return
    with pytest.raises(LedgerConflict, match="private regular mission lock file"):
        with ledger.exclusive("tenant", "mission"):
            pytest.fail("unsafe lock file was accepted")


def test_capacity_is_checked_before_execution(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger, limit=1)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    with pytest.raises(BudgetExhausted):
        ledger.ensure_capacity("tenant", "mission", "scout")
    ledger.ensure_capacity("tenant", "mission", "start")


def test_sigkill_preserves_reservation_and_releases_mission_lock(tmp_path):
    path = tmp_path / "crash.sqlite"
    source = Path(__file__).resolve().parents[1] / "src"
    code = f"""
import sys,time
from pathlib import Path
sys.path.insert(0, {str(source)!r})
from zero_day.ledger import Ledger,Stage
ledger=Ledger(Path(sys.argv[1]))
with ledger.exclusive('tenant','mission'):
    ledger.register('tenant','mission','a'*64,max_steps=3)
    ledger.append('tenant','mission','start',Stage.STARTED,{{}})
    ledger.append('tenant','mission','scout',Stage.SCOUTED,{{}})
    ledger.reserve_execution('tenant','mission','synthesized',Stage.SYNTHESIZED)
    print('RESERVED',flush=True)
    time.sleep(60)
"""
    child = subprocess.Popen(  # noqa: S603 - trusted local crash-test code, no shell
        [sys.executable, "-I", "-c", code, str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert child.stdout is not None
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            assert selector.select(timeout=5), "trusted reservation helper did not start"
        assert child.stdout.readline().strip() == "RESERVED"
        os.kill(child.pid, signal.SIGKILL)
        assert child.wait(timeout=5) == -signal.SIGKILL
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
        if child.stdout:
            child.stdout.close()
        if child.stderr:
            child.stderr.close()
    recovered = Ledger(path)
    with recovered.exclusive("tenant", "mission"):
        assert recovered.has_pending("tenant", "mission")
        event = recovered.finalize_pending_failure("tenant", "mission", "abandoned_execution")
        assert event is not None and event.stage == Stage.FAILED
        assert len(recovered.history("tenant", "mission")) == 3
        assert not recovered.has_pending("tenant", "mission")


def test_preexecution_reservation_survives_reopen_and_cannot_be_retried(tmp_path):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger, limit=3)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    ledger.append("tenant", "mission", "scout", Stage.SCOUTED, {})
    ledger.reserve_execution("tenant", "mission", "synthesize", Stage.SYNTHESIZED)
    reopened = Ledger(path)
    assert reopened.has_pending("tenant", "mission")
    for _ in range(10):
        with pytest.raises(LedgerConflict):
            reopened.reserve_execution("tenant", "mission", "synthesize", Stage.SYNTHESIZED)
    assert len(reopened.history("tenant", "mission")) == 2


def test_reserved_success_consumes_one_slot_without_double_charging(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger, limit=2)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    ledger.reserve_execution("tenant", "mission", "scout", Stage.SCOUTED)
    event = ledger.append("tenant", "mission", "scout", Stage.SCOUTED, {"count": 1})
    assert not ledger.has_pending("tenant", "mission")
    assert len(ledger.history("tenant", "mission")) == 2
    assert ledger.append("tenant", "mission", "scout", Stage.SCOUTED, {"count": 1}) == event
    with pytest.raises(BudgetExhausted):
        ledger.reserve_execution("tenant", "mission", "synthesize", Stage.SYNTHESIZED)


def test_reserved_failure_terminates_within_budget_and_never_reexecutes(tmp_path):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger, limit=2)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    ledger.reserve_execution("tenant", "mission", "scout", Stage.SCOUTED)
    failure = Ledger(path).finalize_pending_failure("tenant", "mission", "abandoned_execution")
    assert failure.stage is Stage.FAILED
    assert failure.event_id == "scout"
    assert json.loads(failure.payload_json)["reason"] == "abandoned_execution"
    assert len(ledger.history("tenant", "mission")) == 2
    assert not ledger.has_pending("tenant", "mission")
    assert ledger.finalize_pending_failure("tenant", "mission", "abandoned_execution") is None
    with pytest.raises((BudgetExhausted, LedgerConflict)):
        ledger.reserve_execution("tenant", "mission", "scout", Stage.SCOUTED)


def test_concurrent_reservations_allow_only_one_pending_execution(tmp_path):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger, limit=2)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})

    def reserve(index):
        try:
            Ledger(path).reserve_execution("tenant", "mission", f"scout{index}", Stage.SCOUTED)
            return True
        except LedgerConflict:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert list(pool.map(reserve, range(8))).count(True) == 1
    assert ledger.has_pending("tenant", "mission")
    ledger.finalize_pending_failure("tenant", "mission", "failed")
    assert len(ledger.history("tenant", "mission")) == 2


def test_pending_reservation_cannot_be_skipped_or_changed(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    ledger.reserve_execution("tenant", "mission", "scout", Stage.SCOUTED)
    with pytest.raises(LedgerConflict):
        ledger.append("tenant", "mission", "different", Stage.FAILED, {})
    with pytest.raises(LedgerConflict):
        ledger.append("tenant", "mission", "scout", Stage.SYNTHESIZED, {})
    with pytest.raises(LedgerConflict):
        ledger.ensure_capacity("tenant", "mission", "scout")
    assert ledger.has_pending("tenant", "mission")
    ledger.append("tenant", "mission", "scout", Stage.UNKNOWN, {"reason": "lost"})
    assert not ledger.has_pending("tenant", "mission")


def test_reserved_operation_must_be_valid_next_stage_and_not_completed(tmp_path):
    ledger = Ledger(tmp_path / "run.sqlite")
    register(ledger)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    with pytest.raises(LedgerConflict):
        ledger.reserve_execution("tenant", "mission", "start", Stage.STARTED)
    with pytest.raises(LedgerConflict):
        ledger.reserve_execution("tenant", "mission", "skip", Stage.SYNTHESIZED)
    with pytest.raises(ValueError):
        ledger.reserve_execution("tenant", "mission", "scout", "SCOUTED")
    assert not ledger.has_pending("tenant", "mission")


def test_pending_budget_corruption_is_detected_on_reopen(tmp_path):
    path = tmp_path / "run.sqlite"
    ledger = Ledger(path)
    register(ledger, limit=2)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    ledger.reserve_execution("tenant", "mission", "scout", Stage.SCOUTED)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE missions SET max_steps=1")
    with pytest.raises(LedgerCorruption):
        Ledger(path).history("tenant", "mission")


@pytest.mark.parametrize(
    "fault",
    [
        "header_steps",
        "header_head",
        "header_hash",
        "row_count",
        "payload_size",
        "event_id",
        "stage",
        "hash",
        "sequence_type",
        "pending",
        "pending_budget",
    ],
)
def test_invalid_stored_metadata_never_requests_payloads(fault):
    from types import SimpleNamespace

    zero, digest = "0" * 64, "b" * 64
    header = ["a" * 64, 3, 1, digest]
    row = [1, "opened", "STARTED", zero, digest, 2]
    rows, pending = [row], []
    if fault == "header_steps":
        header[1] = True
    elif fault == "header_head":
        header[2] = 4
    elif fault == "header_hash":
        header[3] = "x" * 64
    elif fault == "row_count":
        rows.append(row)
    elif fault == "payload_size":
        row[-1] = 1_048_577
    elif fault == "event_id":
        row[1] = "invalid id"
    elif fault == "stage":
        row[2] = "OTHER"
    elif fault == "hash":
        row[4] = "b" * 63
    elif fault == "sequence_type":
        row[0] = True
    elif fault == "pending":
        pending = [("other", "SCOUTED"), ("again", "SCOUTED")]
    elif fault == "pending_budget":
        header[1] = 1
        pending = [("other", "SCOUTED")]

    def execute(query, params):
        if " FROM missions " in query:
            return SimpleNamespace(fetchall=lambda: [tuple(header)], fetchone=lambda: tuple(header))
        if " FROM pending " in query:
            assert "LIMIT 2" in query
            return SimpleNamespace(fetchall=lambda: pending)
        if " FROM events " in query:
            assert not fault.startswith("header"), "events queried despite invalid header"
            assert "THEN payload END" not in query and "stage,payload," not in query
            assert "LIMIT" in query
            return SimpleNamespace(fetchall=lambda: [tuple(r) for r in rows])
        pytest.fail("unexpected read")

    with pytest.raises(LedgerCorruption):
        object.__new__(Ledger)._history(SimpleNamespace(execute=execute), "tenant", "mission")


@pytest.mark.parametrize(
    "value",
    [
        b"{}",
        "x" * 1_048_577,
        "[" * (sys.getrecursionlimit() + 100) + "]" * (sys.getrecursionlimit() + 100),
    ],
    ids=["blob", "oversize", "deep"],
)
def test_sqlite_damaged_payload_reports_ledger_corruption(tmp_path, value):
    ledger = Ledger(tmp_path / "read-limits.sqlite")
    register(ledger)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    with closing(sqlite3.connect(ledger.path)) as db, db:
        db.execute("UPDATE events SET payload=?", (value,))
    with pytest.raises(LedgerCorruption):
        ledger.history("tenant", "mission")


@pytest.mark.parametrize("encoding", ["UTF-8", "UTF-16le", "UTF-16be"])
def test_existing_sqlite_encoding_round_trips_exact_limit(tmp_path, encoding):
    path = tmp_path / "existing.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        # Set the encoding before the ledger creates its first table.
        db.execute(
            {
                "UTF-8": "PRAGMA encoding='UTF-8'",
                "UTF-16le": "PRAGMA encoding='UTF-16le'",
                "UTF-16be": "PRAGMA encoding='UTF-16be'",
            }[encoding]
        )
        db.execute("CREATE TABLE keeper (n INTEGER)")
        assert db.execute("PRAGMA encoding").fetchone() == (encoding,)
    path.chmod(0o600)
    ledger = Ledger(path)
    register(ledger)
    value = {"v": "x" * (1_048_576 - len('{"v":""}'))}
    event = ledger.append("tenant", "mission", "one", Stage.STARTED, value)
    assert len(event.payload_json.encode()) == 1_048_576
    assert Ledger(path).history("tenant", "mission") == [event]


@pytest.mark.parametrize("column", ["event_id", "payload"])
def test_invalid_sqlite_text_is_reported_as_corruption(tmp_path, column):
    ledger = Ledger(tmp_path / "read-limits.sqlite")
    register(ledger)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    with closing(sqlite3.connect(ledger.path)) as db, db:
        db.execute(
            {
                "event_id": "UPDATE events SET event_id=CAST(X'FF' AS TEXT)",
                "payload": "UPDATE events SET payload=CAST(X'FF' AS TEXT)",
            }[column]
        )
    with pytest.raises(LedgerCorruption):
        ledger.history("tenant", "mission")


@pytest.mark.parametrize("change", ["size", "same_size", "identity", "missing", "null", "extra"])
def test_body_readback_must_match_every_checked_row(tmp_path, change):
    from types import SimpleNamespace

    ledger = Ledger(tmp_path / "read-limits.sqlite")
    register(ledger)
    ledger.append("tenant", "mission", "one", Stage.STARTED, {})
    with ledger._db() as db:

        def execute(query, parameters):
            if "THEN payload END" not in query:
                return db.execute(query, parameters)
            assert tuple(parameters) == (2, "tenant", "mission", 2)
            # Emulate a changed row between the two statements, including a
            # same-size valid JSON substitution, which only the chain digest finds.
            if change in {"size", "same_size", "identity"}:
                if change == "identity":
                    db.execute("UPDATE events SET event_id=?", ("other",))
                else:
                    db.execute(
                        "UPDATE events SET payload=?", ("[] " if change == "size" else "[]",)
                    )
            rows = db.execute(query, parameters).fetchall()
            if change == "size":
                assert rows[0][-1] is None
            if change == "missing":
                rows = []
            elif change == "extra":
                rows = rows + rows
            elif change == "null":
                rows = [None]
            return SimpleNamespace(fetchall=lambda: rows)

        with pytest.raises(LedgerCorruption):
            ledger._history(SimpleNamespace(execute=execute), "tenant", "mission")


@pytest.mark.parametrize(
    ("table", "statement", "field_index"),
    [
        ("missions", "UPDATE missions SET max_steps=zeroblob(1048577)", 1),
        ("missions", "UPDATE missions SET last_seq=1.5", 2),
        ("missions", "UPDATE missions SET definition=hex(zeroblob(524289))", 0),
        ("events", "UPDATE events SET event_id=hex(zeroblob(524289))", 1),
        ("pending", "UPDATE pending SET event_id=hex(zeroblob(524289))", 0),
    ],
)
def test_sqlite_bounds_damaged_scalars_in_database(tmp_path, table, statement, field_index):
    from types import SimpleNamespace

    ledger = Ledger(tmp_path / "scalar.sqlite")
    register(ledger)
    ledger.append("tenant", "mission", "start", Stage.STARTED, {})
    ledger.reserve_execution("tenant", "mission", "next", Stage.SCOUTED)
    with ledger._db() as db:
        db.execute(statement)
        checked = []

        def execute(query, parameters):
            assert "THEN payload END" not in query
            rows = db.execute(query, parameters).fetchall()
            if f" FROM {table} " in query:
                assert rows[0][field_index] is None
                checked.append(table)
            return SimpleNamespace(fetchall=lambda: rows)

        with pytest.raises(LedgerCorruption):
            ledger._history(SimpleNamespace(execute=execute), "tenant", "mission")
        assert checked == [table]


def test_older_sqlite_length_projection_preserves_byte_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite3, "sqlite_version_info", (3, 42, 0))
    ledger = Ledger(tmp_path / "older-length.sqlite")
    register(ledger)
    event = ledger.append("tenant", "mission", "start", Stage.STARTED, {"message": "é"})
    assert ledger.history("tenant", "mission") == [event]
    with closing(sqlite3.connect(ledger.path)) as db, db:
        db.execute("UPDATE events SET payload=?", ("é" * 524_289,))
    with pytest.raises(LedgerCorruption, match="invalid event metadata"):
        ledger.history("tenant", "mission")
