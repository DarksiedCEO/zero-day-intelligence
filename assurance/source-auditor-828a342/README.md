# Source evidence auditor at 828a342

Both full unit runs passed **1,193 tests**, including all 39 source evidence auditor tests, with zero failures, errors or skips. The reader also closed a reproduced consistency defect. The previous reader accepted two finite reports whose lifecycle laboratory ID contradicted the cycle evidence. The fixed reader accepted the healthy report and rejected all 15 negative controls against the same original inputs. [Unit and source checks](verification.json) · [Baseline review results](raw/review/results.json) · [Closure results](raw/review/closure-828-results.json)

## Unit and static verification

The fixed reader commit is `828a3421b8b09f503260afa3fd34e6ee749ee648`, tree `c7c4dad95793d77b0dab49fdd99ff65559553e32`. The baseline reader commit is `602d5340adc91046ecabd689a57df7c9ea052abd`, tree `189ead039ab320c8ba015badbb029c91ddda121b`. The unit supervisor used profile 3, selector `tests` and the explicit macOS 15.4 SDK path. Each structured receipt identifies the actual child process, wait and normal reaping.

| Interpreter | Original parent wait | Elapsed through child wait | Original evidence |
| --- | --- | ---: | --- |
| Python 3.12 | 84264, chunk d53043, exit 0 | 198.388842 s | [Supervisor summary](raw/unit/312/summary.json) · [JUnit](raw/unit/312/junit.xml) |
| Python 3.14 | 64528, chunk 1193e6, exit 0 | 201.359609 s | [Supervisor summary](raw/unit/314/summary.json) · [JUnit](raw/unit/314/junit.xml) |

Curation compared the JUnit node identities across both runs and checked the original stdout, stderr and JUnit hashes against their supervisors. Each supervisor’s 108 source and test file hashes matched Git. Its 28 installed file hashes matched the pinned runtime and the retained installation. Curation separately checked each environment manifest’s 106 entries and lockfile. The 28 runtime modules were byte-identical at the finite producer 91fd9fa, compact producer 5e6f4cc, baseline reader 602d534 and fixed reader 828a342. [File and node checks](verification.json) · [Python 3.12 environment](raw/verification/environment312.json) · [Python 3.14 environment](raw/verification/environment314.json)

The parent observed the static job exit 0 in session 99934, chunk baaa7a. Strict mypy passed on the 28 runtime modules and on the single auditor with `MYPYPATH=src` and `--follow-imports=silent`. Ruff passed the scoped checks. This packet covers the unit profile and offline report reads. The earlier 287-test native profile belongs to its original source pin. [Runtime mypy](raw/verification/mypy-src.log) · [Auditor mypy](raw/verification/mypy-auditor.log) · [Ruff](raw/verification/ruff.log)

## Lifecycle identity defect and closure

At 602d534, the baseline reader bound cycle scopes to the recorded database but omitted the lifecycle’s laboratory ID. Changing that ID to another valid ID or to null and updating the two public metadata hashes produced CONSISTENT for both contradictory reports. The fixed reader requires a correctly shaped ID and compares it with every cycle’s scope. The independent-in-team advisory reran the same 16 inputs. At 828a342, only the healthy input was CONSISTENT. The original review inventory lists 88 regular files. Curation verified all 88 hashes and used only `lstat` to check the two separately listed FIFO and symlink routes. The packet carries result records, logs and review inventory. The negative input directories and their special routes stay outside the packet. [Original review](raw/review/review.md) · [Inventory of review inputs](raw/review/inventory.json) · [Closure stdout](raw/review/closure-828.stdout.log)

The 602 reviewer’s first test harness stopped on a byte-identity assertion against a concurrently edited live file. The second loaded a different test module during pytest assertion rewriting, losing the temporary golden-input path. That produced one failure and 33 fixture errors. After correcting the harness, all 34 baseline tests passed. The parent also retained a separate 34-pass log. [First error](raw/review/tests-attempt1.stderr.log) · [Second JUnit](raw/review/tests-attempt2.xml) · [Corrected JUnit](raw/review/tests.xml) · [Parent focused log](raw/parent/source-auditor-parent-green.log)

The implementation conversation recorded four pre-fix control failures for foreign, null, absent and boolean IDs, alongside a healthy pass. It later recorded 39 passing controls on both interpreters. Those focused tool sessions have no separate raw files in this packet. Both fixed full-unit JUnits directly retain the healthy node and all four rejection nodes among the 39 auditor tests. [Attribution of recorded observations](execution-attribution.json)

## Healthy offline reads

| Producer report | Stream records | Original stream SHA-256 | Receipt |
| --- | ---: | --- | --- |
| Finite 91fd9fa, Python 3.12 | 2 | `7b03c7bd03dcda9751d204752056501563ab6fb50356b2f7c5caf91123a8ac82` | [Original producer report](../source-cli-91fd9fa/raw/cli/source-final312/summary.json) |
| Finite 91fd9fa, Python 3.14 | 2 | `2751713e7ff284179ec7279e27eed9e1adfb3417b0c13dd0a81ada4950e93836` | [Parent 602 read](raw/parent/audit-source-final314.json) |
| Compact 5e6f4cc, Python 3.12 | 2 | `f9746223fb733743a4f0502880f1791f3ed87f70ecd4e374800d45a1071edcac` | [Parent 602 read](raw/parent/audit-source-smoke312.json) |
| Compact 5e6f4cc, Python 3.14 | 2 | `a8a2bc247747808b893b573920589bd1c664acca3981e79fbcf6ae8acb890145` | [Original producer report](../source-soak-5e6f4cc/raw/smokes/source-soak-smoke314/summary.json) |

The builder’s original CLI sessions reported CONSISTENT for all four exports before and after the fix. Curation checked the four original stream hashes, byte lengths and record counts. Two baseline parent CLI waits have separate retained JSON outputs. Session 28097, chunk 6243cf, read the finite 3.14 export. Session 42797, chunk 6c9916, read the compact 3.12 export. Both exited 0 on the baseline reader. The fixed reader also checked the separate 116-cycle warmup, with 2,784 resolved labels, in session 85084, chunk 2dc092, exit 0. [Execution attribution](execution-attribution.json) · [Original 828 warmup audit](../source-warmup-5e6f4cc/raw/operations/root-audit828.json)

The reader runs in a trusted checkout with a caller-selected producer commit and tree in the local Git object store. It reads bounded files and uses compatible trusted canonical code to verify the exported records. Recorded commands stay inert. The evidence is unsigned and comes from the same builder host. It supports internal consistency and closure of the laboratory-ID defect. Producer identity, actual host execution, independent certification and production qualification require other evidence. [Raw file provenance](raw-sources.json) · [Packet inventory](inventory.json)
