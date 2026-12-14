# Phased Scout cutoff: local builder evidence

Base `3270ed7`, tested source
`c28fe2d8246cc83da30a572ede1a5b04eecff3a4`, tree
`b79f0fc78b4fd0c5ba9c231e5b1a0eeeefd5edbb`, branch
`codex/genesis-implementation`. Commit `7e8918b` rechecks `OBSERVE`
authority, current observation availability and the existing `> cutoff`
rule after in-process Scout and before `SCOUTED` append. Commit `c28fe2d`
only formats a separate earlier concurrency test import. No GitHub contact,
paid call, deployment, merge or canonical AEGIS modification occurred.

The new PostgreSQL regression advances the trusted clock during Scout. It
failed against old source (exit 1) because the stage history was
`STARTED, SCOUTED, FAILED`. After the fix it passed: preparation returns
`HELD` / `freeze_deadline_missed`, stage history `STARTED, FAILED`, and
Synthesizer is not dispatched. This closes a stage-integrity gap; the old
path did not produce a successful final forecast after cutoff.

| Exact-source local run | Result | Summary or JUnit SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit | exit 0; 1,940 tests, 0 failures/errors/skips | `edbc839a3a6a945a8d29e63e08b7d47a057bbc3c19b88f2e370fb93ade0527aa` |
| Python 3.14 installed-wheel unit | exit 0; 1,940 tests, 0 failures/errors/skips | `57909e1e099e6da082a33259ab94242f95350611db06f8e412c5f65e86101942` |
| Python 3.12 selected PostgreSQL | exit 0; 610 tests, 0 failures/errors/skips | `9f3ee1e644c081ab375dd2da5c01e9dea75b163e20125fbfab0e10922899f0f5` |
| Python 3.14 selected PostgreSQL | exit 0; 610 tests, 0 failures/errors/skips | `49942f78dc70f6c98194f6f4f015aa23c938ba3003cc8d5b504b66b7e973667b` |
| Python 3.12 phased PostgreSQL, separate from selected profile | exit 0; 61 tests, 0 failures/errors/skips | `a2ea2f75d797278177420894610b098783757b3d56af8322d6dc0a109240e2e6` |
| Python 3.14 phased PostgreSQL, separate from selected profile | exit 0; 61 tests, 0 failures/errors/skips | `a7024d14d3dc42e7ad31a11fb152fc9dadc53f0e46db48bc22508c95ec2a66f3` |
| General planted defects | exit 0; 76/76 caught | `441fa7cbaa00a5adebdaa640c195280841c49f628e94f8dd78a60df37d8f60fc` |
| Owned PostgreSQL planted defects | exit 0; 100/100 caught | `21a0ce8ab470b2a020dfa892d819504aebdaf81eeb78c149c0d606da340c4ab7` |
| Local readiness checker | exit 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` | `29d3f0a3feb936252cd90dd8509ad8f41ee8eb82d452956c9a373572118a7ce7` |

The installed wheels were refreshed offline for `.venv` and `.venv314`.
`tools/verify_laboratory.py` ran the fixed unit and selected-postgres
profiles. The separate `integration/postgres/test_phased_controller.py`
was run with each installed interpreter and `--junitxml` because it is not
in the selected profile. `tools/mutation_check.py` and
`tools/postgres_mutation_check.py` ran at the same clean commit; the
100-case catalog does not include a separate mutant of this new cutoff
check. The direct old-code failing regression is the negative control.
`ruff check src tools tests integration` returned exit 0; `mypy src tools`
returned exit 0 over 82 source files.

The public-synthetic v6 packet
`artifacts/integrated-admission-v6-c28fe2d.json` has SHA-256
`1c1b1075bd84c792ace5996b3b8746e0d6146a0f76469cc725fb0a813f3362ac`.
Its separate same-team structural verifier returned exit 0 with
`NO_DISCOVERY` and `HELD`. The pinned-role static inventory
`artifacts/aegis-role-inventory-c28fe2d.json` has SHA-256
`6392db8ca445d1eaf3e43ab4c121d541bf5124bb9a7d5e12ca2f73236a932964`;
it reports 22 definitions, 12 Red Team, all 22 declaring Bash and Read,
zero model calls, `UNVERIFIED` activation and `HELD` qualification. The
public-byte reviewer capsule `artifacts/reviewer-capsule-c28fe2d`
returned exit 0 with `operator.json` SHA-256
`6db79caa22302bb69bc70f712a10d1ea4df77c8f73d462eb9912adcb60d48a2b`;
it dispatched no AEGIS specialist.

The [prior source-bound evidence](../scout-contract-aegis-inventory-3db5d7c/README.md)
records the Scout contract and inventory settings-read remediation.
The nine-row functional MVP matrix remains four local builder
demonstrations, two partial requirements and three unmet requirements;
these states are not an engineering percentage. Licensed real data,
independently owned hidden answers and reviewer runtime, actual AEGIS
Crew and Red Team dispatch, a distinct verdict signer, and hosted CI
remain outstanding. Production remains `NOT_CERTIFIED`.

## Local preservation

The documentation checkpoint `6aeb25cf9cefc911a5d11c1919de32e7f424ee67`
was preserved in `../engineering-evidence/zero-day-local-6aeb25c.bundle`,
SHA-256 `e608314b61a6c4d4672240d9de53ad04862946f0f38270be573f1a1248d6ac8c`.
`git bundle verify` passed, and a fresh local clone restored its exact HEAD
and tree `75bdbe7130af1e483e65bdc78158d1d7f1f7bf9e`; `git fsck --full`
returned exit 0. The 18 selected builder receipts are in
`../engineering-evidence/builder-receipts-c28fe2d.tar.gz`, SHA-256
`e5e7d08d4fa09b0ebf0347006351a2b98787d4a54760bd0cea2f22cf66e157f3`;
`gzip -t` passed. These are local builder backups, not independent custody.
