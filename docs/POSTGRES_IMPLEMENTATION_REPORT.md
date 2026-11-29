# Operation Genesis — PostgreSQL laboratory checkpoint

Historical checkpoint. The [current engineering report](GENESIS_ENGINEERING_REPORT.md) records subsequent durable-evidence work.

Observed 2026-11-29 UTC, 2026-11-28 America/Los_Angeles. Restricted offline work remains authorized; production is **NOT_CERTIFIED**. This is an engineering checkpoint, not a claim that eight uninterrupted hours elapsed or that the full platform is complete.

## Exact subject

- Branch: `codex/genesis-implementation`.
- Previous evidence checkpoint: `f825a406ee4780014540a1c5295d6b4c920c9bdf`, tree `3c3dae2a202ff165b0aa5ab8a9125b50ba9abaf3`.
- PostgreSQL implementation: `6f456cb20ccb916ee9dc0cb8e245a7034b56ccd3`.
- First review remediation: `badd71f34ac7b5ec6f9ef0f7640090c430c32294`.
- Final executed/reviewed code: `5b4f75b28c9ca730313fbf00cb17da2ee4382bf4`.
- Final code tree: `e7b1c8e51bf33f0ac35c43b4448c14eb81f5d1e0`.
- The reporting commit adds documentation/evidence only. No push, PR, merge, main modification, production deployment or paid provider call occurred.

The earlier [implementation report](IMPLEMENTATION_REPORT.md) remains a historical snapshot. This checkpoint replaces its PostgreSQL deferral and next-assignment statements; its independent-assurance limitations remain applicable. [Changed paths](../assurance/laboratory-5b4f75b/changed-paths.txt) lists every addition/modification in this lane.

## Implemented and executed

A real, private PostgreSQL 18.7 backend now exercises the existing ledger state machine, event hash chain, idempotency, budgets and pending execution reservations. Qualified static SQL and bound values adapt the shared state-machine owner rather than duplicating its transitions. Transaction and advisory locks serialize registration/reservations and release after client death. Packet and mission identities explicitly record the selected backend; no fallback exists.

The transactional controller-only queue supports idempotent enqueue, concurrent claims, bounded attempts, scoped random leases and matching worker/token/attempt/expiry acknowledgement. Expired work becomes HELD and requires explicit retry. Delivery SUCCEEDED does not certify a discovery. The explicit demonstration dispatches queued work through the five-primitive controller; an operational dispatcher service is not built.

The harness builds on a locally compiled, hash-checked PostgreSQL source distribution. Every invocation creates a fresh owned cluster with TCP disabled. Data and physical sockets remain under worktree artifacts, with a precisely owned private short socket alias. It rejects unowned configuration before application DDL. Ordinary cancellation cleans up setup aliases and stops the exact owned server, including cancellation during detached startup. SIGKILL or host loss cannot guarantee cleanup.

Actual client SIGKILL tests demonstrated committed reservation durability, lock release and uncommitted transaction rollback. A real isolated worker was denied connection to the newly owned PostgreSQL socket while trusted parent queries succeeded before and after.

## Final executed results

| Check | Observed result |
| --- | --- |
| Python 3.12.14 combined suite | 381 tests: 357 unit/contract and 24 PostgreSQL integration; zero failures/errors/skips; exit 0 |
| Python 3.14.4 combined suite | Same 381 tests; zero failures/errors/skips; exit 0 |
| Installed wheel/source comparison | All 17 runtime files match in both environments |
| Ruff / strict mypy | Both exit 0; mypy reports 17 runtime files |
| Core mutation lane | 15/15 caught, clean baselines, `PINNED_CLEAN`, source unchanged, exit 0 |
| PostgreSQL mutation lane | 6/6 caught, clean baselines, `PINNED_CLEAN`, source unchanged, owned server stopped, exit 0 |
| Queue-backed positive fixture | HELD, PostgreSQL backend, delivery SUCCEEDED, identical replay, certification HELD |
| Queue-backed negative control | NO_DISCOVERY, PostgreSQL backend, delivery SUCCEEDED, identical replay, certification HELD |
| Owned instance closure | Final demo/mutation lifecycle records stopped; no retained artifact postmaster PID markers at collection |
| Fresh advisory remediation check | 62 no-server tests passed in a disposable clone; all five original findings addressed |

These fixtures are public synthetic engineering data. They do not demonstrate forecasting skill, novelty, market performance, real model execution or comparative superiority. No paid calls, wagering or external intelligence tools ran.

The earlier AEGIS mutation result remains **66/68**, with separate local supplement evidence. The new 15/15 and 6/6 counts concern Zero-Day builder tests and do not replace that result. An earlier revised root-marker probe survived because another alias check rejected the same input; its raw report remains under `artifacts/postgres-mutations-alias-guard`. The final root-marker-only negative control isolates the intended gate. Setup/type errors were retained as inconclusive rather than counted as kills.

## Review findings and remediation

Reviewer `/root/postgres_final_review` examined disposable pinned clones. It has the same model-family provenance as the builder; it is advisory review, not independent certification.

| Finding | Remediation and verification |
| --- | --- |
| Comma-containing Unix paths become libpq host lists | Reject commas before driver invocation; regression proves zero connection calls |
| SIGTERM bypasses detached-server cleanup | Restored handlers, startup/setup deferral and bounded owned teardown; actual ready/startup cancellation plus pre-server alias regression |
| Unchanged dirty input could appear beside an unrelated Git identity | Both mutation entrypoints reject dirty inputs, compare every input hash to Git blobs and recheck the same commit/tree afterward |
| Ambient integration config could select a running instance | Reject environment and pytest addopts selection; explicit raw invocation must match one nonempty admitted config option |
| Required queue job ID accepted None | Validate every supplied ID before model construction or database access |

Follow-up review also caught a clone-local interpreter assumption in a regression; it now uses `sys.executable`. All five original findings and the follow-up edge cases were resolved at the executed revision. See [advisory record](../assurance/laboratory-5b4f75b/ADVISORY_REVIEW.txt).

## Roadmap state

- Block 00 remains **partial**: canonical manifest/test/mutation/defect evidence exists; complete Crew dispatch, calibration, independent reviewer qualification and certification remain blocked.
- Blocks 1–4 have documented laboratory governance, threat model, contracts and scoring specifications; production authority and independent evaluator ownership remain incomplete.
- Blocks 5–10 now include real private PostgreSQL persistence and a transactional local queue in addition to the earlier isolated runtime/controller/budgets/recovery. Production identity, secrets, deployment and an operational dispatcher remain deferred.
- Blocks 11–15 execute the five deterministic primitives end to end on both explicit laboratory transports. Real provider-backed execution is unperformed; certification is held.
- Blocks 16–20 remain partial: scoring, negative controls, evidence lifecycle and builder hostile/mutation regressions exist; independently owned holdouts, durable semantic knowledge integration and independent qualification do not.
- Blocks 21–40 remain outside this implemented milestone. Five unqualified primitive definitions exist; the 26-role MVP and 330-role expansion are not deployed.

All 24 harness responsibilities and 16 security boundaries remain enumerated in [control coverage](CONTROL_COVERAGE.md); implemented subsets do not convert deferred end-to-end controls to green.

## Provenance and remaining limits

PostgreSQL source SHA256: `441dfae4280cae3e0425e5f876f80559fb0731c140f1aae22b3e5a54d0411bfd`.

Compiled server SHA256: `75d5a0d7371c125bfac0cec40d1585562481d9265577b8a1459963f63db757b4`.

The [build manifest](../assurance/laboratory-5b4f75b/postgres-build-manifest.json) also hashes initdb, pg_ctl and psql. Psycopg 3.3.9 and its matching binary distribution are locked. This is a Unix-only local build without TLS, not a production distribution or independent supply-chain attestation. The host filesystem sandbox required reviewed execution for PostgreSQL shared memory and native isolation tests; the server never enabled TCP.

Same-user host ownership remains trusted. A malicious owner can replace tooling, forge metadata or rechain ledger hashes. Queue IDs/times come from trusted controller code and do not establish authenticated public API authority. The hash chain is not a signed audit trail. Worker limits have the previously documented sampled-memory/scratch limitations. No production tenant/security qualification is claimed.

Canonical AEGIS remains clean at commit `7085b69661fb7e83557f74e0a75b74c7ca9e8e6a`, tree `9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`. Its suite recorded 91 tests with one platform skip; full Crew activation remains unestablished. All 22 installed definitions match the pin, but definitions are not dispatch or qualification proof. No canonical AEGIS files were changed.

## Evidence and next assignment

[Verification manifest](../assurance/laboratory-5b4f75b/verification.json) records exact commands, exit codes, test counts, code identity and wheel matching. Curated raw JUnit, mutation plugin/logs, environment metadata, lifecycle records and packets are under [the evidence directory](../assurance/laboratory-5b4f75b/). Its `SHA256.json` binds those copied artifacts. Full local records, including retained fresh database data, are ignored under `artifacts/final-5b4f75b/`; its separate hash inventory covers 2,951 files before that inventory was written.

No routine founder decision was needed. Before a live/independent phase, the unresolved decisions are: approved provider identity and spending ceiling; licensed timestamped domain data and independent holdout owner; distinct validator/signer and bounded full-Crew calibration authority; branch publication/CI budget; and a separately authorized production deployment environment. No existing database will be reused implicitly.

Recommended next assignment: protected reviewer dispatch and independent calibration with a designated evaluator owner, followed by the first explicitly authorized real-data/provider mission. Keep assurance and production certification held while those gates remain unsatisfied.
