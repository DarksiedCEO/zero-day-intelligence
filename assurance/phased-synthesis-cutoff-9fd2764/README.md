# Phased synthesis cutoff: local builder evidence

Tested implementation `9fd276448011d9d02296376d16e1a4179260c626`, tree
`361ebc20bcdbd41fa927814acbb2fc96ea476fd8` on
`codex/genesis-implementation`. The Synthesizer cutoff regression failed on
the old source because a late result left `SYNTHESIZED` before `FAILED`.
The fix checks the recorded forecast time before staging. The held history
is now `STARTED, SCOUTED, FAILED`; no frozen forecast is submitted. This
is stage integrity in the local public-synthetic laboratory, not live skill.

| Exact-source local run | Result | Receipt SHA-256 |
| --- | --- | --- |
| Python 3.12 unit | 1,941 tests; 0 failures/errors/skips | `f92f38b1ee54397db7e9a0aeba2b42cf2e14c2cbbaeadf83c062c82e3dab974d` |
| Python 3.14 unit | 1,941 tests; 0 failures/errors/skips | `04181a992e182d3404a4fe84ca273ed8580e5d07a2745a809db1aeb6e6d52015` |
| Python 3.12 selected PostgreSQL | 610 tests; 0 failures/errors/skips | `e3d86cf9bedd221d24e8b45f21d14a6f482dbc40c57884eb4506891d214503b9` |
| Python 3.14 selected PostgreSQL | 610 tests; 0 failures/errors/skips | `ee6bc5d0b2c91f0be748a6ca974221138d2281eed71baaee59a1e40167475bd3` |
| Python 3.12 separate phased PostgreSQL | 61 passed | `487473429bf827164f3c069abd7db37cba4baf4dd516d19fae5ddb9d98b49879` |
| Python 3.14 separate phased PostgreSQL | 61 passed | `042537b4bd0c30d893a916502d05298415d2604c08a0d71c5b11bdee72953d36` |
| General planted defects | 76/76 caught | `a0224f4e0f9c9d2dc8c0805a49e1a974eee07ab77cd799978fe948257c8a3a8a` |
| Owned PostgreSQL planted defects | 102/102 caught, including both phased cutoff mutants | `ad5c218b52cfd36f82d50edf7d290c17ed0ee00bc30b2b70fbec21a76fe30ba9` |
| Readiness consistency | `LOCAL_BUILDER_EVIDENCE_CONSISTENT`; qualification `HELD` | `2acba36ca0d9a0a6f0e32470c58fc04d853eedd3da45ffbaee7ed4764de8caaa` |

The first Python 3.14 verification attempt used a Python 3.12 parent
process. The readiness checker rejected those receipts. The corrected
`unit314b` and `pg314b` receipts above used Python 3.14.4 in both parent
and child. They are the only Python 3.14 receipts claimed here. Ruff
checked `src tools tests integration`; mypy checked 82 source files.
The static AEGIS roster inventory SHA-256 is
`fe548768ad73c03b2d7edbbc5e5155987d82efb56b8108fe4196a567e82d928d`;
reviewer capsule operator receipt SHA-256 is
`d823b4036e2defb74766f764dcad4ff8743a9ceb74a662d21eaf22590b46f6be`.
They report no specialist activation or model calls.

The [prior public synthetic v6 packet](../phased-scout-cutoff-c28fe2d/README.md)
remains bound to `c28fe2d`; it was not regenerated for this commit. The
nine-row MVP matrix remains four local builder demonstrations, two partial
requirements and three unmet requirements. Independent reviewer and
holdout custody, real licensed data, actual AEGIS Crew and Red Team
dispatch, distinct verdict signing and hosted CI remain open. Production
remains `NOT_CERTIFIED`. No GitHub contact, merge, deployment, paid call
or canonical AEGIS modification occurred.

The local documentation checkpoint `945a841268722e9a5c11f66d4ef3051df33e8cae`
is preserved in `../engineering-evidence/zero-day-local-945a841.bundle`,
SHA-256 `aee5cb277eb6e7464514dddbb01c8cf097092543559c750f8fde89a8c439452f`.
`git bundle verify` passed, a fresh clone restored that HEAD, and
`git fsck --full` returned exit 0. The selected receipts are in
`../engineering-evidence/builder-receipts-9fd2764.tar.gz`, SHA-256
`ca0ad523c97337f7250d1333a04d2d49e8c376c69e16534d97749189487ae84f`;
`gzip -t` passed. These are local backups, not independent custody.
