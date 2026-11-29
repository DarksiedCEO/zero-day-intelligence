# One-command phased laboratory demonstration — design only

Observed source: `bc3650bf09d06ed7f76f16ced1e1ab2bf03ce786`, tree
`16209b07c62e5aa5bb96e8516ab202f75e51eed2`; clean at inspection.
Producer: `/root/week_one_mutations`. This file is a proposed implementation
interface, not executed proof or independent assurance. The fresh pinned review
must finish before implementation GO. Root owns any remediation to `src/`.

## Goal and exact ownership

One local command demonstrates **both** known public-synthetic controls through
`PhasedController.prepare` and `PhasedController.complete`, with real future UTC,
real Seatbelt synthesis, one fresh owned private PostgreSQL instance, frozen
forecasts before cutoff and resolutions after cutoff. No providers, paid calls,
hidden holdouts, predictive skill or certification claims.

Future implementation owns exactly:

- `tools/run_phased_laboratory.py` — a fixed-purpose driver and its private trusted
  authority-helper entry function.
- `tests/test_phased_laboratory_cli.py` — contract/failure controls.
- `docs/PHASED_LABORATORY_DEMO.md` — reproducible command, outputs and limits.

No `src` changes, new tables, new score implementation, alternate ledger/book,
queue, hidden-answer owner or global mutable clock. The driver must not call
`ledger.append`, `ledger.reserve_execution`, `book.submit`, `book.resolve`,
`book.score`, `scout`, `adversary`, `arbitrate` or `IsolatedSynthesizer` directly.
Those are the PhasedController's orchestration responsibility. It may construct
existing owners and inspect their typed receipts only.

## One-command contract

Proposed command, from a pinned clean disposable clone with a regular-wheel venv:

```sh
.venv/bin/python -I tools/run_phased_laboratory.py \
  --output artifacts/phased-demo-UNIQUE \
  --pg-bin artifacts/postgres-lab/install/bin \
  --duration-seconds 90 \
  --window-seconds 10 \
  --seed 7
```

Optional `--deadline-utc 2026-11-30T02:00:00Z` adds an absolute cutoff; use the
existing strict RFC3339 parser. No dataset path, arbitrary code, arbitrary SQL,
remote URL, provider, credentials or existing database config flag.

Closed options: finite exact `0 < duration_seconds <= 120`; exact integer
`2 <= window_seconds <= 30`; signed64 seed; explicit fresh output and verified
Pg bin. Both positive and negative scenarios are mandatory for success: there is
no flag that silently turns a two-control demonstration into a one-case pass.
Insufficient remaining time denies starting a scenario; never backdate a cutoff.

## Important boundedness decision

Checking a deadline only before/after `prepare` or `complete` does **not** impose a
hard 120-second total: a phase contains several independently bounded SQL calls,
and the API has no cancellation token. Calling directly would require declaring
additional in-flight-phase grace, beyond cleanup. Do not describe that as a hard
120-second bound.

To meet the requested **120 seconds of work plus bounded cleanup**, keep Pg
ownership and the deadline supervisor in the driver parent. Run the two fixed
trusted controller scenarios in a retained `Popen` helper. The parent drains
stdout/stderr nonblockingly and checks both monotonic duration and optional UTC
cutoff at most every 0.1 seconds. At expiry, protocol fault, diagnostic overflow
or handled cancellation, terminate only this retained child, wait boundedly,
then SIGKILL/wait as containment if needed. Never search for a PID or signal a
mutable PID file. The parent's existing owned-Pg context always performs normal
server cleanup after the authority helper is reaped; failed containment cannot
produce success. Process scheduling and syscall latency remain stated limits,
not a real-time guarantee.

The helper is a trusted authority-plane process, **not** an independent reviewer
or the untrusted cognitive worker. Its only invocation is fixed `-I -c` bootstrap
importing this pinned tool's private function, with parent-generated bounded JSON
containing the newly owned `PostgresConfig` and closed options. It is not exposed
as a public CLI option for attaching to an existing database. Use scrubbed env,
fixed local Python argv, closed descriptors and no shell. No production secrets
exist in the envelope. The actual synthesizer remains the existing Seatbelt
component called inside PhasedController.

This additional process is an execution bound, not a new storage or workflow
owner. If root elects the smaller in-process alternative instead, explicitly
change the promised bound to "120-second admission budget plus bounded in-flight
phase and cleanup grace" before implementation; do not silently overclaim it.

## Canonical helper reuse

Reuse imports from `tools/soak_laboratory.py` only for already coherent public
laboratory helpers:

- `public_inputs` for 24 known synthetic observations and the named half baseline;
  it contains no labels in source bytes.
- `wait_after` with actual `utc_now`, monotonic deadline and optional UTC cutoff.
- `fingerprint`/`unchanged` and strict cutoff parser/check helpers.
- `ReportSink` and `BoundedHeartbeat` for bounded append-only records, required
  metadata-before-summary finalization and optional nonblocking stdout.

Do **not** call its `cycle`, `run_loop`, `crash_control` or manually duplicate its
ledger/book orchestration. The imported modules prepend this checkout's source
and tools directories for `-I`; verify actual imported Zero-Day and lifecycle
paths against the pinned tree. No mutable module-level clock replacement in the
real executable path. Tests may use scoped injected fake clocks/constructors;
those results are never labeled native execution.

## Scenario helper sequence

Use one fresh unique schema in the fresh database. Each control has a distinct
mission identity. The helper performs the following for positive then negative:

1. Check both deadlines and enough remaining work for `window_seconds + 6`.
   Generate `mission`, observations, baseline and source bytes with actual UTC
   `now` and future cutoff. Hash the exact public source bytes.
2. Create explicit `SubmissionAuthority`, `ResolutionAuthority`,
   `ScoringAuthority`; construct `PostgresLedger` and `PostgresForecastBook` with
   the identical config/schema; construct `PhasedController` with actual
   `SandboxRunner` and its default actual clock. No mock/unsandboxed fallback.
3. Build `PreparationRequest` from label-free inputs, real dataset hash and named
   baseline. Obtain fresh explicit `laboratory_principals(mission, now=utc_now())`
   and call `prepare` once. Require `FROZEN`, non-null forecast digest, three-stage
   STARTED/SCOUTED/SYNTHESIZED receipt and HELD/UNQUALIFIED labels. A preparation
   `HELD` status is a stopped demonstration, not the expected positive conclusion.
4. Wait until strictly after mission cutoff through `wait_after` with the same
   total monotonic deadline and optional UTC cutoff. Use the returned actual UTC
   as each synthetic outcome's resolution timestamp. Positive outcomes are all1;
   negative outcomes alternate0/1, using the exact frozen baseline case IDs.
5. Build `OutcomeBundle` bound to prepared forecast digest and mission scope, and
   `CompletionRequest`. Obtain **new** explicit phase grants using actual UTC;
   do not reuse the preparation grant mapping. Call `complete` once.
6. Require expected positive `Outcome.HELD` and negative `Outcome.NO_DISCOVERY`,
   all seven ordered stages, actual baseline ID, nonempty evaluations, matching
   preparation/packet definition and forecast digests, canonical outcome digest,
   non-null ledger head and fixed laboratory qualification/certification labels.
   These are receipt admission checks, not a second evaluator implementation.
7. Serialize bounded typed preparation/request/completion/packet identities and
   UTC timings to the helper's output. Parent validates the closed helper record,
   retains actual raw stdout/stderr and appends the scenario record through
   ReportSink. Do not infer real execution from a unit fake helper.

The helper exits0 only after both controls are complete; exceptions stop the
remaining work immediately. No automatic retry, fallback or manufacturing a
successful missing record. Parent accepts exactly two complete ordered scenario
records and helper exit0; extra/truncated/oversized records fail. Preserve count
of fully completed scenarios when the second fails. Raw diagnostic size and line
limits are checked while draining, not after an unbounded `communicate()`.

## Evidence, closure and final success

Parent captures initial Git commit/tree, complete bounded tracked input hashes,
actual source imports, interpreter binary hash/version, dependencies, executed
argv and UTC/monotonic start. Require clean pinned inputs before creating Pg.
Copy/stage verified Pg build only under this clone and preserve its original
manifest with explicit truthful relocation metadata; never claim a copied build
was independently rebuilt.

Retain the fresh cluster and raw server/readiness/lifecycle logs. Final success
requires all of:

- exactly two valid expected scenario receipts; helper reaped with exit0;
- context exits normally and lifecycle2 confirms started/ready, unforced shutdown,
  reaping return0, stopped=true and no faults;
- source and commit/tree unchanged (read-only bounded Git fingerprint check under
  a separate finalization allowance after stopping work; source changes fail);
- required output metadata successfully written **before** the success summary.

No successful summary or terminal stdout until these conditions hold. If required
metadata/report finalization fails, return nonzero; a missing summary is a failed
run, never green. Use exclusive nofollow creation under a nonsymlink worktree
`artifacts` route; reject existing output before truncating anything. The output
cap remains the existing ReportSink contract; no files are silently omitted or
rotated to meet it. Pg data is retained separately from its diagnostic accounting.

Summary: state, reason, completed scenario count, per-control expected outcome,
source commit/tree/input digests, request/forecast/outcome/packet hashes, UTC phase
timings, actual monotonic and wall elapsed, child exit/control status, lifecycle
path/hash, explicit source_unchanged, qualification UNQUALIFIED_LABORATORY,
certification HELD and no predictive-skill/independence claim. Hash-inventory the
small final evidence packet; it is unsigned builder evidence, not attestation.

## Meaningful test plan

Write failing controls first, then implement. Unit test the real parser,
validation, bounded supervisor/protocol handling and receipt admission. Use small
owned helpers for pipe/backpressure/timeout controls; fake clocks or API objects
are labeled contract controls only.

1. Reject NaN/inf/out-of-range/bool option values, malformed/naive cutoffs and
   inadequate remaining work; no server or authority helper starts.
2. Reject dirty/unpinned sources and existing/symlink output without overwrite.
3. Preparation request has no outcomes/resolution fields; dataset hash binds exact
   source bytes; actual baseline case IDs are preserved in completion.
4. Positive and negative control preparation/completion calls are both required;
   completion receives fresh grants and strictly post-cutoff resolution time.
5. HELD/FAILED preparation, wrong final outcome, empty evaluations, mismatched
   forecast/definition/outcome digest, missing ordered stage or altered laboratory
   label makes the driver fail instead of announcing success.
6. UTC jump/monotonic timeout before/during wait or while helper emits no output
   prevents completion/new work; only retained helper is killed/reaped, then owned
   server context cleanup runs. Test an already completed first scenario remains
   counted when the second fails.
7. Full/broken stdout pipe cannot stall mandatory artifacts. Oversized/truncated
   helper JSON, helper exitnonzero or extra records cannot yield green.
8. Server forced containment, unexpected exit, malformed lifecycle or source drift
   after otherwise completed controls cannot yield final success.
9. Required metadata write failure leaves no successful summary, preserving the
   existing fixed publication ordering; existing artifacts cannot be overwritten.
10. Root then executes the actual command in a newly pinned clean clone with
    native Seatbelt/owned Pg access, preserving exact argv, exit, raw output and
    normal child/server closure. It must show both public controls with genuine
    future cutoff/resolution timestamps. This native run is separate from mocked
    unit controls; it does not establish provider-backed work or independent
    sealed evaluation.

## Promotion limits

This demonstration establishes a reproducible executable entrance to the new
phased API. It does not implement independent holdout ownership, authenticated
service identity, licensed sports data, live provider use, paid budget approval,
full Crew dispatch or independent certification. Week-one completion remains
subject to the founder's full acceptance matrix and AEGIS gates. No automatic
merge, deployment or week-two production promotion follows from two synthetic
controls.
