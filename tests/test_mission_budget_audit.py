"""The independent budget reader consumes only quiescent public synthetic captures."""

import builtins
import hashlib
import importlib
import json
import os
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path.cwd() / "tools"))
PIN = {"commit": "2cf726f16d3fdfd261cf382f48f720b6496fb1a2",
       "tree": "23e149c6854f37ab9f0bb75ee88e0ed0fb2cca6f",
       "blob": "9e12e2e7fdf741bc5d4491b87ccd21e5209ed5cf",
       "sha256": "ac066528b07552bda88f391fef65f331a8601bb72cef3e291941e6860a2dee25"}
NOW = datetime(2026, 1, 1, tzinfo=UTC)


def api():
    try:
        return importlib.import_module("audit_mission_budget_lab")
    except ModuleNotFoundError as exc:
        if exc.name != "audit_mission_budget_lab":
            raise
        pytest.fail("independent budget snapshot auditor is missing")


def wire(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def owned(path, *, initialize=False, tenant="public", mission="selected", now=NOW):
    p = importlib.import_module("mission_budget_lab")
    scope = p.Scope(mode="OFFLINE_SIMULATION", ledger_id="lab", tenant_id=tenant,
                    mission_id=mission, definition_sha256="a" * 64)
    g = {r: p.Grant(scope=scope, role=r, expires_at=now + timedelta(hours=1)) for r in p.Role}
    b = p.BudgetLedger(path, scope, tuple(g.values()), clock=lambda: now)
    if initialize:
        b.initialize(g[p.Role.CONFIGURE])
    b.configure(g[p.Role.CONFIGURE], "micro", 500_000)
    return b, scope, g, p


def request(p, key, maximum):
    return p.Request(operation_key=key, request_sha256="b" * 64, maximum_micro_usd=maximum,
                     tariff_id="synthetic-v1", adapter_id="counter-v1")


def capture(path, scope):
    with closing(sqlite3.connect(path)) as db:
        generation = db.execute("SELECT generation FROM budget_store").fetchone()[0]
    blob = path.read_bytes()
    return {"format_version": 1, "capture_id": "synthetic-run", "mode": "QUIESCENT_SINGLE_FILE",
            "scope": scope.model_dump(), "store_generation": generation,
            "snapshot_bytes": len(blob), "snapshot_sha256": hashlib.sha256(blob).hexdigest(),
            "producer": PIN}


def fixture(path):
    b, s, g, p = owned(path, initialize=True)
    expense = request(p, "settled", 400_000)
    b.reserve(g[p.Role.WORK], expense)
    b.claim(g[p.Role.WORK], expense)
    b.settle(g[p.Role.RECONCILE], expense,
             p.Cost(actual_micro_usd=120_000, record_id="synthetic-bill", evidence_sha256="c"*64))
    released = request(p, "released", 10_000)
    b.reserve(g[p.Role.WORK], released)
    b.release(g[p.Role.WORK], released)
    outstanding = request(p, "unknown", 20_000)
    b.reserve(g[p.Role.WORK], outstanding)
    b.claim(g[p.Role.WORK], outstanding)
    b.reserve(g[p.Role.WORK], request(p, "pending", 15_000))
    return s


def test_subsecond_reversal_is_rejected(tmp_path):
    path = tmp_path / "budget.sqlite"
    scope = fixture(path)
    update_event(path, 1, lambda event: dict(event, at="2026-01-01T00:00:00.000001Z"))
    with pytest.raises(api().AuditRejected, match="decreasing time"):
        api().audit_snapshot(path, wire(capture(path, scope)))


def test_history_digest_matches_independent_version_one_vector(tmp_path):
    path = tmp_path / "budget.sqlite"
    _, scope, *_ = owned(path, initialize=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE budget_store SET generation=?", ("0" * 64,))
    update_event(path, 1, lambda event: dict(event, write_id="1" * 64))
    manifest = wire(capture(path, scope))
    auditor = api()
    snapshot = auditor.audit_snapshot(path, manifest)
    mission = auditor.verify_export(snapshot.export_wire, manifest)
    assert mission.history_sha256 == (
        "1c99a007ceed1d59e956652f9a5537b4c3191dd823d34a33356d06db1f7aab69"
    )


def test_absent_selected_mission_is_invalid_capture(tmp_path):
    path = tmp_path / "budget.sqlite"
    record = capture(path, fixture(path))
    record["scope"]["mission_id"] = "missing"
    auditor = api()
    with pytest.raises(auditor.AuditRejected) as denied:
        auditor.audit_snapshot(path, wire(record))
    assert type(denied.value) is auditor.AuditRejected


def test_false_manifest_length_is_denied_before_reading_image(tmp_path, monkeypatch):
    path = tmp_path / "budget.sqlite"
    record = capture(path, fixture(path))
    record["snapshot_bytes"] += 1
    auditor = api()
    opens = []
    original = auditor.os.fdopen

    def observe_open(*args, **kwargs):
        opens.append(1)
        return original(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(auditor.os, "fdopen", observe_open)
        with pytest.raises(auditor.AuditRejected, match="size differs"):
            auditor.audit_snapshot(path, wire(record))
    assert opens == []


def test_golden_recompute_raw_history_and_portable_scope_without_producer(tmp_path, monkeypatch):
    path = tmp_path / "budget.sqlite"
    scope = fixture(path)
    owned(path, mission="other")
    manifest = wire(capture(path, scope))
    with closing(sqlite3.connect(path)) as db:
        original = [r[0] for r in db.execute("SELECT payload FROM budget_event WHERE mission=? "
                                              "ORDER BY seq", ("selected",))]
    actual = path.read_bytes()
    reader = builtins.__import__
    def block_producer(name, *args, **kw):
        if name == "mission_budget_lab":
            pytest.fail("auditor imported producer")
        return reader(name, *args, **kw)
    monkeypatch.setattr(builtins, "__import__", block_producer)
    with monkeypatch.context() as mp:
        mp.delitem(sys.modules, "audit_mission_budget_lab", raising=False)
        mp.setitem(sys.modules, "mission_budget_lab", None)
        m = api()
        report = m.audit_snapshot(path, manifest)
        local = m.verify_export(report.export_wire, manifest)
    assert (report.store_events, report.store_missions) == (10, 2)
    assert report.producer_execution_evidence == "UNVERIFIED"
    assert local.coverage == "SELECTED_MISSION_ONLY"
    assert (local.summary.cap, local.summary.spent, local.summary.held,
            local.summary.available) == (500_000, 120_000, 35_000, 345_000)
    assert [o.phase for o in local.summary.operations] == [
        "SETTLED", "RELEASED_UNSENT", "CLAIMED_HELD", "RESERVED"]
    assert [r["payload_ascii"].encode() for r in json.loads(report.export_wire)["rows"]] == original
    assert path.read_bytes() == actual and list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("field", ["commit", "tree", "blob", "sha256"])
def test_foreign_producer_profile_fails_before_open(tmp_path, field):
    path = tmp_path / "budget.sqlite"
    cap = capture(path, fixture(path))
    cap["producer"] = dict(PIN, **{field: "0" * len(PIN[field])})
    with pytest.raises(ValueError):
        api().audit_snapshot(tmp_path / "missing.sqlite", wire(cap))


@pytest.mark.parametrize("fault", ["length", "digest", "scope", "generation", "declared_execution",
                                   "numeric_bool", "duplicate", "noncanonical", "manifest_limit"])
def test_capture_identity_and_manifest_shape_fail_closed(tmp_path, fault):
    path = tmp_path / "budget.sqlite"
    cap = capture(path, fixture(path))
    if fault == "length":
        cap["snapshot_bytes"] += 1
    elif fault == "digest":
        cap["snapshot_sha256"] = "0"*64
    elif fault == "scope":
        cap["scope"]["mission_id"] = "missing"
    elif fault == "generation":
        cap["store_generation"] = "0"*64
    elif fault == "declared_execution":
        cap["producer_execution_evidence"] = "VERIFIED"
    elif fault == "numeric_bool":
        cap["format_version"] = True
    data = wire(cap)
    if fault == "duplicate":
        data = data.replace(b'{"capture_id":', b'{"capture_id":"other","capture_id":')
    elif fault == "noncanonical":
        data += b" "
    elif fault == "manifest_limit":
        data = b" " * 4097
    with pytest.raises(ValueError):
        api().audit_snapshot(path, data)


def update_event(path, seq, change, mission="selected"):
    with closing(sqlite3.connect(path)) as db, db:
        raw = db.execute("SELECT payload FROM budget_event WHERE seq=? AND mission=?",
                         (seq, mission)).fetchone()[0]
        new = change(json.loads(raw))
        db.execute("UPDATE budget_event SET payload=? WHERE seq=? AND mission=?",
                   (new if isinstance(new, bytes) else wire(new), seq, mission))


@pytest.mark.parametrize("fault", ["cap_below_prior_hold", "duplicate_nonce", "bad_time",
                                   "time_spelling", "decreasing", "kind", "wrong_scope", "bool",
                                   "missing_label", "ref_change", "cost_different", "physical_cost",
                                   "gap", "extra_schema", "duplicate_json", "reordered_shape"])
def test_malformed_decisions_and_inconsistent_history_rejected(tmp_path, fault):
    path = tmp_path / "budget.sqlite"
    scope = fixture(path)
    def altered(x):
        c = x["command"]
        if fault == "cap_below_prior_hold":
            c["cap"] = 380_000
        elif fault == "duplicate_nonce":
            with closing(sqlite3.connect(path)) as db:
                x["write_id"] = json.loads(db.execute("SELECT payload FROM budget_event "
                                                      "WHERE seq=1").fetchone()[0])["write_id"]
        elif fault == "bad_time":
            x["at"] = "2026-01-01"
        elif fault == "time_spelling":
            x["at"] = "2026-01-01T00:00:00+00:00"
        elif fault == "decreasing":
            x["at"] = "2025-12-31T23:59:59Z"
        elif fault == "kind":
            c["kind"] = "claim"
        elif fault == "wrong_scope":
            x["scope"]["mission_id"] = "not-selected"
        elif fault == "bool":
            c["request"]["maximum_micro_usd"] = True
        elif fault == "missing_label":
            del c["kind"]
        elif fault == "ref_change":
            c["request"]["tariff_id"] = "another-tariff"
        elif fault == "cost_different":
            c["cost"]["actual_micro_usd"] = 400_001
        elif fault == "duplicate_json":
            return wire(x).replace(b'"at":', b'"at":"2026-01-01T00:00:00Z","at":')
        elif fault == "reordered_shape":
            return b" " + wire(x)
        return x
    if fault in ("physical_cost", "gap", "extra_schema"):
        with closing(sqlite3.connect(path)) as db, db:
            if fault == "physical_cost":
                db.execute("UPDATE budget_event SET cost_id='other' WHERE seq=4")
            elif fault == "gap":
                db.execute("DELETE FROM budget_event WHERE seq=3")
            else:
                db.execute("CREATE INDEX wrong ON budget_event(seq)")
    else:
        seq = 1 if fault == "cap_below_prior_hold" else (4 if fault == "cost_different" else 2)
        update_event(path, seq, altered)
    with pytest.raises(ValueError):
        api().audit_snapshot(path, wire(capture(path, scope)))


@pytest.mark.parametrize("fault", ["summary", "dtype", "row", "order", "digest", "scope",
                                   "coverage", "extra", "empty"])
def test_portable_export_recomputes_summary_and_selected_history(tmp_path, fault):
    path = tmp_path / "budget.sqlite"
    manifest = wire(capture(path, fixture(path)))
    m = api()
    data = json.loads(m.audit_snapshot(path, manifest).export_wire)
    if fault == "summary":
        data["summary"]["spent"] -= 1
    elif fault == "dtype":
        data["summary"]["cap"] = float(data["summary"]["cap"])
    elif fault == "row":
        data["rows"][0]["payload_ascii"] += " "
    elif fault == "order":
        data["rows"].reverse()
    elif fault == "digest":
        data["history_sha256"] = "0" * 64
    elif fault == "scope":
        data["manifest"]["scope"]["tenant_id"] = "another"
    elif fault == "coverage":
        data["store_events"] = 0
    elif fault == "extra":
        data["qualification"] = "CERTIFIED"
    else:
        data["rows"] = []
    with pytest.raises(ValueError):
        m.verify_export(wire(data), manifest)


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_capture_with_side_files_never_opens_sqlite(tmp_path, suffix, monkeypatch):
    path = tmp_path / "budget.sqlite"
    manifest = wire(capture(path, fixture(path)))
    (tmp_path / (path.name + suffix)).write_bytes(b"synthetic side file")
    monkeypatch.setattr(sqlite3, "connect", lambda *args, **kw: pytest.fail("opened SQLite"))
    with pytest.raises(ValueError):
        api().audit_snapshot(path, manifest)


@pytest.mark.parametrize("alias", ["sym", "hard"])
def test_capture_aliases_deny_before_sqlite(tmp_path, alias):
    path = tmp_path / "budget.sqlite"
    manifest = wire(capture(path, fixture(path)))
    linked = tmp_path / "alias.sqlite"
    if alias == "sym":
        linked.symlink_to(path)
    else:
        os.link(path, linked)
    with pytest.raises(ValueError):
        api().audit_snapshot(linked, manifest)


def test_offset_and_microsecond_timestamps_preserve_original_lexical_form(tmp_path):
    path = tmp_path / "budget.sqlite"
    dt = datetime(2026, 11, 1, 1, 2, 3, 1200, tzinfo=timezone(-timedelta(hours=3, minutes=30)))
    _, scope, *_ = owned(path, initialize=True, now=dt)
    manifest = wire(capture(path, scope))
    result = api().audit_snapshot(path, manifest)
    row = json.loads(json.loads(result.export_wire)["rows"][0]["payload_ascii"])
    assert row["at"] == "2026-11-01T01:02:03.001200-03:30"


def test_earlier_format_compatible_producer_is_not_the_audit_profile(tmp_path):
    path = tmp_path / "budget.sqlite"
    cap = capture(path, fixture(path))
    cap["producer"] = {"commit": "403a149816767488821fbbd0d61fc39cd685ddbf",
                       "tree": "9bcbc15f0da0f5e8644e044ead609cc71354cfab",
                       "blob": "60fcd758eb93a549630a4f2aa13acf17d3bc5e9f",
                       "sha256": "f6b31ca0dedc1358fa08c144c15bd8c558c27b281e0e1dfb2c4b649ea5d3933a"}
    with pytest.raises(ValueError):
        api().audit_snapshot(path, wire(cap))


def test_single_mission_portable_export_cannot_claim_extra_store_rows(tmp_path):
    path = tmp_path / "budget.sqlite"
    manifest = wire(capture(path, fixture(path)))
    m = api()
    value = json.loads(m.audit_snapshot(path, manifest).export_wire)
    value["store_events"] += 1
    with pytest.raises(ValueError):
        m.verify_export(wire(value), manifest)


def test_no_file_sqlite_open_and_security_settings_observed(tmp_path, monkeypatch):
    path = tmp_path / "budget.sqlite"
    manifest = wire(capture(path, fixture(path)))
    source_sha = hashlib.sha256(path.read_bytes()).hexdigest()
    m = api()
    original = sqlite3.connect
    observations = []
    class Observed(sqlite3.Connection):
        def execute(self, stmt, *args, **kw):
            if "sqlite_schema" in stmt:
                observations.append((super().execute("PRAGMA query_only").fetchone()[0],
                                     super().execute("PRAGMA trusted_schema").fetchone()[0],
                                     self.getconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION)))
            return super().execute(stmt, *args, **kw)
    def connect(where, *args, **kw):
        assert where == ":memory:"
        return original(where, *args, **kw, factory=Observed)
    monkeypatch.setattr(sqlite3, "connect", connect)
    os.chmod(path, 0o400)
    try:
        try:
            observed = m.audit_snapshot(path, manifest)
        except m.OutsideAuditProfile as exc:
            pytest.fail(f"healthy read-only SQLite settings were refused: {exc}")
        assert observed.store_events == 9
    finally:
        os.chmod(path, 0o600)
    assert observations == [(1, 0, False)]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == source_sha


def test_nonselected_mission_is_checked_and_nonce_is_scoped_per_mission(tmp_path):
    path = tmp_path / "budget.sqlite"
    scope = fixture(path)
    other, _, grants, p = owned(path, mission="another")
    other.reserve(grants[p.Role.WORK], request(p, "another", 10))
    with closing(sqlite3.connect(path)) as db:
        nonce = json.loads(db.execute("SELECT payload FROM budget_event WHERE seq=1 "
                                      "AND mission='selected'").fetchone()[0])["write_id"]
    update_event(path, 1, lambda x: dict(x, write_id=nonce), "another")
    result = api().audit_snapshot(path, wire(capture(path, scope)))
    assert result.store_missions == 2
    update_event(path, 2, lambda x: dict(x, write_id=nonce), "another")
    with pytest.raises(ValueError):
        api().audit_snapshot(path, wire(capture(path, scope)))


def test_same_cost_id_in_different_tenant_and_zero_settlement(tmp_path):
    path = tmp_path / "budget.sqlite"
    scope = fixture(path)
    other, _, grants, p = owned(path, tenant="other")
    r = request(p, "another", 10)
    other.reserve(grants[p.Role.WORK], r)
    other.claim(grants[p.Role.WORK], r)
    other.settle(grants[p.Role.RECONCILE], r,
                 p.Cost(actual_micro_usd=0, record_id="synthetic-bill", evidence_sha256="d"*64))
    manifest = wire(capture(path, scope))
    assert api().audit_snapshot(path, manifest).store_events == 13


def test_duplicate_tenant_billing_denied_by_metadata_without_body_read():
    m = api()
    class MetadataOnly:
        def execute(self, sql, *args):
            if "CASE WHEN typeof(cost_id)" not in sql:
                pytest.fail("body query issued after duplicate logical billing identity")
            return self
        def fetchall(self):
            return [(1, "a", "m", 1, 100, False, "c"), (2, "a", "n", 1, 100, False, "c")]
    with pytest.raises(m.AuditRejected, match="duplicate physical billing"):
        m._read_rows(MetadataOnly())


def test_unknown_or_invalid_physical_header_does_not_deserialize(tmp_path, monkeypatch):
    path = tmp_path / "budget.sqlite"
    scope = fixture(path)
    cap = capture(path, scope)
    data = bytearray(path.read_bytes())
    data[18:20] = b"\x02\x02"
    path.write_bytes(data)
    cap["snapshot_sha256"] = hashlib.sha256(data).hexdigest()
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: pytest.fail("opened SQLite"))
    with pytest.raises(ValueError):
        api().audit_snapshot(path, wire(cap))


def test_closed_image_with_unaccounted_page_is_not_a_valid_store(tmp_path):
    path = tmp_path / "budget.sqlite"
    cap = capture(path, fixture(path))
    data = bytearray(path.read_bytes())
    page = int.from_bytes(data[16:18], "big")
    data.extend(bytes(page))
    data[28:32] = (len(data) // page).to_bytes(4, "big")
    path.write_bytes(data)
    cap.update(snapshot_bytes=len(data), snapshot_sha256=hashlib.sha256(data).hexdigest())
    with pytest.raises(ValueError):
        api().audit_snapshot(path, wire(cap))


def test_literal_4096_store_rows_and_1024_selected_operations_round_trip(tmp_path):
    path = tmp_path / "budget.sqlite"
    _, scope, *_ = owned(path, initialize=True)
    with closing(sqlite3.connect(path)) as db, db:
        config = json.loads(db.execute("SELECT payload FROM budget_event").fetchone()[0])
        for name, last_seq in (("selected", 3073), ("second", 1023)):
            for seq in range(2 if name == "selected" else 1, last_seq + 1):
                key = (seq - 2) // 3
                request_data = {"operation_key": f"op-{key}", "request_sha256": "e"*64,
                                "maximum_micro_usd": 1, "adapter_id": "counter-v1",
                                "tariff_id": "synthetic-v1"}
                kind = ("reserve", "claim", "settle")[(seq - 2) % 3]
                cmd = {"kind": kind, "request": request_data} if seq > 1 else config["command"]
                record_id = None
                if seq > 1 and kind == "settle":
                    record_id = f"{name}-{key}"
                    cmd["cost"] = {"record_id": record_id, "evidence_sha256": "c"*64,
                                   "actual_micro_usd": 1}
                payload = dict(config, scope=dict(config["scope"], mission_id=name),
                               write_id=f"{seq:064x}", command=cmd)
                db.execute("INSERT INTO budget_event VALUES('public',?,?,?,?)",
                           (name, seq, wire(payload), record_id))
    manifest = wire(capture(path, scope))
    m = api()
    result = m.audit_snapshot(path, manifest)
    assert result.store_events == 4096 and result.store_missions == 2
    summary = m.verify_export(result.export_wire, manifest).summary
    assert (len(summary.operations), summary.spent, summary.held) == (1024, 1024, 0)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO budget_event VALUES('public','second',1024,?,NULL)", (b"{}",))
    with pytest.raises(m.OutsideAuditProfile):
        m.audit_snapshot(path, wire(capture(path, scope)))


def test_64_missions_at_limit_and_65_refused(tmp_path):
    path = tmp_path / "budget.sqlite"
    _, scope, *_ = owned(path, initialize=True)
    with closing(sqlite3.connect(path)) as db, db:
        config = json.loads(db.execute("SELECT payload FROM budget_event").fetchone()[0])
        for i in range(63):
            name = f"other-{i}"
            db.execute("INSERT INTO budget_event VALUES('public',?,1,?,NULL)",
                       (name, wire(dict(config, scope=dict(config["scope"], mission_id=name)))))
    m = api()
    good = m.audit_snapshot(path, wire(capture(path, scope)))
    assert good.store_missions == good.store_events == 64
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO budget_event VALUES('public','extra',1,?,NULL)", (b"{}",))
    with pytest.raises(m.OutsideAuditProfile):
        m.audit_snapshot(path, wire(capture(path, scope)))


@pytest.mark.parametrize(("size", "body_queries"), [(4096, 1), (4097, 0)])
def test_body_byte_bound_precedes_materialization(size, body_queries):
    m = api()
    seen = []
    class Metadata:
        def fetchall(self):
            return [(1, "a", "m", 1, size, True, None)]
    class Reads:
        def execute(self, sql, *args):
            if "CASE WHEN typeof(cost_id)" in sql:
                return Metadata()
            seen.append(1)
            return [(1, b" " * size)]
    if body_queries:
        rows = m._read_rows(Reads())
        assert len(rows[("a", "m")][0].payload_ascii) == size
    else:
        with pytest.raises(m.AuditRejected):
            m._read_rows(Reads())
    assert len(seen) == body_queries


def test_exact_32mib_snapshot_and_oversize_file_refusal(tmp_path):
    path = tmp_path / "budget.sqlite"
    _, scope, *_ = owned(path, initialize=True)
    maximum = 32 * 1024 * 1024
    # Grow a real fixture, then free its pages. No user schema objects remain.
    with closing(sqlite3.connect(path)) as db:
        page = db.execute("PRAGMA page_size").fetchone()[0]
        assert page == 4096
        db.execute("PRAGMA max_page_count=8192")
        db.execute("CREATE TABLE transient_bulk (body BLOB)")
        db.execute("INSERT INTO transient_bulk VALUES(zeroblob(32500000))")
        db.commit()
        for _ in range(512):
            if db.execute("PRAGMA page_count").fetchone()[0] == 8192:
                break
            db.execute("INSERT INTO transient_bulk VALUES(zeroblob(3900))")
            db.commit()
        assert db.execute("PRAGMA page_count").fetchone()[0] == 8192
        db.execute("DROP TABLE transient_bulk")
        db.commit()
    assert path.stat().st_size == maximum
    cap = capture(path, scope)
    assert api().audit_snapshot(path, wire(cap)).store_events == 1
    with path.open("ab") as stream:
        stream.write(b"X")
    with pytest.raises(ValueError):
        api().audit_snapshot(path, wire(cap))


def test_export_canonical_timestamp_and_capture_hash_are_independent(tmp_path):
    path = tmp_path / "budget.sqlite"
    b, scope, g, p = owned(path, initialize=True)
    initial_manifest = wire(capture(path, scope))
    m = api()
    initial = m.audit_snapshot(path, initial_manifest)
    b.reserve(g[p.Role.WORK], request(p, "fresh", 10))
    later_manifest = wire(capture(path, scope))
    with pytest.raises(ValueError):
        m.audit_snapshot(path, initial_manifest)
    with pytest.raises(ValueError):
        m.verify_export(initial.export_wire, later_manifest)
    assert m.verify_export(initial.export_wire, initial_manifest).summary.available == 500_000


def test_oversize_export_wire_rejected_without_parsing(tmp_path):
    path = tmp_path / "budget.sqlite"
    manifest = wire(capture(path, fixture(path)))
    m = api()
    with pytest.raises(m.OutsideAuditProfile):
        m.verify_export(b" " * (32 * 1024 * 1024 + 1), manifest)


@pytest.mark.parametrize("payload", [b'{"n":1.2}', b'{"n":NaN}', b'{"n":1,"n":2}', b'\xff',
                                     b'{"v":' + b"["*40 + b"0" + b"]"*40 + b"}"])
def test_malformed_event_bytes_never_export(tmp_path, payload):
    path = tmp_path / "budget.sqlite"
    scope = fixture(path)
    update_event(path, 2, lambda _: payload)
    with pytest.raises(ValueError):
        api().audit_snapshot(path, wire(capture(path, scope)))


def test_scope_and_producer_execution_limit_travel_with_offline_bytes(tmp_path):
    path = tmp_path / "budget.sqlite"
    scope = fixture(path)
    manifest = wire(capture(path, scope))
    m = api()
    report = m.audit_snapshot(path, manifest)
    data = json.loads(report.export_wire)
    assert report.producer_profile_verified
    assert data["producer_profile"] == "MATCHED_PINNED_FORMAT_2"
    assert data["producer_execution_evidence"] == "UNVERIFIED"
    assert m.verify_export(report.export_wire, manifest).producer_profile_verified
    data["producer_execution_evidence"] = "VERIFIED"
    with pytest.raises(ValueError):
        m.verify_export(wire(data), manifest)


def test_unavailable_memory_deserialization_never_opens_source(tmp_path, monkeypatch):
    path = tmp_path / "budget.sqlite"
    manifest = wire(capture(path, fixture(path)))
    m = api()
    monkeypatch.setattr(sqlite3, "Connection", object)
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: pytest.fail("unexpected fallback"))
    with pytest.raises(m.OutsideAuditProfile):
        m.audit_snapshot(path, manifest)


def test_running_api_module_as_a_program_does_not_report_an_audit():
    import runpy

    with pytest.raises(SystemExit) as error:
        runpy.run_path(str(Path.cwd() / "tools/audit_mission_budget_lab.py"), run_name="__main__")
    assert error.value.code not in (0, None)


@pytest.mark.parametrize("case", ["directory", "stream_setup_error", "regular_file"])
def test_audit_snapshot_closes_its_original_descriptor(tmp_path, monkeypatch, case):
    import errno

    path = tmp_path / "budget.sqlite"
    manifest = wire(capture(path, fixture(path)))
    selected = path
    if case == "directory":
        selected = tmp_path / "ordinary-directory"
        selected.mkdir()
    reference = selected.stat()
    real_open = os.open
    handles = []
    def observe_open(name, *args, **kw):
        fd = real_open(name, *args, **kw)
        if name == selected:
            handles.append(fd)
        return fd
    def failed_stream(*args, **kw):
        raise OSError("stream construction failed")
    m = api()
    with monkeypatch.context() as scope:
        scope.setattr(os, "open", observe_open)
        if case == "stream_setup_error":
            scope.setattr(os, "fdopen", failed_stream)
        if case == "regular_file":
            assert m.audit_snapshot(selected, manifest).store_events == 9
        else:
            with pytest.raises(m.AuditRejected):
                m.audit_snapshot(selected, manifest)
    assert len(handles) == 1
    fd, = handles
    try:
        status = os.fstat(fd)
    except OSError as exc:
        assert exc.errno == errno.EBADF
    else:
        # Clean up only the captured fixture descriptor even when the regression is present.
        if (status.st_dev, status.st_ino) == (reference.st_dev, reference.st_ino):
            os.close(fd)
        pytest.fail("captured snapshot descriptor remained open after the audit call")


def test_invalid_physical_billing_identifier_is_a_public_audit_rejection(tmp_path):
    path = tmp_path / "budget.sqlite"
    scope = fixture(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE budget_event SET cost_id='synthetic invoice' WHERE seq=4")
    m = api()
    with pytest.raises(m.AuditRejected) as rejected:
        m.audit_snapshot(path, wire(capture(path, scope)))
    assert type(rejected.value) is m.AuditRejected


@pytest.mark.parametrize("field", [b"budget_event", b"synthetic-bill"], ids=["schema", "row"])
def test_sqlite_text_conversion_failure_rejects_snapshot(tmp_path, monkeypatch, field):
    path = tmp_path / "budget.sqlite"
    manifest = wire(capture(path, fixture(path)))
    before = path.read_bytes()
    m = api()
    connect = sqlite3.connect
    observed = []
    connections = []

    def decode_field(raw):
        if raw == field:
            observed.append(raw)
            # Exercise the driver's text conversion boundary without parsing a corrupt image.
            return b"\xdf".decode("utf-8")
        return raw.decode("utf-8")

    def observed_connect(*args, **kwargs):
        db = connect(*args, **kwargs)
        db.text_factory = decode_field
        connections.append(db)
        return db

    descriptors = set(os.listdir("/dev/fd"))
    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", observed_connect)
        with pytest.raises(m.AuditRejected) as rejected:
            m.audit_snapshot(path, manifest)
    assert type(rejected.value) is m.AuditRejected
    assert isinstance(rejected.value.__cause__, UnicodeDecodeError)
    assert observed == [field]
    db, = connections
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        db.execute("SELECT 1")
    assert set(os.listdir("/dev/fd")) == descriptors
    assert path.read_bytes() == before and list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("unexpected_table", [False, True])
def test_recognized_analyze_statistics_are_only_an_outside_profile_result(
    tmp_path, unexpected_table
):
    path = tmp_path / "budget.sqlite"
    scope = fixture(path)
    with closing(sqlite3.connect(path)) as db, db:
        if unexpected_table:
            db.execute("CREATE TABLE unexpected(value TEXT)")
        db.execute("ANALYZE")
        assert db.execute("PRAGMA quick_check(1)").fetchone() == ("ok",)
    m = api()
    with pytest.raises(m.AuditRejected) as rejected:
        m.audit_snapshot(path, wire(capture(path, scope)))
    assert type(rejected.value) is (m.AuditRejected if unexpected_table else m.OutsideAuditProfile)


@pytest.mark.parametrize("entry", ["snapshot", "export_external", "export_embedded"])
def test_declared_snapshot_above_profile_has_precise_public_classification(tmp_path, entry):
    path = tmp_path / "budget.sqlite"
    manifest = capture(path, fixture(path))
    m = api()
    normal_wire = wire(manifest)
    exported = m.audit_snapshot(path, normal_wire).export_wire
    large = dict(manifest, snapshot_bytes=32 * 1024 * 1024 + 1)
    with pytest.raises(m.OutsideAuditProfile):
        if entry == "snapshot":
            m.audit_snapshot(path, wire(large))
        elif entry == "export_external":
            m.verify_export(exported, wire(large))
        else:
            data = json.loads(exported)
            data["manifest"] = large
            m.verify_export(wire(data), normal_wire)


@pytest.mark.parametrize("bad", [True, "33554433", 33554433.0, -1])
def test_invalid_size_types_and_negative_values_are_not_profile_exhaustion(tmp_path, bad):
    path = tmp_path / "budget.sqlite"
    manifest = dict(capture(path, fixture(path)), snapshot_bytes=bad)
    m = api()
    with pytest.raises(m.AuditRejected) as rejected:
        m.audit_snapshot(path, wire(manifest))
    assert type(rejected.value) is m.AuditRejected


def test_independent_operation_counts_and_actual_or_declared_tenant_coverage(tmp_path):
    path = tmp_path / "budget.sqlite"
    scope = fixture(path)
    owned(path, mission="other")
    owned(path, tenant="another")
    m = api()
    manifest = wire(capture(path, scope))
    actual = m.audit_snapshot(path, manifest)
    portable = m.verify_export(actual.export_wire, manifest)
    expected = [("another", 1, 1), ("public", 2, 10)]
    assert [(c.tenant_id, c.missions, c.events) for c in actual.tenant_coverage] == expected
    declared = [(c.tenant_id, c.missions, c.events) for c in portable.declared_tenant_coverage]
    assert declared == expected
    assert (portable.declared_store_missions, portable.declared_store_events) == (3, 11)
    assert portable.coverage == "SELECTED_MISSION_ONLY"
    s = portable.summary
    assert (s.reserves, s.claims, s.releases, s.settlements, s.unresolved_claims) == (4, 2, 1, 1, 1)


@pytest.mark.parametrize("field", ["reserves", "claims", "releases", "settlements",
                                   "unresolved_claims"])
def test_changed_operation_counts_deny_portable_verification(tmp_path, field):
    path = tmp_path / "budget.sqlite"
    manifest = wire(capture(path, fixture(path)))
    m = api()
    export = json.loads(m.audit_snapshot(path, manifest).export_wire)
    export["summary"][field] += 1
    with pytest.raises(m.AuditRejected):
        m.verify_export(wire(export), manifest)


@pytest.mark.parametrize("fault", ["duplicate", "event_total", "mission_total", "missing_selected",
                                   "too_few_selected_rows", "impossible_other", "reordered"])
def test_declared_per_tenant_coverage_must_be_internally_possible(tmp_path, fault):
    path = tmp_path / "budget.sqlite"
    scope = fixture(path)
    owned(path, tenant="another")
    manifest = wire(capture(path, scope))
    m = api()
    export = json.loads(m.audit_snapshot(path, manifest).export_wire)
    groups = export["declared_tenant_coverage"]
    if fault == "duplicate":
        groups[0]["tenant_id"] = groups[1]["tenant_id"]
    elif fault == "event_total":
        export["store_events"] += 1
    elif fault == "mission_total":
        export["store_missions"] += 1
    elif fault == "missing_selected":
        groups[1]["tenant_id"] = "third"
    elif fault == "too_few_selected_rows":
        groups[0]["events"] += 1
        groups[1]["events"] -= 1
    elif fault == "impossible_other":
        groups[0]["events"] = 3074
        export["store_events"] = 3083
    else:
        groups.reverse()
    with pytest.raises(m.AuditRejected):
        m.verify_export(wire(export), manifest)
