"""Verify the completed example without producer imports, providers or a writable source db."""
import hashlib
import json
from pathlib import Path
import sys
root=Path.cwd()
sys.path.insert(0,str(root/"tools"))
sys.modules["mission_budget_lab"]=None
import audit_mission_budget_lab as audit
example=root/"artifacts/mission-budget-audit-work/example"
before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in example.iterdir()}
manifest=(example/"capture-manifest.json").read_bytes()
wire=(example/"portable.json").read_bytes()
new=audit.audit_snapshot(example/"closed-budget.sqlite",manifest)
assert new.export_wire==wire
local=audit.verify_export(wire,manifest)
assert (local.summary.cap,local.summary.spent,local.summary.held,local.summary.available)==(500000,120000,35000,345000)
assert before=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in example.iterdir()}
print(json.dumps({"runtime":sys.version,"input_sha256":before,"producer_import_blocked":True,
                  "history_sha256":local.history_sha256,"scope":local.coverage,
                  "whole_store_events":new.store_events,"whole_store_missions":new.store_missions,
                  "available":local.summary.available,"spent":local.summary.spent,
                  "held":local.summary.held,"unchanged":True},indent=2))
