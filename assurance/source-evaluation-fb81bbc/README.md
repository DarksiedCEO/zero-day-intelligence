# Source evaluation at fb81bbc

The native-host unit runs passed all 941 tests on CPython 3.12.14 and 3.14.4. On each interpreter, the selected PostgreSQL profile also passed 213 tests, including 24 guarded-evaluation cases and two public synthetic discovery controls. These four runs produced 2,308 passes, with zero failures, errors or skips. Earlier restricted runs failed on both interpreters, and all three mutation campaigns exited 1. [Run logs and JUnit](raw/runs/) · [Verification record](verification.json)

| Run | Session observed by parent | Exit | Recorded results |
| --- | ---: | ---: | --- |
| Initial restricted units, Python 3.12 | 57788 | 1 | 918 passed, 23 failed |
| Initial restricted units, Python 3.14 | 22780 | 1 | 918 passed, 23 failed |
| Native-host units, Python 3.12 | 7592 | 0 | 941 passed |
| Native-host units, Python 3.14 | 54874 | 0 | 941 passed |
| Selected PostgreSQL, Python 3.12 | 7873 | 0 | 213 passed |
| Selected PostgreSQL, Python 3.14 | 95942 | 0 | 213 passed |
| Environment, strict mypy and Ruff | 84628 | 0 | mypy checked 26 source files. Ruff passed. |

Both restricted profiles failed the same 23 named cases. A separate stop-on-first-failure diagnostic exited 1 after 55 passes and one failure. The original outputs and test identities are preserved. Parent session observations supply the exits. Counts, failure identities and timestamps were checked against the saved JUnit and stdout. [Diagnostic log](raw/runs/unit-first-failure.log) · [Environment records](raw/environment/)

## Mutation outcomes

| Campaign | Session | Exit | Recorded result |
| --- | ---: | ---: | --- |
| Initial core | 17743 | 1 | 26/28 killed. The ledger-budget mutant was inconclusive. The process-info control had a failed baseline in the restricted environment, so its mutant was not run. |
| Native-host core retry | 84686 | 1 | 27/28 killed. The ledger-budget mutant raised `LedgerCorruption`, which the classifier records as inconclusive. |
| PostgreSQL | 80253 | 1 | 42/44 killed. The queue-expiry mutant raised `QueueConflict` and was inconclusive. The evidence-append event-cap mutant survived its detector. |

The two durable-admission core mutations and three durable-admission PostgreSQL mutations were killed in their respective campaigns. None of those five targets the newer guarded-evaluation implementation directly. The packet preserves each campaign's original report and the available baseline and mutant logs, JUnit, exception classes and classifier plugin. Curation checked hashes for 199 recorded phases and independently reproduced their classifications from the recorded exits, test outcomes and exception classes. [Initial core report](raw/core-mutations/report.json) · [Native-host core report](raw/core-mutations-native/report.json) · [PostgreSQL report](raw/postgres-mutations/report.json)

## Subject and scope

The source commit is `fb81bbced7b66c024c4486f44dcb50b7a89dbd81`, tree `05e81823bcf96a60755fa15db6c02c337c95c135`. Curation matched 95 source, test, configuration, tool and selected documentation files to that tree. All 26 installed runtime Python modules matched their installation RECORD and source bytes on each interpreter. The PostgreSQL 18.7 binaries matched the recorded same-host relocation. The original build used the macOS 15.4 SDK. The native selection contains nine integration modules and excludes forced-stop tests. [Source hashes](source-file-hashes.json) · [Installed metadata](raw/installed/) · [PostgreSQL build](raw/postgres-build/) · [Lifecycle records](raw/postgres-runs/)

The review at the prior pin found an impossible sample that the exported receipt accepted and a recovery wording mismatch. The follow-up review verified the common-sample checks and revised wording. It also recorded that fixed proposal probabilities can satisfy both disposition assertions at this pin. The two passing composition controls demonstrate the selected laboratory path, with that limitation on evidence of source-sensitive predictions. Results for later test revisions are outside this packet. [Prior review](raw/reviews/source-evaluation-e798a9b-review/review.md) · [Review at this pin](raw/reviews/source-evaluation-fb81bbc-review/review.md)

This is same-host builder evidence. Qualification remains `UNQUALIFIED_LABORATORY` and certification remains `HELD`. [Packet file inventory](inventory.json)
