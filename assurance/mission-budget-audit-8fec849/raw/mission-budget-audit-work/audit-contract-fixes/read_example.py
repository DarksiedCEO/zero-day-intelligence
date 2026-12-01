"""Re-audit old snapshot bytes without modifying the original capture, manifest or export."""
import hashlib
import json
from pathlib import Path
import sys
root = Path.cwd()
sys.path.insert(0, str(root / "tools"))
sys.modules["mission_budget_lab"] = None
import audit_mission_budget_lab as audit
base = root / "artifacts/mission-budget-audit-work"
old = base / "example"
out = base / "audit-contract-fixes" / ("cpython-" + sys.implementation.cache_tag.split("-")[-1])
out.mkdir(exist_ok=False)
def hashes():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in old.iterdir()}
before = hashes()
manifest = (old / "capture-manifest.json").read_bytes()
snap = audit.audit_snapshot(old / "closed-budget.sqlite", manifest)
local = audit.verify_export(snap.export_wire, manifest)
assert snap.tenant_coverage == local.declared_tenant_coverage
assert [(g.tenant_id,g.missions,g.events) for g in snap.tenant_coverage] == [("public",2,10)]
summary = local.summary
counts = {f:getattr(summary,f) for f in ("reserves","claims","releases","settlements","unresolved_claims")}
assert tuple(counts.values()) == (4,2,1,1,1)
assert (summary.spent, summary.held, summary.available) == (120000,35000,345000)
assert local.history_sha256 == json.loads((base/"capture-example.json").read_bytes())["history_sha256"]
assert before == hashes()
(out / "portable.json").write_bytes(snap.export_wire)
print(json.dumps({"runtime":sys.version,"source_sha256":hashlib.sha256(Path(audit.__file__).read_bytes()).hexdigest(),
                  "old_inputs_unchanged": before, "new_export_sha256": hashlib.sha256(snap.export_wire).hexdigest(),
                  "history_sha256":local.history_sha256,"summary_counts":counts,"full_tenant_coverage":[g.model_dump() for g in snap.tenant_coverage],
                  "portable_declared_coverage":[g.model_dump() for g in local.declared_tenant_coverage],"portable_verification_scope":local.coverage,
                  "producer_execution_evidence":local.producer_execution_evidence},indent=2))
