# Read-only budget auditor evidence

The auditor independently recomputed 120,000 spent, 35,000 held and 345,000 available against a synthetic 500,000-microunit cap. Both CPython 3.12.14 and 3.14.4 produced identical corrected export bytes. Their direct readbacks blocked imports of the budget producer, preserved all three original input hashes and retained the same selected mission history digest. This packet records local engineering evidence with qualification **HELD**. Model calls and real spending were zero.

## Identity and attribution

| Role | Identity |
|---|---|
| Auditor checkpoint | Commit `8fec84979d7d32780b8d570fcae0cead0a61c083`, tree `f7dd91846bfea302371db6ed05e81d043a5803e3` |
| Expected budget producer | Commit `2cf726f16d3fdfd261cf382f48f720b6496fb1a2`, tree `23e149c6854f37ab9f0bb75ee88e0ed0fb2cca6f`, blob `9e12e2e7fdf741bc5d4491b87ccd21e5209ed5cf`, SHA-256 `ac066528b07552bda88f391fef65f331a8601bb72cef3e291941e6860a2dee25` |
| Distributed auditor module | SHA-256 `b0ba1d96245b2e3bb71f8ab0ce6a6482ae50b6628455710d8738b17be567158c` |
| Full-suite working-tree base | `0a0dd48a2ed1071899177d95fd3a0f0d5a9b1e3b` throughout both child executions |

The four pinned files were exported from the auditor commit and matched the final focused working-tree digests. The full-suite supervisor recomputed its path set at entry and exit. Both captures contained the same 125 paths and hashes. The 124 source/configuration/reference paths match the subsequent 8fec849 Git tree exactly. The remaining path is the separately captured supervisor, `run_unit_matrix_v2.py`. The tests ran before the commit on a working tree. These comparisons establish sampled byte equality and do not turn either run into pinned-checkout execution.

## Execution history

| Evidence | CPython 3.12.14 | CPython 3.14.4 |
|---|---|---|
| Initial feature TDD | 45 failures with module absent, then 45 passes | — |
| Initial focused result after approved producer-profile change and follow-up fixes | 68 passed | 68 passed |
| Descriptor lifecycle regression | 2 failed / 1 passed before fix, then 3 passed | 2 failed / 1 passed before fix, then 3 passed |
| Expanded contract regression | 18 failed / 76 passed before added controls were satisfied | — |
| Final focused result under warnings as errors | 94 passed | 94 passed |
| Full unit result under warnings as errors | 1,406 passed, zero errors/failures/skips | 1,406 passed, zero errors/failures/skips |

Each pass/failure count in the table comes from original JUnit. The coordinator observed full-suite supervisor session 40846 exit 0 in chunk 821c1e. The captured command records also retain both actual child waits, environments and timeouts. Whole-tree Ruff returned 0 (chunk 959e44), and mypy over 35 source files returned 0 (chunk f1b202). Those two whole-project static outcomes are coordinator transcript observations. Separate original scoped static logs, including early lint failures, are retained under `raw/mission-budget-audit-work/`.

The focused history preserves the old producer-profile test, its replacement, malformed coverage declarations, an unaccounted SQLite page, absent portable provenance labels and the later closure fixes. Raw pre-fix and post-fix test receipts name the exact commands or chunks, counts and file identities. Verifying the historical results does not require executing an old subject.

## Five advisory findings and closure

The original reviewer used auditor source SHA-256 `2e93dbf1d43a6fc044dc649058b3bc77d4c5daddd7a3c757a455c903ba0b9429`. The same reviewer repeated the probes on copied corrected source on both runtimes. This was a same-family technical review.

| Finding | Original observed behavior | Corrected observation |
|---|---|---|
| Descriptor lifecycle | Rejecting an ordinary directory left five descriptors open after starting with four | Four before and four after rejection |
| Invalid physical billing ID | Pydantic ValidationError crossed the public API boundary | Ordinary AuditRejected, with no export |
| Format 2 after SQLite ANALYZE | Healthy producer-readable capture classified as a generic schema rejection | Known statistics layout explicitly OutsideAuditProfile |
| Declared snapshot exceeding 32 MiB | Generic rejection | OutsideAuditProfile |
| Counts and tenant coverage | Typed operation counts and per-tenant declarations missing | Counts derived from operations and compared against an additional tenant fixture. Independent SQL grouping agreed with both tenant counts. Portable scope stayed selected-mission-only. |

The original `REVIEW.md`, corrected `CLOSURE.md`, both sets of source bytes, per-lane probes and the original nested inventory are under `raw/mission-budget-audit-hostile-review/`. Ten diagnostic database copies are omitted; `omissions.json` records their original names, lengths, hashes and reasons. Their exact identities are checked against the reviewer’s nested inventory. No diagnostic database was reconstructed to fill an evidence gap.

## Portable capture

The packet includes one 28,672-byte original synthetic SQLite file at `raw/mission-budget-audit-work/example/closed-budget.sqlite`, its capture manifest and the original 68-case-era export. It also preserves both corrected ABI outputs under `raw/mission-budget-audit-work/audit-contract-fixes/cpython-{312,314}/portable.json`. Their equal SHA-256 is `f8d9733417b218b6eebab0692dbdeebcd12767aeea8a12fb6fcedd545dbfffc9`. No environment, wheel, cache or existing application database was captured.

The example had two missions and ten events for tenant public. The selected mission recorded four reserves, two claims, one release, one settlement and one unresolved claim. A full-snapshot audit observes tenant-wide counts. A portable selected-history verifier carries them as declarations. The profile matches a specific producer’s format and code identity, while `producer_execution_evidence` remains `UNVERIFIED`. Neither a public digest nor a local fixture establishes independent custody, provider charges or certification.

## Verification

From this repository, run `python -I -B assurance/mission-budget-audit-8fec849/checks.py`. It requires the checkpoint, source bindings, original runner, complete raw manifests, JUnit, advisory closures and portable evidence. It compares Git objects, validates both inventories (including declared omissions), and recomputes the fixture’s history digest, operation counts and financial totals from original event bytes. It reads files and Git objects without starting SQLite or executing the auditor. The root inventory excludes only itself.

Run `python -I -B assurance/mission-budget-audit-8fec849/negative_probe.py` to reproduce deliberate missing-file checks. Each copy gets a new matching outer inventory after deletion. Every required-file omission must still fail, including the checkpoint and capture manifests. The verifier uses explicit errors and can also be run with `-O`.
