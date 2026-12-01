# Public reviewer transport at fede3ad

This checkpoint implements a protocol for binding an exact public reviewer definition, two supporting files and a synthetic fixture to a task and a fixed reader’s response. It includes the reader function, strict reply verification and the closure of 14 test-owned SQLite connection sites. Capsule dispatch and LLM activation had not been implemented at this checkpoint. Model invocations were **0** and qualification remains **HELD**.

**Source identity.** Zero-Day commit `fede3adf9954f1eb178ec2f342cf439d2c5c3585` has tree `4af12530b162f085874f3802738ca56867ad9712`. All ten files changed in this commit, including the original implementation plan, were exported by Git blob identity under `pinned/`. The separate design proposal is preserved in `raw/offline-reviewer-capsule-design.md`. Its future-tense dispatch and publication steps are requirements, not execution evidence.

## Unit runs and source comparison

| Working-tree execution | CPython 3.12.14 | CPython 3.14.4 | Measured paths matching subsequent Git pin |
|---|---|---|---:|
| Before SQLite test repair | 1,222 passed, exit 0 | 1,221 passed, 1 failed, exit 1 | 113 / 115 |
| After repair | 1,222 passed, exit 0 | 1,222 passed, exit 0 | 115 / 115 |

Both runs used `-I -m pytest -q -p no:cacheprovider -W error` with the repository’s pytest `pythonpath = ["src"]`. Each ran on a working tree whose base was `26f40c490916f202785d03c85bf979f390d7b165`. The supervisor sampled file hashes at entry and exit. The maps were equal within each run. At curation, every sampled post-fix path and digest matched the subsequent Git commit, as did the set of paths under the supervisor’s capture rules. The two earlier differences were tests/test_ledger.py and tests/test_persistence_ack.py. These comparisons cover the measured source, public references, configuration and lockfile. Installation state and transient changes between samples were outside the measurement. The tests were never launched from a checkout pinned to fede3ad in either run.

The root coordinator observed post-fix supervisor session 70330 end in chunk 804b8b with exit 0. The original command files record each child wait separately. JUnit reports, stdout, stderr, original source maps and the supervisor itself are under `raw/reviewer-transport-work/`. The two suites exercised the unit test collection. Isolated capsule dispatch and native database verification are outside these runs.

## Protocol, negative controls and failure history

- The first 29 protocol tests failed with the implementation missing. The first implementation passed all 29 with two Pydantic deprecation warnings. The final focused run passed 29 without those warnings. The original Ruff run reported four errors. The original mypy run reported six errors, including unresolved type information for the project import and a literal assignment. Both final logs report success. Their scoped results and first failures are preserved side by side.
- On each interpreter, the separate in-process contract probe accepted the fixed-reader positive and rejected 21 controls, including a previous attempt’s valid response, an equal-size public fixture swap, reordered references, ambiguous fields and malformed replies. The probe used explicitly copied files. The admitted reply contained only transport fields. Receipt validation alone cannot identify the process that emitted a public digest. Full raw wires and exact source snapshots are under `raw/reviewer-transport-protocol-attack/`.
- The original review raised parser depth as an unmeasured error-classification possibility. The coordinator’s test for 1,500 nested array levels passed its expected ValueError before any change, despite the output filename `deep-reply-red`. The coordinator also reported ValueError-family Pydantic denials at depths 1,500 and 2,000 in its 3.12 checks. The retained pytest case covers depth 1,500. There is no reproduced RecursionError finding here.
- The 3.14 full-suite failure surfaced during a source-evaluation test when garbage collection reported 29 unclosed database handles. A separate forced-GC probe linked 11 handles to six ledger-test sites and 18 to eight persistence-acknowledgement test sites. After repair the same sites made the same 29 allocations and generated zero warnings. The production ledger opened 116 handles in each run, with zero warnings. A deliberately unclosed control warned once and an explicitly closed control produced zero warnings in both probes. The repair also passed 54 focused tests. Raw traces and original pre- and post-fix test snapshots are under `raw/sqlite-resource-warning-investigation/`.
- A separate pre-existing sandbox command attempted to create a hard link using only synthetic public data. The observation reports `PermissionError`, errno 1, a link count of one, and the expected source bytes and digest after exit. The child exited 0 after reporting the denial. This supplementary observation is scoped to that command. It does not establish startup or execution of a reviewer capsule.

## Public reference identity

The recorded Git binding refers to canonical AEGIS commit `7085b69661fb7e83557f74e0a75b74c7ca9e8e6a`, tree `9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`, and definition roster subtree `1773c10d7eaefc6355237c3dd926885e2ea9bad7`. Only three canonical reference bodies are included.

| Canonical path | Bytes | SHA-256 |
|---|---:|---|
| crew/agents/completeness.md | 10363 | 4da83747194c48aeb7a197c564ff5a25c665e3cd66ba600400d0cdfc7dc016d6 |
| crew/finder-contract.md | 5860 | 367e57f6a12f645814ffedf9a4dd9ebfb0be3e8eee259cf1cb3f2ab7f6694adf |
| crew/guardrails.md | 3174 | ae3e5d09c2add1b79cb937e3e00b40f1e6f50205445d7773b4500bb10e4f717b |

The original binding also includes the 38-byte public fixture A, SHA-256 `ea892d8ea29bccd4e3d1c810680f3c76ad9860b57a070a28e94384d9711a7f5e`. The binding capture reports zero model invocations. No protected corpus or answer-key bytes were used in curation.

## Verification records

`execution-receipts.json` attributes observations to their originating process or operator. `raw-origins.json` records source paths and byte hashes of the retained raw files. `git-blobs.json` binds measured paths and the plan to Git OIDs and SHA-256 digests. `capture-comparison.json` presents the full mismatch sets. `junit-counts.json` indexes the original JUnit reports. `inventory.json` hashes every regular file in this packet except itself. These records document same-family engineering evidence. Independent reviewer qualification, calibrated findings and certification remain held.
