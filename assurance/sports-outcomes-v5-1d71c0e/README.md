# Ordered synthetic sports outcomes: local builder evidence

Tested source commit `1d71c0e25bec0dbcf4d0fec9cc9ca9e3fe4524a2`, tree
`98d254a3e4995c6575d16f8c3bdb0afe7d21d179`, branch
`codex/genesis-implementation`. This checkpoint extends the version 4
source `adee50a8fac9fa881fce4eed1a8065dc6c07230f`. Principal changed
paths: `src/zero_day/durable_sports_resolution.py`,
`integration/postgres/test_durable_sports_resolution.py`,
`tools/run_durable_admission_lab.py`,
`tools/verify_durable_admission_packet_v5.py`,
`integration/postgres/test_integrated_admission_lab.py`,
`tools/postgres_mutation_check.py`,
`tests/test_postgres_mutation_runner.py`, and
`docs/DURABLE_ADMISSION_LAB.md`.

| Local run | Exit/result | Primary SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile | 0; 1,866 tests, 0 failures/errors/skips | `828dc30b2e5bf93eaf05a15a8ea56994af34b79d9650616222ae4d173ddaa598` |
| Python 3.14 installed-wheel unit profile | 0; 1,866 tests, 0 failures/errors/skips | `42ab825bbc3a3ba4340c57d5f1496f639c1935e969b580304481d3d2b94487d6` |
| Python 3.12 selected PostgreSQL profile | 0; 601 tests, 0 failures/errors/skips | `a533386fb55c1929970b6085e1670909e7ec71fd8641337df7eb146dbbd747c6` |
| Python 3.14 selected PostgreSQL profile | 0; 601 tests, 0 failures/errors/skips | `c64c43d82687b1119059e5f05ae851cceada6e5b0218b07df93bf700db0b72c1` |
| General planted defects | 0; 74/74 caught | `6393b8148d1d8fe055ef7c922665ceea6071601a368abd3e0cf1949eadea227f` |
| Owned PostgreSQL planted defects | 0; 95/95 caught | `516c038ddc90f385a2aefe7c24bec6d2ea50d3c700e7cf4e8411d7487a6b28ce` |
| Local readiness checker | 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` | `85ebbcc8199f3a1853df96b14a2bc335a845e5cf0df4f1d454c4360c164e2c7c` |

The version 5 public-synthetic runner returned exit 0,
`PASS_BUILDER_ONLY`, `NO_DISCOVERY`, certification `HELD`. Packet
`artifacts/integrated-admission-v5-1d71c0e.json` has SHA-256
`6a51615144d06912eef3cf5cbae09d3595ed7000f08617ed6318a944140dc0cd`.
Its same-team structural verifier returned exit 0 against that exact digest
and source commit/tree. In one owned local PostgreSQL session the runner
admitted sports round 0, stored and read back its outcome, then admitted
and resolved round 1 before the advertising target forecast and later
outcome. The sports resolver checks the current source manifest, exact
historical admission and frozen forecast under one transaction; the
advertising path retains its version 4 owner checks. Each score is
recomputed from stored forecast and outcome inputs. Typed local receipts
and hashes do not independently authenticate custody.

An independent read-only hostile reviewer found that an initial version 5
verifier could accept a typed sports receipt checked after the next forecast
if the attacker recomputed its digest. Before commit, both runner and
verifier gained strict next-forecast chronology checks; a tamper test with
a recomputed digest and a late-receipt runner test returned denial. The
combined focused sports resolution and integrated PostgreSQL files returned
21/21 tests, and source-aware Mypy, Ruff and diff checks returned exit 0.
These are same-team builder and advisory reviews, not independent AEGIS
Crew or Red Team activation.

The fixture constructs all labels in the same process. It does not provide
a sealed holdout, independently licensed sources, evidence of predictive
skill or advertising lift. There is no durable advertising admission row
or score row. Cross-domain current-source reads are sequential rather than
one atomic snapshot. An earlier SourceController concurrency test has one
unexplained intermittent failure in the prior record; no cause is proven.

The full local Git bundle
`../engineering-evidence/zero-day-local-d59b8c3.bundle` has SHA-256
`bb3348c7b321eade7938000592219a5b1ec9fef4867c79078ff77d2ca3001be2`.
`git bundle verify` returned exit 0; a separate clean checkout restored
commit `d59b8c34908eaffaf455c31a16dfef16fbffa241` and tree
`529afb9315a02dd74c2461cd3a29139ab66af177`, and `git fsck --full`
returned exit 0. The compact local receipt archive
`../engineering-evidence/builder-receipts-1d71c0e.tar.gz` has SHA-256
`c2340b2bdb7d3a47ee6e3d36808044bd530a1308c9a90afb73dd250eb6a2ea19`.
These are same-host backups, not independent assurance.

No GitHub contact, paid provider, deployment or canonical AEGIS modification
occurred. Real licensed data, independent holdout custody, actual AEGIS
Crew/Red Team dispatch, separate signer and hosted CI remain outstanding.
Production remains `NOT_CERTIFIED`.
