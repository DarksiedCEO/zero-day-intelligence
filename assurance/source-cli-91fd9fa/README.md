# Finite source laboratory CLI evidence

At `91fd9fa`, the finite CLI completed its two public synthetic controls on both Python 3.12 and 3.14. Each interpreter recorded two worker returns, fourteen passing startup checks, 48 resolved case observations and two seven-event mission histories. The positive control yielded HELD and the negative yielded NO_DISCOVERY. Both remained unqualified laboratory results. The complete unit profile passed 1,120 tests on each interpreter. [Verified run counts and digests](checks.json)

| Revision and run | Original completion | Time | Retained evidence |
| --- | --- | --- | --- |
| `6accfbf`, Python 3.12 CLI | Parent observed session 26007 exit 0 | 23.327 s recorded before publication | [Summary](raw/cli/source-baseline312/summary.json) |
| `fa3ea84`, Python 3.12 CLI | Parent observed session 74991 exit 0 | 22.475 s through child wait | [Supervisor](raw/operations/verification-fa3ea84/source-fixed312-supervisor.json) |
| `91fd9fa`, Python 3.12 CLI | Child exited 0 in parent-observed session 23722 | 22.754 s through child wait | [Supervisor](raw/operations/verification-91fd9fa/source-final312-supervisor.json) |
| `91fd9fa`, Python 3.14 CLI | Child exited 0 in the same session, which exited 0 | 22.717 s through child wait | [Supervisor](raw/operations/verification-91fd9fa/source-final314-supervisor.json) |
| `91fd9fa`, Python 3.12 full unit | Parent observed session 31108 exit 0 | 152.156 s through child wait | [Unit summary](raw/unit/312/summary.json) |
| `91fd9fa`, Python 3.14 full unit | Parent observed session 22558 exit 0 | 155.062 s through child wait | [Unit summary](raw/unit/314/summary.json) |

Both full unit JUnits contain 1,120 testcase elements, with zero failures, errors and skips. The supervisor summaries preserve profile 3, argv, selected environment, child exit and reap, 104 checked input file hashes and all 28 regular installed runtime hashes. The older direct CLI run retained its internal time before publication. Its complete parent elapsed time is unavailable. [Python 3.12 JUnit](raw/unit/312/junit.xml) · [Python 3.14 JUnit](raw/unit/314/junit.xml)

## Export verification

Curation checked the actual stream, heartbeat and summary bytes from all four CLI runs. The original direct run retained 281,200 cycle bytes. Its post-run recomputation verifies that particular stream. Its CLI predates the final stream-integrity guard. The `fa3ea84` run retained 281,201 bytes and matches its stream receipt. The silent-metadata-write issue still existed at that revision. At the fixed revision the Python 3.12 stream contained 281,201 bytes and the 3.14 stream contained 284,629 bytes. Both had two records and matching SHA-256 receipts. [Baseline recomputation](raw/operations/pinned-verification/baseline312-recomputed.json) · [Intermediate recomputation](raw/operations/verification-fa3ea84/fixed312-metadata-recomputed.json) · [Final recomputation](raw/operations/verification-91fd9fa/recomputed.json)

For each recorded control, curation reparsed all six typed exports, verified their hashes, recomputed the seven ledger event hashes, checked the historical packet against the original, and recomputed the canonical score from the frozen forecast and resolved outcomes. The complete ordered worker hypotheses matched the stored synthesis checkpoint. The worker input and reply digests, per-record source body hashes and startup-control results also matched. Each definition was recomputed using its retained producer build and exact preparation. Full loop elapsed time includes more than the two child worker executions. [Python 3.12 cycle records](raw/cli/source-final312/cycles.jsonl) · [Python 3.14 cycle records](raw/cli/source-final314/cycles.jsonl)

The parent’s first cross-runtime recomputation exited 1 when it used a Python 3.12 reader’s current build to reproduce the Python 3.14 definition. The correction used each producer’s recorded runtime identity with the verified code and registry digests. The original CLI child had exited 0. These are distinct execution and recomputation outcomes. [Original failed verification](raw/operations/verification-91fd9fa/recompute-initial-attempt.json)

## Publication defects and fixes

- The original `5fb5c7f` review found that altered or empty cycle evidence could accompany a COMPLETED report, a failed clock observation after publication could contradict the committed result, and the raw worker comparison omitted statements and observation IDs. The reviewed runtime and CLI match the `6accfbf` baseline. [Original review](raw/reviews/source-cli-5fb5c7f-review/review.md)
- At `fa3ea84`, real local sink controls confirmed rejection of altered cycle streams, correct handling of optional terminal diagnostics and comparison of complete typed worker claims with the stored checkpoint. A separate simulated silent one-byte storage fault still let the staged summary or heartbeat differ from the intended bytes. The healthy native run at this revision produced consistent files. [Intermediate review](raw/reviews/source-cli-fa3ea84-review/review.md) · [Silent storage fault observations](raw/reviews/source-cli-fa3ea84-review/metadata-fault.json)
- At `91fd9fa`, the sink compares both mandatory metadata files with the intended serialized bytes before exclusive publication. The same two injected faults each produced exit 1 and left the terminal summary absent. The healthy control succeeded. [Fixed review](raw/reviews/report-sink-91fd9fa-review/review.md) · [Closure controls](raw/reviews/report-sink-91fd9fa-review/result.json)

All review inventory entries verified. The builder history also retains failures, including a file named `source-cli-review-first-green.txt` whose actual result was 15 failed and 76 passed. The later shared regression logs report 179 passes per runtime at the cycle-stream fix and 182 passes per runtime at the metadata fix. [Intermediate failed run](raw/builder-controls/source-cli-review-first-green.txt) · [Metadata RED](raw/builder-controls/report-sink-metadata-red.txt) · [Python 3.12 regression](raw/builder-controls/report-sink-metadata-green.txt) · [Python 3.14 regression](raw/builder-controls/report-sink-metadata-green314.txt)

## Mutation results at fa3ea84

The core campaign killed 31 of 32 mutations and exited 1 in session 75745. The PostgreSQL campaign killed 42 of 44 and exited 1 in session 84576. Both reports record `PINNED_CLEAN` and unchanged source. Curation verified 104 original file hashes in each report, the mutation descriptions, targeted source hashes before and after each listed edit, detector hashes, and 760 baseline/mutant output hashes. Both campaigns’ baseline detector runs returned 0. [Core report](raw/mutations-fa3ea84/core/report.json) · [PostgreSQL report](raw/mutations-fa3ea84/postgres/report.json)

| Catalog entry | Recorded classification |
| --- | --- |
| Core `ledger-budget-ignored` | INCONCLUSIVE |
| PostgreSQL `queue-expiry-automatic-redelivery` | INCONCLUSIVE |
| PostgreSQL `evidence-append-event-cap-ignored` | SURVIVED |

These campaigns exercised the 28-module subject at `fa3ea84`. The earlier `05528c6` campaign exercised a 27-module runtime. Neither provides mutation execution at the final sink revision.

## Provenance and scope

The 28 files under `src/zero_day` match across `5fb5c7f`, `6accfbf`, `fa3ea84` and `91fd9fa`. The CLI and shared sink under `tools` changed across these revisions. Each CLI summary records 42 input file hashes plus 28 installed runtime files, verified against its own revision. Both currently installed regular packages in the pinned execution clone were also compared with the source during curation. Fresh environment manifests matched 102 files per runtime. Fresh strict mypy on `src` and Ruff on the named source, tools and tests passed. The earlier two-tool mypy invocation reported 17 errors elsewhere in the shared tool, outside the report sink. Its original diagnostics remain available. [Fresh checks and commands](fresh-static/provenance.json) · [Retained two-tool mypy diagnostics](raw/builder-controls/source-cli-review-mypy.txt)

Each of the four CLI runs and the separate PostgreSQL mutation campaign recorded one normally reaped, unforced PostgreSQL 18.7 server process. Raw lifecycle and diagnostic logs accompany each run. The copied build manifest preserves its original server path. Curation matched the four binary digests in that manifest to the binary directory used by the recorded server commands. [As-found PostgreSQL manifest](raw/postgres/copied-manifest.json) · [Final 3.12 lifecycle](raw/cli/source-final312/server/lifecycle.json) · [Final 3.14 lifecycle](raw/cli/source-final314/server/lifecycle.json)

This packet covers finite public controls on one host. It supplies no completed SourceSoak run, independent certification, hidden evaluation or production qualification. Curation performed offline artifact recomputation, hash comparisons and static checks. Existing suites, mutation campaigns and databases were not rerun. Database contents, binaries and bytecode are excluded. [Raw-source map](raw-sources.json) · [Packet inventory](inventory.json)
