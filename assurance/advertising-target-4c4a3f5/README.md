# Synthetic advertising target source binding: local builder evidence

Tested source commit `4c4a3f548f09a29332aac0ab74e64687dbd466f1`, tree
`813ed4f3c0f7dd71e0b0f395aeb59695d4ef7d42`, branch
`codex/genesis-implementation`. Base commit `30c13a6750e491f8634366e10d56b29f81eb8102`.
Changed paths: `tools/run_durable_admission_lab.py`,
`tools/verify_durable_admission_packet_v3.py`,
`integration/postgres/test_integrated_admission_lab.py`, and
`docs/DURABLE_ADMISSION_LAB.md`.

| Local run | Exit/result | Primary SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile | 0; 1,864 tests, 0 failures/errors/skips | `6fd1ccb107a2fbd49a31138d114464739961c8b0c4020a3143b4daf891c6dbe6` |
| Python 3.14 installed-wheel unit profile | 0; 1,864 tests, 0 failures/errors/skips | `447df630ad8744bc2d60daffd31dbce5edce9c4f941b0caa73b5fd9288c058a0` |
| Python 3.12 selected PostgreSQL profile | 0; 592 tests, 0 failures/errors/skips | `cccb58151b2a601a4e672bb412db2960ba04981a175b0726a8837658bf99e4d6` |
| Python 3.14 selected PostgreSQL profile | 0; 592 tests, 0 failures/errors/skips | `e866ccb42883808a3b29ca80405dc214b93ad2c2c607369f3d9a6a4474a0b338` |
| General planted defects | 0; 74/74 caught | `2fe623a4983bd5f18a8191a2431bf04d5c1b94872f81dfb588a5722dfea7e9c2` |
| Owned PostgreSQL planted defects | 0; 90/90 caught | `2c198448af8b4c5e3921022f0b4f85ccbb962bf896bc386860e5e2be4bcbcff4` |
| Local readiness checker | 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` | `7ed5a0cad38b633ca80eb43b316d40e5c3a22d7a1c82fff3c19267fdebb3213a` |

The focused PostgreSQL test file returned exit 0 with 6 tests. Ruff,
`MYPYPATH=src` Mypy for both changed tools, and `git diff --check` returned
exit 0. A direct Mypy invocation without `MYPYPATH=src` returned exit 1
because the installed package has no `py.typed` marker; the source-aware
invocation returned exit 0. These results are builder-side only.

The opt-in version 3 exercise returned exit 0 and `PASS_BUILDER_ONLY`.
Its packet `artifacts/integrated-admission-v3-4c4a3f5.json` has SHA-256
`9e53226adb8488966c89adf01d9b2f47919ce976b18444b189da3b31d7dd82ac`.
The separate same-team structural verifier returned exit 0 against that
exact digest and source commit/tree. The packet contains two durable HELD
sports admissions and a current owner-issued advertising *source binding*.
It does not contain a durable advertising outcome admission. The check of
source currency occurred in the live local session before packet assembly;
it cannot establish the source state after the disposable server stopped.

An existing SourceController concurrency test failed once during an earlier
run at the preceding source checkpoint. A read-only review found no proven
cause. It remains an unexplained intermittent observation; the four fixed
profiles at this commit had zero failures or skips.

The complete local Git bundle at
`../engineering-evidence/zero-day-local-eeb6ab2.bundle` was checked with
`git bundle verify` and has SHA-256
`29c76205bd970282abeb1fc3b66d9faff0756617750d6381d248a7be8c003425`.
The compact local receipt archive
`../engineering-evidence/builder-receipts-4c4a3f5.tar.gz` contains the
four fixed-profile receipts, mutation reports, readiness result and packet;
its SHA-256 is
`a8520a780c991ca80579c5c8cabe307d79014db28e3e5f0d0809de5764c97fcc`.
These are same-host copies, not independent assurance.

No GitHub contact, paid provider, deployment or canonical AEGIS modification
occurred. Real licensed data, independent holdout custody, actual AEGIS
Crew/Red Team dispatch, separate signer and hosted CI remain outstanding.
Production remains `NOT_CERTIFIED`.
