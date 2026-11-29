# Phased laboratory demonstration

`tools/run_phased_laboratory.py` is a one-command entrance to the restricted
`PhasedController` API. It runs two known public-synthetic controls through
`prepare` and `complete`. It does not implement another ledger, forecast book,
evaluator, permission owner or discovery workflow.

Run from a committed, clean checkout with its regular-wheel `.venv` and verified
local PostgreSQL build staged under `artifacts/`:

```sh
.venv/bin/python -I tools/run_phased_laboratory.py \
  --output artifacts/phased-demo-UNIQUE \
  --pg-bin artifacts/postgres-lab/install/bin \
  --duration-seconds 90 --window-seconds 10 --seed 7
```

An optional full RFC3339 `--deadline-utc`, for example
`2026-11-30T02:00:00Z`, adds an absolute cutoff. A preexisting output directory is
refused. Output stays under the checkout's `artifacts` directory through the
canonical nonsymlink route validator. Do not point the tool at an existing
database; it always creates its own private laboratory instance and schema.

Each control uses 24 public observations, a named 0.5 baseline and a future actual
UTC cutoff. The preparation envelope contains no outcomes. The trusted controller
uses the existing Seatbelt synthesis boundary and immutable forecast book. After
the cutoff, the driver creates explicit public synthetic resolutions, obtains
fresh phase grants and invokes completion. The positive control must conclude
`HELD`; the negative control must conclude `NO_DISCOVERY`. Both packets retain
`certification: HELD` and `qualification: UNQUALIFIED_LABORATORY`.

The driver admits only scoped receipts with their expected ordered stages,
forecast/definition/outcome bindings and nonempty 24-case evaluations. Both
definition receipts must equal the existing canonical
`preparation_digest(preparation)`; matching each other is insufficient. Evaluation
IDs must match the frozen candidate ID tuple in order, with equal hypothesis,
evaluation and frozen candidate counts. These
checks do not recompute evaluation scores or replace the controller's storage
and security checks. A held/failed preparation stops the demonstration; it does
not count as the positive control's expected completed disposition.

`cycles.jsonl` contains the two scenario records, typed inputs/outputs, actual UTC
timings and hashes. It includes each exact `FrozenForecastBundle`, read through
the book's forecast-only projection after preparation. Scope, dataset, baseline,
digest and `observation <= forecast <= preparation receipt <= cutoff` ordering
must agree. Frozen predictions plus the explicit public outcomes and packet
allow a separate reviewer to recompute scores using `score_frozen`; the CLI does
not create a second evaluator. These hashes and timestamps do not establish
external source truth or licensed data provenance.

`summary.json` reports the pinned commit/tree/input hashes,
actual interpreter/dependencies, argv, completed-control count, source checks,
lifecycle hash and observed timing boundaries. Summary timing fields are named
`elapsed_before_publication_seconds`, `recorded_before_publication_at` and
`wall_elapsed_before_publication_seconds`: they end **before** mandatory metadata
and summary publication. They do not measure the duration of their own future
writes. Optional terminal stdout samples `publication_finished_at` after successful
publication and `elapsed_before_terminal_stdout_seconds` before its stdout write.
Measure full process elapsed externally when needed. `heartbeat.json` is required metadata;
stdout is optional bounded progress. The source must remain unchanged, the owned
server must finish with normal unforced reaping, and required metadata must
finish before a successful summary is published. Read the actual process exit
code along with the artifacts; missing or incomplete final evidence is a failure.
Raw native command output should be retained by the execution harness.

## Time-bound ruling

The requested work budget is finite and at most 120 seconds. Root explicitly
selected the smaller **in-process** driver: checks occur before each phase clock,
between phases and during cutoff waits, with a final work check before marking
execution complete. A controller phase already in flight contains individually
bounded sandbox/SQL operations. It can finish or fail after the admission budget
expires; normal server shutdown and evidence finalization also take time. Final
source inspection uses one shared cooperative 15-second allowance for both
unchanged-input and identity checks. Filesystem finalization has byte and entry
caps but **no hard elapsed deadline**: directory walks, flush, fsync and publication
can be delayed by the filesystem. Timing samples state their actual boundary.
This is **not** a hard 120-second
wall-clock process supervisor, and wall elapsed is not claimed to be CPU time.
Cleanup remains allowed after a work or UTC cutoff. There are no automatic
retries, unsandboxed fallbacks or deadline backdating.
Both control windows are admitted again after database readiness and before
constructing any mission storage owners; startup cannot silently consume the
budget and then begin a new mission's database work.

## Deferred diagnostic limits

Normal live closure is primarily established by the existing manager's retained
process handle and exception propagation. The CLI's selected lifecycle receipt
checks support local evidence association; they do not constitute a standalone
process attestation or complete offline receipt validator.

If startup fails before the owned context yields, the summary may have no
`server_run` link even though the manager retained diagnostic/lifecycle files.
Inspect that run's fresh `server/` artifacts manually; the missing link cannot
produce a successful demonstration.

The flow is fixed at two controls of 24 cases. PostgreSQL data files are excluded
from ReportSink's diagnostic byte accounting. This CLI does not enforce a separate
database-size quota, and reuse of reporting helpers does not imply the soak
driver's database cap.

## Evidence limits

CLI unit controls use injected fixtures and clocks; they do not prove native
execution. A genuine run is admitted only after source is committed and pinned,
using actual UTC, real Seatbelt and a fresh owned PostgreSQL process. Preserve
the exact command, exit code, raw output and lifecycle records for that revision.

The source, dataset and outcomes are trusted public laboratory fixtures. No
provider, licensed sports dataset, independent hidden holdout or paid external
tool is used. The result cannot establish predictive skill, independent
assurance, production readiness or certification. Week-one acceptance and
week-two promotion remain subject to their separate evidence gates.
