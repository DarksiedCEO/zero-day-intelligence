# Ledger read limits at 78004b7

The complete unit profile passed 1,046 tests on Python 3.12 and 1,046 on Python 3.14. The selected PostgreSQL profile passed 240 cases per runtime, including all six new ledger read-limit cases. Each supervisor recorded its child’s exit, reap and wall-clock interval through the completed wait. Every raw JUnit has the expected testcase count and zero failures, errors and skips. [Verified counts, selected files and source hashes](checks.json)

| Profile version 2 | Python | Cases | Child wait | Parent-observed supervisor exit | Original summary |
| --- | --- | ---: | ---: | --- | --- |
| Full unit | 3.12 | 1,046 | 149.176 s | Session 50321 exited 0 | [Unit 3.12](raw/runs/unit-312/summary.json) |
| Full unit | 3.14 | 1,046 | 152.949 s | Session 23976 exited 0 | [Unit 3.14](raw/runs/unit-314/summary.json) |
| Selected PostgreSQL | 3.12 | 240 | 13.224 s | Session 17661 exited 0 | [Native 3.12](raw/runs/selected-postgres-312/summary.json) |
| Selected PostgreSQL | 3.14 | 240 | 12.770 s | Session 3566 exited 0 | [Native 3.14](raw/runs/selected-postgres-314/summary.json) |

## What the runs verified

The canonical reader validates a mission header and bounded event and pending metadata before it requests payload bodies. A history can contain up to 32 events, with at most 1 MiB per payload. Each returned body must match the checked sequence, stored size, metadata, canonical JSON and chain digest. These limits concern data returned to the application. Database-side query work and storage latency remain separate. [Pinned ledger read contract](raw/review-84a7109/blobs/docs/LEDGER_READ_LIMITS.md)

On each runtime the PostgreSQL suite exercised five invalid preflight cases covering an oversized multibyte payload, long event ID, invalid header budget, malformed pending reservation and event-count mismatch. It also reopened a valid chain with an exactly 1 MiB payload. The suite selected eleven test files spanning source-bound discovery, source evaluation, durable admission, source gating, forecast storage, observation binding, source import, evidence, persistence acknowledgments, preparation and ledger read limits. The case-by-file inventory matches all eleven selectors. [Native 3.12 cases](raw/runs/selected-postgres-312/junit.xml) · [Native 3.14 cases](raw/runs/selected-postgres-314/junit.xml)

The reviewed ledger revision was `84a7109cd8b92b6137622e1bd28066e2d07bbda3`. The execution revision was `78004b791d0eb2da847b0a71e8e209cbea81d36b`, tree `ace26116be7b772c916b282260c27939c29ed585`. Only the supervisor tool and its documentation changed between the revisions. All 27 runtime Git blobs and all five files bound by the ledger reviewer match at both pins. Every original run summary records 99 source, tool, configuration and test hashes plus 27 regular installed module hashes. Curation verified each against the execution revision. [Hash correspondence](checks.json)

Static-check session 19990 exited 0 as observed by the coordinating agent. The two environment manifests each include 97 verified file hashes. Source mypy checked 27 files, Ruff passed, and the scoped mypy invocation checked the supervisor tool. Run summaries record the explicit macOS 15.4 SDK path, selected environment and argv. Supervisor stdout records publication completion separately from the child wait. [Source mypy](raw/static-and-supervisor/mypy.log) · [Ruff](raw/static-and-supervisor/ruff.log) · [Scoped tool mypy](raw/static-and-supervisor/tool-mypy-scoped.log)

## PostgreSQL process records

Each native run used a fresh owned PostgreSQL 18.7 cluster and recorded two parent-owned server processes. All four became ready, exited 0 and were reaped after unforced shutdown. The lifecycle file times fall within their respective native child intervals. The copied build manifest retains an older execution-clone path. Each actual lifecycle records the server executable under the execution clone used for this matrix. Curation checked that binary and its three companion binaries against the original four recorded digests. [Python 3.12 lifecycle](raw/postgres/run-dezztk4_/lifecycle.json) · [Python 3.14 lifecycle](raw/postgres/run-r2fpbj5l/lifecycle.json) · [Unmodified copied-build manifest](raw/postgres/copied-build-manifest.json)

## Earlier controls and scope

The earlier builder log records 11 failures that exposed premature body access. The builder subsequently observed 104 focused passes per runtime and collected six native cases per runtime. A separate intermediate run including Seatbelt-dependent controller cases passed 109 on Python 3.12. Python 3.14 passed 106 and failed three. The implementation agent retained those three assertion outcomes in the historical record. A standalone raw log for that run was unavailable. [Initial failures](raw/builder/initial-metadata-ordering-red.log) · [Builder’s transcribed outcomes](builder-history.json)

The same-team reviewer executed 29 SQLite controls against extracted `84a7109` blobs, including exact-cap reads across three encodings, malformed stored metadata, a duplicate header and a same-length payload substitution. The older SQLite code path was selected by overriding the reported version on the available engine. The reviewer’s recorded exit was 0. The five pinned source files, probe and raw results are included. All 13 original inventory entries verified. The packet omits the generated bytecode file and records its original digest. [Review](raw/review-84a7109/review.md) · [29 control results](raw/review-84a7109/probe-results.json) · [Original review inventory](raw/review-84a7109/inventory.json)

The unit and native totals describe separate executions on one host. This packet covers the selected matrix, static checks and specified advisory controls. A mutation campaign at the execution revision, a full PostgreSQL suite, production deployment and independent certification are outside its scope. Curation verified existing artifacts without launching tests or database processes. [Raw-source map](raw-sources.json) · [Packet inventory](inventory.json)
