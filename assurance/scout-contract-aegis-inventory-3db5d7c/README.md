# Scout contract and AEGIS grant inventory: local builder evidence

Base `eb7dd0d` and tested head
`3db5d7c8ae0f41f21eafb7b7c45ed7b308885f23`, tree
`7e82f30c7c3fc51c272f86f6d787eb5b7b5676d3`, branch
`codex/genesis-implementation`. The implemented paths are
`src/zero_day/specialist_genomes.py`, `tools/aegis_role_inventory.py`,
`tests/test_specialist_genomes.py`, `tests/test_aegis_role_inventory.py`,
and lint-only changes to `src/zero_day/source_controller.py` and
`tools/postgres_mutation_check.py`. Commits: `198f6dc` Scout draft binding,
`d807622` static AEGIS inventory, `570f863` bounded settings read, and
`3db5d7c` lint closure. No GitHub contact, merge, deployment, paid call or
canonical AEGIS modification occurred.

| Exact-source local run | Result | Summary SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit | exit 0; 1,940 tests, 0 failures/errors/skips | `c436161824a4d90d98d8008f506896096d40267947aa4990614a6748adfad507` |
| Python 3.14 installed-wheel unit | exit 0; 1,940 tests, 0 failures/errors/skips | `8dda3909df096fc2173d6ca68b0a92819f1520749e8ebb33712d87f5e09f0f95` |
| Python 3.12 selected PostgreSQL | exit 0; 610 tests, 0 failures/errors/skips | `91bcbf91095ed1eff85d45c9105d8805c5724cdb9dd864a53bf801f2260a3d1b` |
| Python 3.14 selected PostgreSQL | exit 0; 610 tests, 0 failures/errors/skips | `248f4ecb8fbbea683e31b483129c0b3b831265e062a5cab3fa513ae8215255af` |
| General planted defects | exit 0; 76/76 caught | `b2452b3deb0c237e49c50f37b19ce602994c8947a4a856776e2f8604c77cd3a2` |
| Owned PostgreSQL planted defects | exit 0; 100/100 caught | `6ccc517e7faf68e8c22d4ce84c86d7df982b35758b5695a471a6a998138f0d1f` |
| Local readiness checker | exit 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` | `a28defe8f67dbf267d87032df894f8e47d008a48883f4f7423b0492864955e75` |

Installed wheels were refreshed offline with `uv sync --frozen --no-editable
--offline --reinstall-package zero-day-intelligence` for `.venv` and
`.venv314`. Each fixed profile was run through `tools/verify_laboratory.py`
with `--profile unit` or `--profile selected-postgres`, the matching
`--interpreter`, the MacOSX15.4 SDK, and its named `artifacts/verify-3db5d7c-*`
output. `tools/mutation_check.py` and `tools/postgres_mutation_check.py`
wrote `artifacts/mutations-3db5d7c-core` and `-pg`. `tools/qualification_readiness.py`
read only those six fixed profile directories. The individual summary files
record exact argv, exit state, source commit/tree and artifact hashes.
`ruff check src tools tests` returned exit 0; `mypy src tools` returned exit 0
with 82 source files checked.

The data-only Scout draft binding checks the singular registry task,
`OBSERVE`, structural metadata schemas, fixed wire fields and input cap,
worker file SHA-256 and expected sandbox policy. It remains
`DRAFT_UNQUALIFIED`. A same-team read-only hostile reviewer found that
policy values do not attest that later runtime dispatch actually calls the
sandbox; this limitation is recorded in `docs/SPECIALIST_GENOMES.md`.
The separate bounded `SourceController` Scout runtime path and atomic
retraction regression remain builder tested. Other Scout paths still run
in-process; 26-role activation is absent.

The static AEGIS inventory at `artifacts/aegis-role-inventory-3db5d7c.json`
has SHA-256 `03da8a51a8df2723b4a9363e28a41b5e7c19d25b8f8c993123d9e9f9c3f196a2`.
It binds the local tool commit/tree and pinned canonical AEGIS
`7085b69661fb7e83557f74e0a75b74c7ca9e8e6a` /
`9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784` Git objects. It found
22 role definitions, including 12 Red Team; all 22 declare Bash and Read.
Installed Claude settings were read through no-follow, bounded descriptors,
and only sanitized grant/hook observations were emitted. A same-team hostile
review found the initial check-then-read settings race in `d807622`;
`570f863` fixed it with a symlink-swap, hardlink and oversize regression.
The first `d807622` mypy run also found three type errors, fixed at
`570f863`. The inventory reports zero model calls, reviewer activation
`UNVERIFIED`, qualification `HELD`, and certification `NOT_CERTIFIED`.

The public-synthetic v6 packet `artifacts/integrated-admission-v6-3db5d7c.json`
has SHA-256 `595130779f09e7fb72192cdee72e5b73fd9b1838087b9eb99faa5b6b22240895`.
Its separate same-team structural verifier returned exit 0 and reports
`NO_DISCOVERY` and `HELD`. The local public-byte reviewer transport capsule
at `artifacts/reviewer-capsule-3db5d7c` returned exit 0 with `operator.json`
SHA-256 `e09719efa3afdb15d58acfc1c262d3568c847ac8dd4dd49e5dcdb43361fc93c3`;
it made zero model calls and leaves activation `UNVERIFIED`.

The nine-row functional MVP matrix remains four builder demonstrations,
two partly implemented requirements and three unmet requirements; this is
an evidence-state count, not a percentage of completion. Licensed real data,
independently owned hidden answers and reviewer runtime, actual AEGIS Crew
and Red Team dispatch, a distinct verdict signer, and hosted CI remain
unavailable. Production remains `NOT_CERTIFIED`.

The local Git bundle `../engineering-evidence/zero-day-local-0623347.bundle`
has SHA-256 `b32fb94d2298a82d1f696ba4e0a0e6bf8886aab583d6665075c4c25155f940ff`.
`git bundle verify` returned exit 0. A separate checkout restored commit
`0623347abab9214b37361385c35c49ac5c0807e8`, tree
`689e78a9df081f4fc2f5820afde07d25f7f3d4ba`; `git fsck --full`
returned exit 0. The compact receipt archive
`../engineering-evidence/builder-receipts-3db5d7c.tar.gz` has SHA-256
`cbf3e1f32ef10d582322fe41d6b101950bb096a5fa63da13f1b09ee30b5ee06e`;
`gzip -t` returned exit 0. These are same-host local backups, not independent
assurance. This index paragraph is committed after the bundle it describes.
