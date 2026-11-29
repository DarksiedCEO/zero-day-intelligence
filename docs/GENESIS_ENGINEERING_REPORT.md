# Operation Genesis — engineering checkpoint

Historical checkpoint. The [forecast-freezing report](FORECAST_BOOK_REPORT.md) records subsequent work during the next authorized window.

Restricted offline laboratory implementation is working and tested. Production remains **NOT_CERTIFIED**. This checkpoint does not claim eight uninterrupted hours elapsed, completion of the 40-block platform, predictive skill or independent assurance.

## Exact revisions

| Subject | Commit | Tree |
| --- | --- | --- |
| Intake | `59850a7ab3a047c400488bb5adaf949a622b1205` | `90b02e12615efcea028402396ac116874fcad0f0` |
| Previous PostgreSQL evidence checkpoint | `84cc45754b6f810d4b4346717fff3bd4f7f69dc8` | `100095ffbf621e7b380e3c8ea17a909f652d6eb1` |
| Durable evidence implementation | `53cc2d766e6629a6a7f489d7a9a01035a8774512` | `ec4e3e4bb4cf9b759ba03d1f4f3398c8c04f7042` |
| Final executed and reviewed code | `f698af66abfe2dcd3f1e31c18ba09d19862fd5ad` | `756dc475ad3da513a90016cd6dfee081192dae6d` |

All work remains on local `codex/genesis-implementation`. Reporting commits add documentation and preserved artifacts only. No push, PR, main change, merge, force push, deployment or paid provider call occurred. Canonical AEGIS was not modified. [Changed paths for this lane](../assurance/laboratory-f698af6/changed-paths.txt), [prior PostgreSQL changes](../assurance/laboratory-5b4f75b/changed-paths.txt) and the [first implementation report](IMPLEMENTATION_REPORT.md) retain the earlier history.

## Working implementation

The engine executes Scout → Synthesizer → Experimenter → Adversary → Arbiter with strict typed contracts, deterministic authorization, bounded budgets and a durable state machine. The actual cognitive subprocess is isolated by macOS Seatbelt, without labels, credentials, network access, repository reads, forking or parent process information. Startup proof is mandatory; unavailable isolation holds execution. Public synthetic positive and negative missions run end to end, replay identically and retain held certification.

Both explicit SQLite and private PostgreSQL laboratory mission ledgers preserve stages, reservations, idempotency and corruption checks. The PostgreSQL controller-only queue adds atomic claims, scoped expiring leases, bounded attempts, explicit retries and held ambiguous work. SIGKILL client regressions preserve committed reservations and roll back uncommitted changes. Handled server harness cancellation stops only its newly owned instance and removes its private alias; SIGKILL/host loss cannot guarantee cleanup.

The new `PostgresEvidenceLedger` closes the in-memory-only persistence gap with a standalone tenant operation journal. It replays through the existing evidence transition owner, retains actual source bytes/spans and lineage, and atomically maintains a sequence/hash/byte head. Retractions and terminal descendants survive reopen and an owned server restart. Tail loss, corrupt or incompatible history, unauthorized mutations and unsupported semantic promotions fail closed. A 1 MiB source/full-span roundtrip and an exact event 192 bytes below the 4 MiB cap both execute successfully; oversized collections fail without changing journal, head or evidence state.

This is a standalone evidence API, not automatic semantic memory or packet reclassification. Its limits are 1,024 events and 16 MiB of encoded operation/result/digest bytes per tenant, with 4 MiB per event. Database/index overhead is additional. A malicious host/database owner can rewrite the journal and head; signed independent anchors and production access control remain deferred.

## Final executed evidence

| Check | Result at final code revision |
| --- | --- |
| Python 3.12.14 | 409 tests: 363 unit/contract, 46 real PostgreSQL integration; zero failures/errors/skips; exit 0 |
| Python 3.14.4 | Same 409 tests; zero failures/errors/skips; exit 0 |
| Installed package comparison | All 18 runtime files match source in both environments |
| Ruff / strict mypy | Exit 0; mypy covers 18 runtime files |
| Core builder mutations | 15/15 caught; original 13 retained; clean baselines and pinned inputs; exit 0 |
| PostgreSQL builder mutations | 9/9 caught: original six ledger/queue plus evidence authority, digest and event-cap defects; exit 0 |
| Positive synthetic packet | HELD, PostgreSQL backend, queue delivery SUCCEEDED, identical replay, certification HELD |
| Negative synthetic packet | NO_DISCOVERY, PostgreSQL backend, queue delivery SUCCEEDED, identical replay, certification HELD |
| Final advisory remediation | Three formerly failing regressions and 49 existing no-server tests passed; decoder trace reaches the intended rejection |
| Owned database closure | Final demo/mutation records stopped; no artifact postmaster PID markers at collection |

Exact arguments, exit codes, test counts, code identity and wheel matching are in [verification.json](../assurance/laboratory-f698af6/verification.json). Both [3.12](../assurance/laboratory-f698af6/environment.json) and [3.14](../assurance/laboratory-f698af6/environment314.json) manifests record actual interpreter versions and binary fingerprints, locked dependencies and source hashes. These local inventories are not SBOM attestations.

The original AEGIS suite result is separate: 91 tests with one platform skip. Its original mutation result remains **66/68**, with both survivors reproduced and a separate Zero-Day supplement. Neither the 15/15 nor 9/9 builder count replaces that result. Earlier failed/inconclusive mutant setup attempts and the redundant alias-guard survivor remain retained locally; none was silently counted as a successful detection.

## Review and defects

Fresh advisory reviewers examined disposable pinned clones. `/root/postgres_final_review` resolved the five earlier persistence findings: libpq host-list paths, cancellation cleanup, dirty-source attribution, ambient database selection and null job IDs. Follow-up addopts/setup/interpreter-test defects were also fixed.

`/root/durable_evidence_review` found two API defects and one test-coverage gap at `53cc2d7`: invalid scope errors were flattened into ordinary evidence denial; a fixed size estimate rejected a valid near-cap event; and the unknown-operation fixture failed on a stale head before reaching the decoder. Regression-first fixes preserve `PostgresScopeError`, use a lower-bound preflight followed by exact transactional admission, and construct a fully consistent forged journal fixture that reaches the decoder. All were confirmed resolved at `f698af6` with raw reviewer JUnit/logs preserved.

A separate `/root/proof_inventory_review` checked the previous checkpoint: 265 tracked artifact hashes, source bindings, both 381-case suites and all 21 mutation baselines/detections were consistent. It noted that the older bundle lacked a second interpreter fingerprint and raw proof for its reviewer-reported 62-test run. The current bundle records both interpreter fingerprints and preserves raw final reviewer runs. Historical narrative attestations remain narrative attestations.

These identities share the builder's model-family provenance. They are advisory examination, not distinct qualified assurance credentials, E4/E5 evidence or certification. Reviewers did not run the live PostgreSQL integration; those results are builder evidence. No fabricated specialist activation or self-certification occurred.

## Roadmap and assurance state

| Scope | Actual state |
| --- | --- |
| Mission and architecture handoff | Both supplied specifications committed with provenance |
| Block 00 | Partial: pin/manifest/tests/mutations/A1–A3 evidence recorded; independent dispatch/calibration/isolation gates remain held |
| Blocks 1–4 | Laboratory constitution, authority matrix, threat model, contracts and evaluation specifications present; production governance incomplete |
| Blocks 5–10 | Tested isolated runtime, policy, controller, budgets, SQLite/PostgreSQL ledgers, local queue, evidence journal and recovery; production identity/secrets/service operation deferred |
| Blocks 11–15 | Five deterministic primitives and bounded exploration/experimentation execute; real-provider and certification stages held |
| Blocks 16–20 | Scoring, negative controls, source/span lineage, durable retraction and hostile/property/mutation regressions implemented; independent holdouts, semantic qualification and automatic knowledge integration incomplete |
| Blocks 21–40 | Five unqualified primitive definitions only; 26-role MVP, 330-role expansion and ecosystem/domain services are not deployed |

All 24 harness responsibilities and 16 boundaries remain enumerated in [control coverage](CONTROL_COVERAGE.md). Laboratory subsets do not certify full controls. No material master-plan conflict was silently resolved by changing its scope; conservative local decisions and discovered defects are in [the engineering ledger](ENGINEERING_DECISIONS.md).

Canonical AEGIS remains pinned at commit `7085b69661fb7e83557f74e0a75b74c7ca9e8e6a`, tree `9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`. All 22 installed Crew definitions match the pin, but full actual dispatch, calibration and independent reviewer qualification remain unestablished. Installed Claude Bash access is not isolated qualification. The new worker sandbox is executable laboratory evidence, not a full provider-backed Crew integration. A1/A2/A3 probe outcomes remain documented in [Block 00](../assurance/block00/README.md); no canonical remediation was made without authority.

## Remaining blockers and next assignment

The unresolved gates require a designated independent validator/signer, an isolated qualified full-Crew dispatch path, an independent holdout owner, approved licensed domain data and explicitly authorized provider credentials/budget. Sports forecasting remains proposed; no real-data mission, wagering, paid model call, comparative superiority or predictive-skill claim is made. CI remains configured but unexecuted remotely. Publication and CI spending require separate authority.

Consolidated founder decisions for later:

1. Provider identity, permitted credentials and concrete spending ceiling, or continued offline-only work.
2. Licensed timestamped domain data and independent holdout/evaluator ownership.
3. Distinct validator/signer and authority for bounded full-Crew calibration.
4. Branch publication and remote CI budget.
5. Separately authorized production environment; no existing database will be adopted implicitly.

Recommended next assignment: protected reviewer dispatch and independent calibration, then the first authorized real-data/provider mission. Production certification stays NOT_CERTIFIED until those gates are satisfied.

Curated proofs are under [assurance/laboratory-f698af6](../assurance/laboratory-f698af6/), bound by its SHA256 inventory. Full local records remain ignored under `artifacts/final-f698af6/`; its separate inventory covers 3,056 files before that inventory was written. Retained database data are synthetic and belong only to freshly owned test clusters.
