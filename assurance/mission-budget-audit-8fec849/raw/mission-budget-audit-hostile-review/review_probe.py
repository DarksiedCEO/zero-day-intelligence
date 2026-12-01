"""Inspect public audit API behavior on ordinary accounting captures and input errors."""
import hashlib
import json
import os
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[1]
sys.path[:0] = [str(here/"subject"), str(repo/"tools"), str(repo/"src")]
import audit_mission_budget_lab as audit

def wire(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")

def outcome(action):
    try:
        report = action()
        return {"status":"accepted","events":report.store_events, "missions":report.store_missions}
    except Exception as error:
        return {"status":"rejected","error_type":type(error).__name__,"message":str(error)[:300],
                "audit_rejected":isinstance(error,audit.AuditRejected),
                "outside_profile":isinstance(error,audit.OutsideAuditProfile)}

lane = here / sys.implementation.cache_tag
lane.mkdir()
sample = repo / "artifacts/mission-budget-audit-work/example"
manifest = (sample/"capture-manifest.json").read_bytes()
manifest_value = json.loads(manifest)
source = sample/"closed-budget.sqlite"
result = {"python":sys.version.split()[0], "sqlite":sqlite3.sqlite_version,
          "auditor_sha256":hashlib.sha256(Path(audit.__file__).read_bytes()).hexdigest()}

def capture(path):
    b=path.read_bytes()
    return wire(dict(manifest_value, snapshot_bytes=len(b), snapshot_sha256=hashlib.sha256(b).hexdigest()))

good = audit.audit_snapshot(source, manifest)
local = audit.verify_export(good.export_wire, manifest)
result["normal"] = {"events":good.store_events,"missions":good.store_missions,
                    "snapshot_coverage":good.coverage,"export_coverage":local.coverage,
                    "spent":local.summary.spent,"held":local.summary.held,"available":local.summary.available,
                    "declared_producer_execution":good.producer_execution_evidence}
baseline = len(os.listdir("/dev/fd"))
error = outcome(lambda: audit.audit_snapshot(lane, manifest))
after = len(os.listdir("/dev/fd"))
result["ordinary_directory"] = {"open_fds_before":baseline, "open_fds_after":after,"result":error}

# Use ordinary SQLite-maintained statistics, without changing either budget table.
analyzed = lane/"analyzed.sqlite"
shutil.copyfile(source, analyzed)
with closing(sqlite3.connect(analyzed)) as db, db:
    db.execute("ANALYZE")
    analyzed_status = db.execute("PRAGMA quick_check").fetchall()
    system = db.execute("SELECT name FROM sqlite_schema WHERE name LIKE 'sqlite_stat%'").fetchall()
import mission_budget_lab as producer
scope = producer.Scope.model_validate(manifest_value["scope"])
now = datetime(2026,1,1,tzinfo=UTC)
g = producer.Grant(role=producer.Role.READ,scope=scope,expires_at=now+timedelta(hours=1))
b = producer.BudgetLedger(analyzed,scope,[g],clock=lambda:now).balance(g)
result["sqlite_analyze"]={"producer_balance":[b.spent,b.held,b.available],
                          "quick_check":analyzed_status,"sqlite_statistics_tables":system,
                          "audit":outcome(lambda: audit.audit_snapshot(analyzed,capture(analyzed)))}

# Test error taxonomy for an invalid textual cost ID, without interpreting input as code.
bad_cost = lane/"physical-cost.sqlite"
shutil.copyfile(source, bad_cost)
with closing(sqlite3.connect(bad_cost)) as db, db:
    n=db.execute("UPDATE budget_event SET cost_id=? WHERE cost_id IS NOT NULL",
                 ("synthetic invoice",)).rowcount
result["invalid_physical_cost"]={"updated":n,"audit":outcome(lambda:audit.audit_snapshot(bad_cost,capture(bad_cost)))}

over = wire(dict(manifest_value,snapshot_bytes=audit.MAX_SNAPSHOT+1))
result["above_snapshot_profile"] = outcome(lambda: audit.audit_snapshot(source,over))
(lane/"observations.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
print(json.dumps(result,sort_keys=True))
