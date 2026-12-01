"""Compare a selected export with physical group counts from a separate multi-tenant capture."""
from contextlib import closing
from datetime import UTC, datetime, timedelta
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys

here = Path(__file__).resolve().parent
repo = here.parents[2]
sys.path[:0] = [str(here/"subject"),str(repo/"tools"),str(repo/"src")]
import audit_mission_budget_lab as auditor
import mission_budget_lab as producer

lane = here/sys.implementation.cache_tag
source = repo/"artifacts/mission-budget-audit-work/example"
manifest = (source/"capture-manifest.json").read_bytes()
original = source/"closed-budget.sqlite"
pinned = auditor.audit_snapshot(original, manifest)
selected = auditor.verify_export(pinned.export_wire, manifest)
counts = ["reserves","claims","releases","settlements","unresolved_claims"]
observed_counts = [getattr(selected.summary,n) for n in counts]
image = lane/"multi-tenant.sqlite"
shutil.copyfile(original, image)
spec = json.loads(manifest)
stamp = datetime(2026,1,1,tzinfo=UTC)
base = spec["scope"]
role = producer.Role
# A separate tenant may legitimately use the same mission identifier.
scope=producer.Scope.model_validate(dict(base,tenant_id="zz-public"))
grants={r:producer.Grant(role=r,scope=scope,expires_at=stamp+timedelta(hours=1)) for r in role}
book=producer.BudgetLedger(image,scope,tuple(grants.values()),clock=lambda:stamp)
book.configure(grants[role.CONFIGURE],"micro",100)
request = producer.Request(operation_key="tiny",maximum_micro_usd=13,request_sha256="b"*64,
                           tariff_id="synthetic-v1",adapter_id="counter-v1")
book.reserve(grants[role.WORK],request)
book.release(grants[role.WORK],request)
with closing(sqlite3.connect(image.resolve().as_uri()+"?mode=ro",uri=True)) as db:
    physical = [tuple(row) for row in db.execute("SELECT tenant,count(DISTINCT mission),count(*) FROM budget_event GROUP BY tenant ORDER BY tenant")]
raw = image.read_bytes()
spec.update(snapshot_sha256=hashlib.sha256(raw).hexdigest(),snapshot_bytes=len(raw))
wire=json.dumps(spec,ensure_ascii=True,sort_keys=True,separators=(",",":")).encode("ascii")
snapshot=auditor.audit_snapshot(image,wire)
export=auditor.verify_export(snapshot.export_wire,wire)
observed=[(g.tenant_id,g.missions,g.events) for g in snapshot.tenant_coverage]
declared=[(g.tenant_id,g.missions,g.events) for g in export.declared_tenant_coverage]
result={"python":sys.version.split()[0], "original_counts":dict(zip(counts,observed_counts,strict=True)),
        "independent_sql_counts":physical,"observed_whole_snapshot_coverage":observed,
        "declared_export_coverage":declared,"scopes":[snapshot.coverage,export.coverage],
        "outcomes":[snapshot.producer_execution_evidence,export.producer_execution_evidence],
        "selected_history_preserved":selected.history_sha256 == export.history_sha256,
        "selected_counts_preserved":selected.summary == export.summary,
        "snapshot_changed":hashlib.sha256(original.read_bytes()).hexdigest() != spec["snapshot_sha256"],
        "matched": (observed_counts == [4,2,1,1,1] and observed == physical == declared and
                    physical == [("public",2,10),("zz-public",1,3)] and
                    export.coverage == "SELECTED_MISSION_ONLY" and
                    snapshot.coverage == "WHOLE_SNAPSHOT" and
                    selected.history_sha256 == export.history_sha256 and selected.summary == export.summary)}
(lane/"coverage.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
print(json.dumps(result,sort_keys=True))
if not result["matched"]:
    raise SystemExit("observations differ from expected")
