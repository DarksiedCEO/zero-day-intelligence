# Held synthetic advertising owner writes: local builder evidence

Tested source commit `adee50a8fac9fa881fce4eed1a8065dc6c07230f`, tree
`208cae318fc6188f03101d9cdeeb8d1a923a4b26`, branch
`codex/genesis-implementation`. This checkpoint extends the prior v3 source
checkpoint `4c4a3f548f09a29332aac0ab74e64687dbd466f1`. Main code and
test changes since v3: `src/zero_day/durable_advertising_admission.py`,
`integration/postgres/test_durable_advertising_admission.py`,
`tools/run_durable_admission_lab.py`,
`tools/verify_durable_admission_packet_v4.py`,
`integration/postgres/test_integrated_admission_lab.py`,
`tools/postgres_mutation_check.py`,
`tests/test_postgres_mutation_runner.py`, and
`docs/DURABLE_ADMISSION_LAB.md`.

| Local run | Exit/result | Primary SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile | 0; 1,865 tests, 0 failures/errors/skips | `92dd166048917f4123bcc9b243a72fdcafe14a0e98807d380266495af0d24571` |
| Python 3.14 installed-wheel unit profile | 0; 1,865 tests, 0 failures/errors/skips | `be40543bd0f1c1ef6c09b4f3d7cf2b71a792693d903ed35251a5330ac2440860` |
| Python 3.12 selected PostgreSQL profile | 0; 596 tests, 0 failures/errors/skips | `72723b086a3dd4391fa7054a9829e4127f0ceb3513c5ede39e39f27759341c35` |
| Python 3.14 selected PostgreSQL profile | 0; 596 tests, 0 failures/errors/skips | `d29f6d9f58c0f1da467f396e39754c18300e3487ed68d9d02cc48ffe21eeaa99` |
| General planted defects | 0; 74/74 caught | `eee1ede0e0edea70767ed4d2ddcb2f79d60b65073372bc6bec47fbedb8948b19` |
| Owned PostgreSQL planted defects | 0; 93/93 caught | `378559ecd39a7ba011893a72c5feb908f1d1a82d6382904c0f82af7c5dd96538` |
| Local readiness checker | 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` | `bb5c43da2caae91b293f0596e6bf2137ae24034c8e5e723b8afe53624c091e9d` |

The version 4 public-synthetic runner returned exit 0,
`PASS_BUILDER_ONLY`, `NO_DISCOVERY`, certification `HELD`. Packet
`artifacts/integrated-admission-v4-adee50a.json` has SHA-256
`e4e657f65c9bfd87d6a8a2ab47a253d6a393085c13f44c98def4294ebe9519d5`.
Its same-team structural verifier returned exit 0 against that exact digest
and source commit/tree. The packet binds two durable HELD sports admissions,
one current synthetic advertising source, and owner-stored advertising
forecast and outcome inputs. The score is recomputed from stored inputs.
The advertising submission receipt is in-memory; there is no separate
durable advertising admission row or score row. Source-current checks are
sequential and do not prove one atomic cross-domain snapshot. Fixture
outcomes are constructed in the same process, so this is not a sealed
holdout or evidence of predictive skill or advertising lift.

At source commit `99761752954deb82d62e4af9383d2ecde5f484a4`, both fixed
unit profiles returned exit 1 with 11 catalog contract failures each: the
PostgreSQL mutation catalog had grown from 90 to 93, while its exact-count
tests still asserted 90. The new source checkpoint preserved the old 90
entries by hash, asserted the three new entries and collected their
detectors. Targeted catalog tests returned 36/36 before the clean profiles
above. The failed receipts remain under `artifacts/verify-9976175-*`.

The advertising gate reports lost database commit acknowledgment as
uncertain; local negative tests showed the owner row can exist after that
failure and a blind retry is denied. A hostile read-only review found and
prompted a fix for an unstructured PostgreSQL exception in the version 4
final readback. The focused negative test returned a fail-closed `DemoDenied`.
These reviews and tests are same-team builder checks, not independent AEGIS
Crew or Red Team activation. An older SourceController concurrency test has
one unexplained intermittent failure in the prior evidence record; no cause
has been proven.

The full local Git bundle
`../engineering-evidence/zero-day-local-e97e51a.bundle` has SHA-256
`ad6035ab1f80290e67c5f2ffefc0a6d7bf9775b496cb5c173e515ec79a066f67`.
`git bundle verify` returned exit 0; a separate clean checkout restored
commit `e97e51a5a78df1cd0fdd659559955604ae0aa09c` and tree
`4c4b3b34ecb1be310c25975aba9c90c8397e0ad6`, and `git fsck --full`
returned exit 0. The compact local receipt archive
`../engineering-evidence/builder-receipts-adee50a.tar.gz` has SHA-256
`54e2e8109b7b93921e5b61c4a3838153415d737742281fa73727b077868c682e`.
These are same-host backups, not independent assurance.

No GitHub contact, paid provider, deployment or canonical AEGIS modification
occurred. Real licensed data, independent holdout custody, actual AEGIS
Crew/Red Team dispatch, separate signer and hosted CI remain outstanding.
Production remains `NOT_CERTIFIED`.
