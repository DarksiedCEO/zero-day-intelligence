# Scoped synthesis and evaluator builder evidence

Tested source commit `fcc0bdee3e073f36f3b5695a83888a1dfbdb0cf6`, tree
`0d1a88326b028502e8c6878cc2713316a8858339`. Base commit
`a65408f464eea77ff78da521c65f9be8b3fc4b8c`. This index is written
after the clean-source tests; it is not a source-bound test of its own commit.

| Local run | Result | SHA-256 of primary receipt |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile v17 | 1,850 passed; 0 failures, errors or skips | `c1b7e707b15d74f822fead0effb757343d01fab9d6fc2ea4e3718c2a7f01b883` |
| Python 3.14 installed-wheel unit profile v17 | 1,850 passed; 0 failures, errors or skips | `929c0c4740bf31af644695d053800eb3d603c52da02b50befbffe5ca878fa848` |
| Python 3.12 selected PostgreSQL profile v17 | 587 passed; 0 failures, errors or skips | `7c82f03bc0b37aaa0ccfd2dd7a2f0ac4b16947b77153ebb8c944983416f2734f` |
| Python 3.14 selected PostgreSQL profile v17 | 587 passed; 0 failures, errors or skips | `56cdd269af1a680f0826b0b4d7180d752dc40e016ca04693b0339da3b22fd9c8` |
| General planted-defect campaign | 70/70 killed; exit 0 | `ed754d0451ff7da7bb43305a6269c30e43ab8aad64e2dcbd20c12ff20d5436b8` |
| Owned PostgreSQL planted-defect campaign | 90/90 killed; exit 0 | `3a6c6ee994db751f6d8ce099ae10c3554f3b9f61f33b45305b69a80c16a50ddd` |
| Local readiness checker | `LOCAL_BUILDER_EVIDENCE_CONSISTENT`; qualification `HELD`; exit 0 | `89f2c95e584d36e0a7d306caf29fc43c478ced264774518b4e8ec4110c4a2420` |

The source-bound full unit run under native macOS isolation permissions
passed 1,850 tests in 223.58 seconds. An earlier unprivileged run was stopped
after 24 isolation-related failures and 536 passes because Seatbelt controls
could not be exercised there; it is not a passing test run. An unprivileged
general mutation run returned exit 1 with two inconclusive isolation mutants;
the rerun with native permissions caught all 70. The first 3.14 fixed-profile
receipts used the 3.12 receipt driver despite selecting the 3.14 test
interpreter. The readiness checker rejected those receipts. The replacement
`*-314-native` receipts above used Python 3.14.4 for both driver and tests.

The opt-in two-admission synthetic lab returned exit 0, `PASS_BUILDER_ONLY`,
`NO_DISCOVERY` and `HELD`. Packet `artifacts/integrated-admission-fcc0bde.json`
has SHA-256 `71b6af623a573a24b656a1931eef53e674f57231acb83e1516926e2f0b3f047c`.
The same-team structural verifier returned exit 0 when given its required
absolute packet path and hash. An initial invocation with a relative path
returned exit 2; that was a command error. The packet checks the new source
commit and tree. It does not prove real data, a live provider, an independent
holdout or an independent signer.

The new isolated Synthesizer preflight applies only to the `SourceController`
path that supplies a dispatch principal and clock. It checks exact local
definition/permission scope, copied worker bytes and a fresh clock immediately
before launch. The positive boundary test uses a fake sandbox; other existing
tests exercise the real local sandbox. Older controller paths still use the
direct laboratory call. The registry derives hashes from mutable local source
bytes, so these checks establish consistency, not signed provenance or
specialist qualification. The evaluator now rejects unchecked malformed case
fields with generic errors; its tests cover hostile timezone callbacks and
private-value non-time fields.

No GitHub, external provider, paid call, deployment or canonical AEGIS change
occurred. AEGIS Crew and Red Team dispatch, protected holdouts, licensed real
data, hosted CI and a separate verdict authority remain outstanding.
Production remains `NOT_CERTIFIED`.
