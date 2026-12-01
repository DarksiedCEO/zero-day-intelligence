"""Create one explicit fresh public capture and export, for separately repeatable readback."""
import hashlib
import importlib
import json
from pathlib import Path
import runpy
import sys

root = Path.cwd()
work = root/"artifacts/mission-budget-audit-work"
dest = work/"example"
dest.mkdir(exist_ok=False)
sys.path[:0] = [str(root/"tools"), str(root/"src")]
fixtures = runpy.run_path(str(root/"tests/test_mission_budget_audit.py"))
producer = importlib.import_module("mission_budget_lab")
source_sha = hashlib.sha256(Path(producer.__file__).read_bytes()).hexdigest()
assert source_sha == fixtures["PIN"]["sha256"]
audit = fixtures["api"]()
db = dest/"closed-budget.sqlite"
scope = fixtures["fixture"](db)
fixtures["owned"](db, mission="unselected")
manifest = fixtures["wire"](fixtures["capture"](db,scope))
(dest/"capture-manifest.json").write_bytes(manifest)
snapshot = audit.audit_snapshot(db,manifest)
(dest/"portable.json").write_bytes(snapshot.export_wire)
local = audit.verify_export(snapshot.export_wire,manifest)
assert (local.summary.spent,local.summary.held,local.summary.available)==(120000,35000,345000)
record = {"kind":"trusted local builder observation","producer_source_sha256_loaded":source_sha,
          "audit_source_sha256_loaded":hashlib.sha256(Path(audit.__file__).read_bytes()).hexdigest(),
          "runtime":sys.version,"scope":scope.model_dump(),"snapshot_bytes":db.stat().st_size,
          "export_bytes":len(snapshot.export_wire),"store_missions":snapshot.store_missions,
          "store_events":snapshot.store_events,"history_sha256":local.history_sha256,
          "producer_execution_evidence_reported":local.producer_execution_evidence}
print(json.dumps(record,indent=2))
