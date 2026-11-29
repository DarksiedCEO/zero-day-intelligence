# Source completion at df8faaf

At commit `df8faaf3ff384329e3fe47c9719cc537accb095d`, both complete unit runs passed 1,087 tests. Both selected PostgreSQL runs passed 287 tests across twelve files, including 47 source-completion cases per runtime. The four version-3 supervisor summaries record child exit 0, successful reap and the elapsed time through wait. All five pytest runs below have zero failures, errors and skips. Curation counted the individual JUnit testcases and checked the hashes of the recorded outputs. [Run counts, selectors and source hashes](checks.json)

| Revision and profile | Runtime | Passed | Child wait | Original completion evidence |
| --- | --- | ---: | ---: | --- |
| Original `4fc2a1e`, source-completion PostgreSQL file | Python 3.12 | 39 | Direct pytest | Parent observed session 35195 exit 0. [JUnit](raw/baseline-4fc2a1e/native-completion312.xml) |
| Fixed `df8faaf`, full unit | Python 3.12 | 1,087 | 151.871 s | Parent observed session 24573 exit 0. [Summary](raw/runs/unit-312/summary.json) |
| Fixed `df8faaf`, full unit | Python 3.14 | 1,087 | 154.813 s | Parent observed session 16221 exit 0. [Summary](raw/runs/unit-314/summary.json) |
| Fixed `df8faaf`, selected PostgreSQL | Python 3.12 | 287 | 18.951 s | Parent observed session 48561 exit 0. [Summary](raw/runs/selected-postgres-312/summary.json) |
| Fixed `df8faaf`, selected PostgreSQL | Python 3.14 | 287 | 17.798 s | Parent observed session 84476 exit 0. [Summary](raw/runs/selected-postgres-314/summary.json) |

The fixed native cases exercise joint book and mission writes, deferred effects, standalone resolution refusal, exact replay, lost responses, retraction ordering and expired grants. The two runtime totals describe separate executions of overlapping tests. The unit profile and native selection have separate JUnits. [Python 3.12 native cases](raw/runs/selected-postgres-312/junit.xml) · [Python 3.14 native cases](raw/runs/selected-postgres-314/junit.xml)

## Review findings and fix verification

The original same-team review found two P2 issues at `4fc2a1e`. The standalone packet parser accepted a terminal hash that differed from the four canonical ledger events. On both live and historical terminal reads, the service called the scoring owner after a lock wait and rechecked the grant afterward. The final check still protected packet return. Its positive call-order probe used valid synthetic grants and recording storage substitutes. [Original review](raw/reviews/original-4fc2a1e/review.md) · [Observed call order and hash discrepancy](raw/reviews/original-4fc2a1e/results.json)

Revision `3b7ab46` added suffix reconstruction. The fixed revision also checks terminal replay grants after the locks, before reconstructing the decision and before rescoring. Completed preparation reads check authority before verifying terminal stages. Pure fix verification independently constructed seven canonical events from synthetic preparation, typed outcomes and actual scoring functions for both HELD and NO_DISCOVERY. Both resulting packet heads passed. In each case changing just the head, checkpoint or definition was rejected. The fixed pure completion file passed all 40 cases, including nine grant-expiry controls. [Fixed review](raw/reviews/fixed-df8faaf/review.md) · [Positive heads and scores](raw/reviews/fixed-df8faaf/positives.json) · [Pure JUnit](raw/reviews/fixed-df8faaf/tests.xml)

The packet verifies the four-event suffix starting from the supplied checkpoint and definition. A well-formed alternative build declaration can retain the same suffix. The fixed parser enforces the producer’s runtime spelling. Verifying the declared runtime, code and primitive registry requires the original preparation and trusted build evidence. The retained probes demonstrate this distinction at the original and intermediate revisions. The fixed closure rechecks the documented behavior. [Build metadata review](raw/reviews/offline-build/review.md) · [Intermediate results](raw/reviews/offline-build/3b7ab46.json)

The packet preserves the original failing behavior through the pinned reviewer probe and its results. Standalone builder red-test outputs were unavailable for curation.

## Source and environment

The original tree was `1220b1430da0c6c593238e8958df3621ac222da2`. Its native Python 3.12 installed-module record contains 28 hashes that match its Git blobs. Original static session 1031 exited 0 as observed by the parent. The two manifests each matched 100 source, test and tool entries. [Original installation record](raw/baseline-4fc2a1e/installed28-before-advance312.json) · [Original environment](raw/baseline-4fc2a1e/environment312.json)

The fixed tree was `11c7ddb9601e27865671d861fe5199fdef076d81`. Every fixed supervisor summary records 102 source, test, tool and configuration entries and all 28 installed runtime hashes. Curation matched both sets to the exact Git blobs. The fixed static command completed directly with exit 0 as reported by the parent. Both fixed environment manifests matched their 100 listed files. Mypy checked 28 runtime files and Ruff passed. The supervised commands record the explicit macOS 15.4 SDK, selected environment and argv. [Fixed environment](raw/static-and-supervisor/environment314.json) · [Source mypy](raw/static-and-supervisor/mypy.log) · [Ruff](raw/static-and-supervisor/ruff.log)

The PostgreSQL 18.7 harness recorded one owned server process in the original run and two in each fixed native run. Every process became ready, exited 0, and was reaped after unforced shutdown. The original lifecycle falls inside the original pytest window. Each subsequent lifecycle falls within its own supervisor child interval. The copied build manifest retains its earlier installation path. The actual executable paths appear in the lifecycle records, and the four current binary hashes match the manifest. [Original lifecycle](raw/postgres/run-4hx1fd33/lifecycle.json) · [Fixed 3.12](raw/postgres/run-ymt0d2mn/lifecycle.json) · [Fixed 3.14](raw/postgres/run-nnehlkih/lifecycle.json) · [Original manifest bytes](raw/postgres/copied-build-manifest.json)

## Scope

This is same-host builder and advisory evidence. The earlier mutation campaign at `05528c6` covered a 27-module runtime. This packet contains no full-catalog mutation result for the 28-module fixed runtime. Production qualification, independent certification, and execution outside the selected native files lie outside this packet. Curation verified completed artifacts and conducted no test or database runs. [Raw-source map](raw-sources.json) · [Packet inventory](inventory.json)
