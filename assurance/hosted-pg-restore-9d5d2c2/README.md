# Hosted owned PostgreSQL restore — builder evidence

Producer commit `9d5d2c25aba42c869bc15f369d95e9842e15ab86`, tree
`c75096afb15d406fad85081b1d2e0b6eae32b318`.
GitHub [run 49872823803](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/49872823803)
started the separate `postgres-restore` job on a macOS 15 runner. That job
concluded **success** at 2026-12-16 18:33:16 UTC. The overall run's older
core job was canceled after the branch advanced; do not treat the overall
workflow as a successful check at this commit.

Artifact ID `17033328744`, name
`postgres-restore-9d5d2c25aba42c869bc15f369d95e9842e15ab86`, was
downloaded to `../engineering-evidence/postgres-restore-9d5d2c2.zip`, SHA-256
`3a9663348c689454949fefc8b39ee6d2c13c04e5de17470fc6183b43e3a566df`.
Its ZIP integrity was checked. The retained files are:

| File | SHA-256 | Observed result |
| --- | --- | --- |
| `restore-tests.xml` | `e601ee5af61a533f203fd012a58340e1ada6f9973954d4e695b539ab7c1a91c7` | 1 test, 0 failures, 0 errors, 0 skips: owned archive restore and exact replay. |
| `postgres-lab/manifest.json` | `a94ddc03e44cda3e7756fca3b31da837201e8f6787876aed9b8104cb4b9fb4d1` | Source SHA-256 pinned to PostgreSQL 18.7 and four server/helper binary hashes recorded. |
| `postgres-lab/build.log` | `4e300d5f6b2ebebdc5bdef76d365b1ee6d99626dafcb993caa65bc4de8dc319d` | Hosted source build log retained. |

This job precedes the later six-binary archive-tool hash guard and schema
baseline. It is builder-controlled hosted evidence, not independent AEGIS
certification or production backup readiness.
