# Week-one acceptance map — source inspection advisory

Subject: `DarksiedCEO/zero-day-intelligence`, branch
`codex/genesis-implementation`, commit
`d9f95171ffc528ac08f29e0a60419f33776e034d`, tree
`e401ab0be218eee11c7fbc93c8ffd5144be47d30`.

Producer: `/root/week_one_acceptance_map`, same-family advisory explorer.
This is source inspection plus inspection of existing local reports; no tests,
providers, calibration seeds, hidden holdouts or PostgreSQL instances were run
by this reviewer. It is not independent reproduction or certification.

HEAD was pinned and the tracked worktree was clean at opening. The local name
`origin/codex/genesis-implementation` does not resolve; a narrow fetch refspec
can explain that. The coordinator must use an actual `git ls-remote` before
asserting present remote equality. This observation does not contradict the
earlier successful push receipt.

## Evidence actually inspected

- `artifacts/precommit-native-all.xml`: 655 testcase elements, zero failures,
  errors or skips. SHA-256
  `57dc35d52499910bc511a979a57652a17bb2971e56bb88297d65514cf41f76af`.
- `artifacts/precommit-current-unit.xml`: 551 testcase elements, zero failures,
  errors or skips. SHA-256
  `c3120ef160d4e6eed96cc77e9bf002be763f80b309d68ed80c6700eca9a65c5e`.
- The earlier restricted native profile remains a real failure artifact:
  `artifacts/precommit-current-postgres.xml` has 104 cases, eight failures and
  96 setup errors, SHA-256
  `44868b03b1faeb3ce1adb11f6223c7aa2a8789d92b67a528630a76d0fd435933`.
  The coordinator traced this to denied `shmget` and preserved a subsequent
  authorized native run rather than removing the failing tests.
- `docs/DEVELOPMENT_CHECKPOINT_2026-11-29.md` records commands, Python 3.12
  scope, lint/type results, pending soak and new mutation execution.
- `assurance/block00/README.md`, `docs/AEGIS_MUTATION_GAPS.md`,
  `docs/MUTATION_CALIBRATION.md`, `docs/FORECAST_BOOK_REPORT.md` and
  `docs/CONTROL_COVERAGE.md` were read as historical attributed records.
  Their old execution counts/revisions are not transferred to this subject.

Raw JUnit observation confirms recorded counts, not test-run authenticity,
reviewer independence or exact source binding by itself. Fresh source-bound
execution and identity manifests remain the coordinator's execution task.

## Every week-one acceptance criterion

| Mission criterion | Concrete implementation and tests | Present scope / gap |
| --- | --- | --- |
| Executable end-to-end discovery loop | `src/zero_day/controller.py:109` and stages at `:250-288`; `tests/test_controller.py::test_five_stages_run_in_isolation_and_repeat_idempotently`, `test_negative_control_has_no_discovery`; `integration/postgres/test_controller.py` | Executable public-synthetic loop on SQLite and real private PostgreSQL. Fixed deterministic scalar hypotheses, not live discovery/research or predictive skill. The new soak driver is committed but no successful native soak is claimed at this pin. |
| Real provider identity and artifact hashes where live execution is authorized | `controller.py:35-57`, `registry.py:78-125`; fixed adapter `deterministic-local-v1`, runtime/source/definition/registry digests; `tests/test_registry.py` recomputes primary hashes | Live execution is not authorized/configured. No actual provider request/response, model version, paid-call receipt or provider qualification. This conditional criterion is held, not met by a local adapter label. |
| Deterministic authorization | `policy.py:32-61`, principal/capability/scope/expiry revalidation; `controller.py:212-218`; `tests/test_policy.py`, controller denied-principal test | Library-level default deny is implemented for trusted controller inputs. Identity labels and caller-supplied clock are not authentication, revocation or externally signed delegation. |
| Bounded budgets, recursion and retries | `contracts.py:21-28` caps steps32/candidates8/generations3/counterqueries3; `ledger.py:325` durable reservation; queue attempt1..3, lease1..120, explicit recovery/retry; `isolation.py:60-64,208-212` and polling limits; ledger/queue/isolation tests | Fixed workflow does not recurse. Stage/candidate and worker resources are bounded; no actual monetary-budget reservation or live pricing. RSS/aggregate scratch are sampled thresholds, not instantaneous quotas. Database/storage overhead and trusted controller resources need separate bounds. |
| No privilege escalation | `isolation.py:185-203` deny-default, process-info/sysctl/network denial, scrubbed env; `isolated_synthesis.py:40-65` mandatory proof/staged worker/read_roots=[]; actual canary/network/fork/parent signaling/hardlink/Unix-DB denial tests | Demonstrated restricted macOS worker boundary only. It does not prove all host-native attacks, production tenants or independent reviewer isolation. Runtime/host/controller remain trusted; there is no unsandboxed fallback. |
| Generating agents cannot assign trusted evidence classifications | Worker contract only emits hypotheses; `isolated_synthesis.py:68-83` closed envelope; `evidence.py:16-19,58-76` exact retained in-process authority, no imported caller-built records; `tests/test_evidence.py`, worker extra-authority rejection | Actual process boundary keeps authority objects from cognitive worker. An arbitrary Python caller executing inside trusted controller can create/introspect all roles; this is not distributed identity or semantic qualification. Evidence remains a standalone API, not automatic factual memory integration. |
| Sealed evaluator outside worker-readable storage | Cognitive input at `isolated_synthesis.py:43-61` excludes outcomes and stages standalone worker; fixtures denied by Seatbelt. `PostgresForecastBook.frozen()` at `postgres_forecast_book.py:306` selects forecast-only columns. Role checks at `:99-109`; tests assert no outcome-column transfer | Partial laboratory separation, not independently owned sealed evaluation. The same controller owns outcomes, DB configuration and submission/resolution/scoring objects. `Controller.run` receives all `EvaluationCase` labels before synthesis and hashes them into definition at `controller.py:148-155`. Public fixtures and object/module separation cannot establish independent holdout secrecy. No qualified independent owner or isolated provider-backed reviewer is established. |
| Named baseline comparison | `controller.py:44` names provided-cutoff-probabilities; `evaluation.py:80-124` nonempty Brier/log loss; forecast book freezes named baseline with candidates; evaluation and forecast-book tests | Mathematical public-synthetic baseline comparison exists. Cutoff-time market data, conventional statistical baseline, human/frontier/tool-enabled/multi-agent comparative studies, uncertainty and calibration-error estimates are absent. |
| Explicit UNKNOWN, HELD and FAILED outcomes | `contracts.py:73-77`; controller policy/sandbox/budget/corruption outcomes at `:290-307`; `primitives.py:161-180` UNKNOWN/NO_DISCOVERY/HELD; `tests/test_primitives.py::test_empty_results_produce_unknown`, controller negative/failure tests; CLI distinct nonzero handling | Supported for the fixed laboratory paths. Every packet has literal HELD certification. No search/provider path exists yet, so a modeled enum is not proof of future source-failure behavior. |
| Recovery without skipping required gates | `ledger.py` ORDER/TERMINAL, validated history, pending reservation/finalization; controller `:222-249` replays/terminates abandoned work; queue expiry holds then explicit bounded retry; client-SIGKILL tests in `integration/postgres/test_recovery.py`, `tests/test_ledger.py`; evidence reopen/restart tests | Durable local cases exist; suppressed/deferred writes/readbacks and compound recovery have regressions. Not exhaustive kill-at-every-stage, full-host death, external-side-effect exactly-once execution or general dispatcher recovery qualification. No automatic ambiguous redelivery is claimed. |
| Reproducible intelligence packet | `controller.py:35-57,164-185` source/definition/code/runtime/registry/ledger identities; `cli.py:82-91` fsynced temporary then replace; SQLite/PostgreSQL replay tests; committed older evidence inventories | Public-synthetic packet/replay works. Content hashes are not signed attestations, source truth/license proof or malicious-DB-owner protection. Final current-source evidence packet and fresh full mutation/soak results are still being assembled. |
| Independent hostile examination | Existing advisory clone reviews, negative/property/mutation tests and Block00 artifacts; actual new review assigned separately | Same-family builder/advisory reproduction is not E4. Full22 Crew actual dispatch, calibration, isolation, independently owned holdouts and distinct signer remain unresolved. No independent certification can be inferred from 655 passing tests. |

## Day-by-day target accounting

| Day | Evidence-bearing subset | Remaining acceptance work |
| --- | --- | --- |
| 1: inventory and Block00 | Handoff/provenance, pinned canonical AEGIS commit/tree, manifest/test/mutation/A1-A3 records and matching22 definitions are preserved in `assurance/block00`. Original91 tests include1 explained platform skip; original mutations66/68 remain unchanged | Full actual specialist dispatch and calibration, protected reviewer environment and independent assurance availability. Two original survivors have honest supplemental guard/equivalence accounting, not fabricated68/68. |
| 2: constitution, matrix, threat model, contracts/evaluator specs | `docs/CONSTITUTION.md`, `AUTHORITY_MATRIX.md`, `THREAT_MODEL.md`, `EVALUATION.md`; immutable strict Pydantic contracts and tests | Production policy/identity and independent evaluator ownership deferred. Update lifecycle documentation drift noted below. |
| 3: runtime/auth/context/budget | Actual Seatbelt isolation and denied worker capabilities; scoped authorization; durable reservation and bounded runtime tests | Reviewer/fullCrew environment is separate from worker sandbox; sampled resources are not absolute quotas. No production secret manager or monetary authority. |
| 4: five primitives/state machine | `primitives.py`, isolated worker, controller and canonical ledger implement and test each fixed stage | No live research/provider, general experiment sandbox, semantically qualified adversary or certification stage. Registry remains exactly five UNQUALIFIED_LABORATORY records. |
| 5: evidence/sealed evaluation/baselines/failures | Durable evidence journal, lineage/retraction, frozen forecast book, scoring, explicit outcomes, failure/recovery tests | Book is not integrated into label-free phased Controller; independent ownership/sealing and comparative/uncertainty evaluation are open. |
| 6: real provider mission if authorized | Offline synthetic fallback is explicitly permitted and labeled | No credentials/budget/data approval, so no live mission should be invented. Founder availability/authorization is required before paid/provider/domain promotion. |
| 7: independent reproduction/hostility/remediation/evidence packet | Many executable negative, property, mutation and actual local OS/DB cases; revisions and older curated hashes preserved; new pinned review/soak/mutations in progress | Independent qualified identity/environment/signer and exact-current final packet remain open. Certification stays held. |

## Safe next offline engineering blocks

These can advance without waiting for paid calls or independently owned data;
none silently closes the outstanding assurance gates.

1. **Block16/controller integration:** Add a versioned label-free mission
   definition and explicit prepare/freeze/resolve/complete API using the existing
   forecast book. Freeze before cutoff, expose no outcomes to preparation, use
   fresh phase authorization, resume without redispatch, reject changed
   definitions/resolution digests, and hold an absent freeze after deadline.
   Preserve legacy one-shot definition compatibility; do not add a global FROZEN
   stage that invalidates old histories. This yields meaningful new integration
   evidence while independent holdout ownership remains explicitly open.
2. **Blocks17-19 evidence integration:** Bind packet claims to existing durable
   source/span/parent receipts and invalidate dependent packets on retraction.
   Keep semantic support, COMPUTED/REPLICATED promotions and independent signing
   held until legitimate receipts/qualified authority exist.
3. **Block20 qualification infrastructure:** Define versioned qualification
   requests, immutable test/version/artifact bindings and suspension on mismatch;
   public negative controls only. Do not create successful qualification records
   from synthetic data or a self-owned evaluator. A structurally complete registry
   can truthfully remain UNQUALIFIED.
4. **Blocks9-10 durable phased dispatch/recovery:** Extend actual kill-point
   tests across freeze/resolve/complete and queue acknowledgement, retain held
   ambiguous work, and ensure no reservation/lease duplication or skipped gate.
   No production service or external exactly-once claim is needed.
5. **Week-two preparation:** Strict offline domain-ingestion manifests can
   require source license/cutoff/baseline/retention provenance and reject missing
   fields, without acquiring unapproved data or pretending supplied claims are
   authenticated. Public fixtures can exercise rejection and chronology only.

## Gates needing distinct authority or external provision

- Independent validator and certification signer with actual separate identity,
  credentials, environment and ownership; fullCrew dispatch/calibration under
  enforced access controls that cannot read answer keys or hidden holdouts.
- A designated independent holdout/evaluator owner. Builder/controller-created
  role objects or a filesystem folder are insufficient.
- Approved provider/model identity, credentials, permitted egress and explicit
  spending ceiling before any live/paid calls.
- Licensed timestamped domain dataset, cutoff market/statistical baseline data,
  retention/IP requirements and domain approval before promotion.
- Production runtime/tenant/RLS/secret-manager/deployment authority and independent
  safety qualification. No acceptance-matrix row authorizes deployment/merging.

## Documentation drift to correct

At this pin, `docs/THREAT_MODEL.md` says a changed PostgreSQL ownership marker
refuses shutdown. LifecycleV2 intentionally signals/reaps the already retained
owned child despite marker corruption, records the fault, and refuses unsafe
filesystem cleanup. `docs/CONTROL_COVERAGE.md` boundary15 also retains older
marker-bound-shutdown wording. This is documentation drift, not a claim the new
retained-child implementation targets unrelated processes.

## Conclusion

The restricted offline laboratory milestone has substantial executable coverage.
The complete founder-defined week-one process is **not yet complete**: sealed
independent evaluation, realprovider conditional execution and independent
assurance cannot be satisfied by local test totals. Week-two offline engineering
can proceed on the explicit independent lanes above without claiming promotion
or waiving those gates.
