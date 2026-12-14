# Advertising admission v6: local builder evidence

Tested source commit `804a4adfee378177ba3b61372413d26f04855f89`, tree
`a4e472f7bb3ae2e785fed6fb41f7f8c92acd94a4`, branch
`codex/genesis-implementation`. The implementation was committed in
`46fbb7f`, the three new admission planted defects in `0ccca05`, and the
additive v6 packet plus exact forecast-book trigger validation in `804a4ad`.

| Local run | Exit/result | Summary SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile | 0; 1,887 tests, 0 failures/errors/skips | `e807b2575ea4b73264820709bc14fb316c56226f0f00c14cc256e34f528ea367` |
| Python 3.14 installed-wheel unit profile | 0; 1,887 tests, 0 failures/errors/skips | `0ecee4bdc21a941738979eddb4fa064c8a038ad325d302b2c66c759f85d6690f` |
| Python 3.12 selected PostgreSQL profile | 0; 606 tests, 0 failures/errors/skips | `e1117043b57215be953884940681157bb0c6d0051bbf9c5db6981bbcd152f5e8` |
| Python 3.14 selected PostgreSQL profile | 0; 606 tests, 0 failures/errors/skips | `00ffcd9e269b86db2e50e06694f2ac483800708f83deeb4c7e7c29e712742c92` |
| General planted defects | 0; 74/74 caught | `91178e391d00f42ba56fc8659d405a138295295f867c4b576c711ac1b72c8d53` |
| Owned PostgreSQL planted defects | 0; 98/98 caught | `5c85c6a7445354adcf4fb77efcbbffa8cac9870ec8f0cb7b060a6d4af4522cb4` |
| Local readiness checker | 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` | `da20bf429e2fa9999cf67db0c72534b18d587661ed1eedd72e0a2a8cc61f671c` |

The advertising gate now writes a separate immutable HELD admission record
atomically with the frozen forecast, after current source, grant and owner
checks. It reads the record back before commit and requires that exact
historical record on later resolution. The forecast-book owner now reopens
with exactly the known sports and advertising foreign-key trigger sets;
extra or disabled triggers are denied. Focused tests cover replay, source
retraction, suppressed insert, rollback after late authorization failure,
lost commit acknowledgment, altered table/trigger shape, and rehashed
historical-row substitution. The three new PostgreSQL planted defects target
table-shape validation, admission readback, and historical binding.

The v6 public-synthetic packet at
`artifacts/integrated-admission-v6-804a4ad.json` has SHA-256
`4514e6027bed5c7701902a17def98a83db81a8442fede254af1fa29da77d4b3b`.
The runner returned exit 0, `PASS_BUILDER_ONLY`, `NO_DISCOVERY` and
certification `HELD`. Its separate same-team structural verifier returned
exit 0 against that exact digest and commit/tree, including the advertising
admission body and digest. This verifier cannot authenticate the stopped
PostgreSQL session or independent custody. Existing v4/v5 packets remain
retained for their prior, narrower claims.

The full local Git bundle `../engineering-evidence/zero-day-local-cbe8146.bundle`
has SHA-256 `4f4788c53de34e89acf0861313c47e61ce698c4d24c9f6f93ec56e66d5a3a731`.
`git bundle verify` returned exit 0; a separate clean checkout restored
commit `cbe814638940206c3e9757a0c278746287622666` and tree
`9bb15e7391b5fc3791bddd682a77409e775ebb5b`, and `git fsck --full`
returned exit 0. The compact local receipt archive
`../engineering-evidence/builder-receipts-804a4ad.tar.gz` has SHA-256
`a5c4af2ad43817134c055ae901bf0623aac64f928662c84c234c488c9ac6803d`.
These same-host backups do not constitute independent assurance.

An independent read-only reviewer within the builder team found no material
false-success path in the gate or v6 verifier. During integration, the v6
runner exposed a fresh-owner reopen failure caused by the new admission
foreign key; exact trigger validation and regression tests repaired it before
the source-bound run. Mypy on affected source, Ruff, and diff checks returned
exit 0. These are same-team engineering controls, not AEGIS Crew or Red Team
certification.

All domain data and labels are public synthetic fixtures generated within the
builder process. No licensed real dataset, sealed holdout, live provider,
independent specialist activation, separate signer or hosted CI is proven.
No GitHub contact, paid provider call, deployment or canonical AEGIS change
occurred. Production remains `NOT_CERTIFIED`.
