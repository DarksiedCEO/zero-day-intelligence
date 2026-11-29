# Durable source admission on the pinned laboratory build

The four saved profiles passed at commit `d70ce810506c26af0216b6f8960659f0856cac86`, tree `40dd8894ea7f7cc6497d8e4d51cf98923b9926ce`. The JUnit reports contain 2,206 executions of 1,103 distinct cases across two Python versions. Every suite reported zero failures, errors and skips. Each test count also matches its stdout summary. [Raw JUnit and logs](raw/runs/) · [Verification record](verification.json)

| Profile | CPython | Cases | Parent-observed session | Exit |
| --- | --- | ---: | ---: | ---: |
| Unit | 3.12.14 | 916 | 59400 | 0 |
| Unit | 3.14.4 | 916 | 49120 | 0 |
| Selected PostgreSQL | 3.12.14 | 187 | 13779 | 0 |
| Selected PostgreSQL | 3.14.4 | 187 | 46707 | 0 |

The unit profiles include 27 durable gate cases each. The native selection includes 28 durable gate cases in each run, alongside evidence, forecast-book, source-import, observation-binding, source-gate and persistence-acknowledgment tests. This selection omits forced-stop tests and does not represent the full PostgreSQL suite. Both native runs recorded two ready server generations that exited normally, were reaped and required no forced shutdown. Their raw lifecycle records preserve unsuccessful early readiness polls followed by successful polls. [PostgreSQL runs](raw/postgres-runs/)

## Regression controls

The same detector file was exercised against the earlier `db2fe3be02047fc2a9d851b4b75b97ea62c93e9a` implementation. Its recorded SHA-256 matches the test file at the corrected pin. Each of three drift cases produced the expected test failure because the old constructor accepted the drift. These cases covered a column-specific update guard, an extra unique index, and an extra plain index. The canonical two-mission control passed. Both corrected native profiles contain all four cases. Separate advisory reviews retain the earlier capacity probe and the later pure reservation tests. [Original control report](raw/db2fe3b-regression-controls/report.json) · [Advisory reviews](raw/advisory-reviews/)

## Source and environment

Curation compared 90 working-tree source, test, tool, configuration and selected documentation files to the pinned Git blobs. It compared all 25 installed project Python modules in each noneditable environment against both that installation's RECORD and the pinned source bytes. This establishes installed content correspondence. The original compressed wheel archives were outside this check. [Source hashes](source-file-hashes.json) · [Installed metadata](raw/installed/)

PostgreSQL 18.7 came from a same-host relocation. The original build manifest records `SDKROOT=/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk`. All four relocated executable digests matched both manifests. The SDK and binaries themselves are outside the packet. [Build and relocation manifests](raw/postgres-build/)

The session identifiers and exits are attributed to the coordinating builder. The saved JUnit files and logs supply the case results. This is same-host builder evidence with laboratory qualification and certification held. The packet includes no durable-admission mutation campaign at this pin, independent certification, or production conclusion.

[Packet file inventory](inventory.json)
