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
PIN = {"commit": "403a149816767488821fbbd0d61fc39cd685ddbf",
       "tree": "9bcbc15f0da0f5e8644e044ead609cc71354cfab",
       "blob": "60fcd758eb93a549630a4f2aa13acf17d3bc5e9f",
       "sha256": "f6b31ca0dedc1358fa08c144c15bd8c558c27b281e0e1dfb2c4b649ea5d3933a"}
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
