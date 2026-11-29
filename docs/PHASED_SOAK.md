# Sustained phased API laboratory soak

`tools/soak_phased_laboratory.py` repeatedly exercises the actual
`PhasedController` API through the canonical `run_phased_laboratory.run_case`
entry point. It does not manually orchestrate the ledger, forecast book,
evaluation arithmetic or discovery primitives. The older component-level soak
remains a different historical measurement.

From a pinned clean checkout with its regular-wheel venv and verified local
PostgreSQL build:

```sh
.venv/bin/python -I tools/soak_phased_laboratory.py \
  --output artifacts/phased-soak-UNIQUE \
  --pg-bin artifacts/postgres-lab/install/bin \
  --duration-seconds 60 --max-cycles 2 --window-seconds 10 --seed 7
```

This is the proposed short smoke command. Execute it only after the complete
source is committed and pinned; unit contract checks do not substitute for this
native run. An extended run may request up to 32400 seconds and 10000 cycles.
`max-cycles` must allow at least two cycles. Window bounds are 2..30 seconds;
seed is a strict signed64 integer. Optional `--deadline-utc` uses the existing
strict aware RFC3339 parser. Existing output is refused, and artifact routes must
remain inside the checkout's nonsymlink `artifacts` tree.

## Scope and execution

One newly owned private PostgreSQL instance, schema, ledger, book and set of
three role objects are retained for the entire run. Every cycle constructs a new
PhasedController using those same owners and a case-local real clock. It delegates
one known public-synthetic positive or negative control to `run_case`; fixtures
alternate. Each case contains 24 observations/outcomes, actual future UTC cutoff,
real Seatbelt synthesis, freeze, later resolution and the existing evaluator.
Per-run UUID index blocks keep mission indices distinct across cycles and runs.

The global work admission budget includes setup. Each case gets the smaller of
the remaining global deadline and monotonic now plus 120 seconds; the absolute
UTC cutoff is also enforced. Source checks and admission occur before each case
and again after server startup before constructing mission owners. This is an
in-process cooperative budget, not a hard real-time supervisor. Individually
bounded in-flight phases and owned shutdown allow grace. Final source checks
share one cooperative 15-second allowance. Filesystem publication is byte/entry
bounded but has no hard elapsed deadline.

Every cycle record retains the exact frozen forecast, public outcomes, packet,
definition/source/forecast/outcome hashes and actual phase timestamps from the
canonical driver. It adds `run_case_elapsed_seconds` and
`cycle_elapsed_before_emission_seconds`. The latter measures from cycle start
through case verification, optional replay/database sampling and final source
checks. It stops before sink directory traversal, event append/fsync and
heartbeat/progress emission. The summary's
`cycle_latency_before_emission_seconds` aggregates exactly those samples;
loop-level elapsed includes event emission. The first
cycle and each 25th cycle additionally deserialize the typed exported preparation
and completion, obtain fresh explicit grants, and replay both API calls. The
retained terminal packet, ledger heads and exact frozen bundle must match.
`exact_replay_checks` counts these replay sequences; it does **not** measure model
dispatches or prove a provider was called.

## Resource and success gates

`pg_database_size(current_database())` is sampled on the owned database at cycle
ordinals 0, 10, 20 and so on. An actual sampled value above 1 GiB stops the run.
This is a sampled database-size check, **not** a continuous filesystem, WAL or
physical-disk quota. The canonical reporting sink separately caps diagnostic
output at 64 MiB. PostgreSQL data/socket directories are outside that diagnostic
accounting. Output or database bounds fail closed; no evidence rotation or
automatic retry hides the failure.

Success requires at least two fully retained cycles and both fixture kinds,
normal unforced owned-server reaping, unchanged pinned source and successful
mandatory metadata/atomic summary publication. Zero work, one cycle, one fixture,
invariant failure, resource failure, cancellation or uncertain cleanup cannot
produce a passing soak. The driver stops on the first failure and preserves
earlier fully retained cycle counts. An interrupted or failed run can retain a
JSONL event beyond its in-memory completed-cycle counter if cancellation lands
after event fsync and before the loop increment. Reconcile failed/interrupted
summaries with `cycles.jsonl` when that exact boundary matters; event publication
and counter advancement are not one crash-atomic operation.

`summary.json` separates requested duration from observed cycle counts, case
counts, loop timing, actual latency samples and database samples. Timing fields
ending in `before_publication` stop before their own artifact publication.
Optional terminal stdout samples publication completion and elapsed before its
stdout write. Record whole-process elapsed and exit externally when needed.
`cycles.jsonl`, required `heartbeat.json`, source hashes and owned-server lifecycle
logs must be retained with the actual command and exit code.

The live manager's retained process handle is the primary closure authority;
selected lifecycle receipt checks are not standalone process attestation. Startup
failures before context yield can require manual inspection of fresh `server/`
artifacts when the summary has no run link.

## Interpretation

All fixtures and outcomes are known public synthetic controls. No provider,
external data fetch, paid call, licensed sports dataset, independent hidden
holdout or specialist activation is involved. All packet qualification remains
`UNQUALIFIED_LABORATORY` and certification remains `HELD`. A sustained successful
run is builder-side integration stress evidence at its exact revision, not
predictive skill, independent assurance, signed attestation or production
certification. Week-one and week-two promotion gates remain separate.
