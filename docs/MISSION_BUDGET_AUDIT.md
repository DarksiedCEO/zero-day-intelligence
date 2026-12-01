# Read-only audit of a synthetic mission budget

`tools/audit_mission_budget_lab.py` can recompute a mission’s synthetic USD-microunit balance from a closed format 2 laboratory snapshot. It checks every admitted mission in the store, then exports one selected mission’s original event bytes and derived operations. A separate function verifies that selected history without a database. The auditor does not import the producer or perform any budget transition.

## Capture and use

A trusted operator first closes all writers and connections and captures a single rollback-journal SQLite file in a private directory. Preserve the exact raw snapshot digest and byte count at capture. Supply the ledger ID, store generation, tenant, mission and immutable definition associated with that run. The capture API accepts a file path chosen by the operator. A manifest cannot select a filesystem path. An above-limit integer snapshot size is outside the profile. Invalid types or negative sizes are malformed input and yield ordinary rejection. Keep copies of other databases, secrets and live application stores outside this workflow.

The manifest is a compact, sorted, ASCII JSON object with no trailing newline. Required keys are `format_version` (integer 1), `capture_id`, `mode` (`QUIESCENT_SINGLE_FILE`), `scope`, `store_generation`, `snapshot_bytes`, `snapshot_sha256`, and `producer`. Scope contains `mode=OFFLINE_SIMULATION`, `ledger_id`, `tenant_id`, `mission_id` and `definition_sha256`. The definition digest and store generation must each be 64 lowercase hexadecimal characters.

| Producer field | Fixed value |
|---|---|
| commit | `2cf726f16d3fdfd261cf382f48f720b6496fb1a2` |
| tree | `23e149c6854f37ab9f0bb75ee88e0ed0fb2cca6f` |
| blob for tools/mission_budget_lab.py | `9e12e2e7fdf741bc5d4491b87ccd21e5209ed5cf` |
| sha256 | `ac066528b07552bda88f391fef65f331a8601bb72cef3e291941e6860a2dee25` |

The wire field for the blob is `blob`. Earlier commits with the same format number do not satisfy this pinned profile. The trusted capture owner retains any independent evidence of the executed producer. The snapshot and a caller-supplied manifest alone cannot establish who ran which binary.

The module is a Python API. With the repository’s `tools/` directory on the import path, the following consumes a previously authorized capture and exports its selected mission in memory.

```python
from pathlib import Path
from audit_mission_budget_lab import audit_snapshot, verify_export

manifest_wire = Path("capture-manifest.json").read_bytes()
snapshot = audit_snapshot(Path("closed-budget.sqlite"), manifest_wire)
mission = verify_export(snapshot.export_wire, manifest_wire)

print(mission.summary.spent, mission.summary.held, mission.summary.available)
print(snapshot.store_missions, snapshot.store_events, mission.history_sha256)
```

The caller owns bounded reading and any publication of the manifest/export beyond this API. `audit_snapshot` bounds and reads the SQLite file itself. Neither audit function writes a report file. `AuditRejected` indicates a failed verification. `OutsideAuditProfile` identifies an unsupported size, runtime feature or resource budget. Neither outcome supplies a partial successful export.

## Recalculation and reporting

For each reservation, the auditor derives consumption from all prior operations and rejects an intermediate over-cap hold even if later releases would bring the final balance below cap. On completion, spent equals the sum of settled actual charges, held equals the sum of maxima of outstanding reserves and claims, and available equals cap minus both. The typed summary reports the counts of reservations, claims, releases, settlements and unresolved claims. It derives each count from operation facts. An unresolved claim has a claim timestamp and no terminal decision. Each operation retains the original request, phase, reserve/claim/terminal times and synthetic cost evidence where present. A claim row records a budget decision. It cannot prove that a prior process incremented its synthetic counter.

Scope and request identity must stay constant across a mission and operation respectively. The auditor checks contiguous sequence, exact canonical ASCII wire, monotonic aware instants (equal timestamps allowed), registered amounts, phases and spend ceilings. Each decision nonce is unique within its mission. Settlement IDs are unique across missions in the same tenant. Direct physical column identities must match the parsed events. A selected mission must contain its initial configuration. Zero business operations after initial configuration is a valid empty balance.

The portable export includes the capture manifest, selected physical row sequence and nullable settlement ID, exact original ASCII event bytes, the derived operation list, balances and a purpose-separated length-framed SHA-256 of the producer profile, scope, generation and ordered rows. External callers should retain the completed export digest in their own capture record if later equality matters. The portable verifier recomputes the selected history and rejects a mismatched summary, declared identity or history digest. It reports `SELECTED_MISSION_ONLY`. The full snapshot result exposes observed per-tenant mission and event counts in `tenant_coverage`. The portable result labels its copies as `declared_tenant_coverage`, `declared_store_missions` and `declared_store_events`. It checks sorted and unique tenant IDs, exact agreement with declared store totals, a feasible event count for each tenant’s mission count, and sufficient space for the actual selected history. Locally consistent declarations cannot establish billing uniqueness elsewhere in the store or authenticate the association between exported events and particular SQLite bytes. Repeat the full snapshot audit to verify that association and whole-store coverage.

Both views report a matched producer profile and `producer_execution_evidence=UNVERIFIED`. Publication provenance, remote authenticity, transactions outside the file and independent certification remain outside this tool.

## Storage boundary and limits

The reader rejects symlink/hard-linked input files and SQLite journal/WAL/SHM side files. It checks descriptor metadata, the named file identity, byte count, hash and the SQLite single-file header. The reader owns each opened descriptor until its final close, including when a path denotes a directory or stream construction fails. SQLite is opened only on `:memory:` and receives the bounded bytes through `deserialize`. The connection uses query-only mode, disables trusted schema and extension loading, enables defensive mode, prohibits attached databases, and uses only fixed queries. It verifies the format 2 schema, bounded row metadata, original bodies and SQLite quick check. A store with the pinned core schema and ordinary SQLite ANALYZE statistics is outside this profile, even when healthy. The reader reports `OutsideAuditProfile` for that layout and does not audit its finances. An unrelated user table, view, index or trigger still yields `AuditRejected`. Unsupported deserialization fails closed. The trusted private parent directory and operator’s quiescence observation remain assumptions; absence of side files alone does not prove custody.

| Bound | Maximum |
|---|---:|
| Snapshot, or returned/accepted export | 32 MiB each |
| Canonical capture manifest or a single event | 4,096 bytes each |
| Events across the store | 4,096 |
| Missions in the store | 64 |
| Events in one mission | 3,073 |
| Distinct operations in one mission | 1,024 |
| JSON nesting / structural-token budget | 16 levels / 160,000 tokens |
| SQLite VM budget | 20,000 callbacks at 1,000 instructions each |

If SQLite cannot decode text while reading the snapshot, the caller receives `AuditRejected` and no portable export. This includes text in the schema catalog and in stored rows.

These are application admission bounds. They do not provide a hard wall-time or OS memory quota. The focused suite exercises a real 32 MiB closed SQLite image, the 4,096-row limit, a 3,073-event mission with 1,024 operations, and 64 independent missions. Run from the repository root with `python -I -B -m pytest -q -p no:cacheprovider -W error tests/test_mission_budget_audit.py`.
