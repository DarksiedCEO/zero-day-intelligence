# Post-fix SQLite allocation check

On CPython 3.14.4 with warnings treated as errors, the same forced-collection probe observed all 29 test-owned allocations across the 14 corrected call sites. Test-owned unclosed-connection warnings fell from 29 to zero. The production ledger opened 116 connections in each run and generated zero warnings in each.

| Owner | Opens before / after | Unclosed warnings before / after |
|---|---:|---:|
| Six call sites in test_ledger.py | 11 / 11 | 11 / 0 |
| Eight call sites in test_persistence_ack.py | 18 / 18 | 18 / 0 |
| Production Ledger._db | 116 / 116 | 0 / 0 |
| Deliberately unclosed in-memory control | 1 / 1 | 1 / 1 |
| Explicitly closed in-memory control | 1 / 1 | 0 / 0 |

The exact command was `.venv314/bin/python -I -B -Werror artifacts/sqlite-resource-warning-investigation/postfix/probe.py` with stdout captured in `trace314.json` and stderr in `stderr.log`. Tool chunk `a0af36` returned exit 0, and stderr was empty. The probe checked every site’s allocation count against the original trace, accounting for one added import line in test_ledger.py. It also required the deliberately unclosed control to emit the only warning. The original probe, pre-fix snapshots and records remain in the parent directory. This run exercised the affected test bodies directly, independently of the project-wide pytest run.

At execution the two post-fix test snapshots matched the live working tree byte for byte atop commit `26f40c490916f202785d03c85bf979f390d7b165`. The production ledger hash matched the pre-fix inspection.

| Bytes | SHA-256 |
|---|---|
| snapshot/tests/test_ledger.py | 401a618a5412ad8e94f38dc2068c75b24f820e6ae9eb27acc3e2d58ae5164373 |
| snapshot/tests/test_persistence_ack.py | 2180140bc5b93083f2f07fcaf7f615addaf4133f271409eb8fd79f24ddf37387 |
| src/zero_day/ledger.py | 0a7393c3b8f02805fef4a8f1a0df56817f09910b805605882b22d259083ad16c |
| probe.py | 050df7fb0732e8c11b1b467b4ec708c8ea8c4e3fb421157a9a8c384a6408674f |
| trace314.json | c451b5d3b7ba4d967847c9b047115ec5d7943bde35d58b296d4e7c855cf5c3b9 |
| ../trace314.json | d675434cda324e5d2d9484f3c896ab19c4e283758b4ce93044f605b6a344ae16 |
