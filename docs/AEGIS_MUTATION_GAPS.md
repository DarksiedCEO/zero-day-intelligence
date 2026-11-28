# AEGIS mutation verification supplement

The separate original pinned-harness execution reported **66 of 68 mutants
caught**. The survivors were `fs-unisolated-allowed` and `object-type-unchecked`.
This supplement does not change that result or modify canonical AEGIS.

Run from Zero-Day with a new evidence directory:

```sh
.venv/bin/python -I tools/aegis_mutation_gaps.py \
  --aegis-source /absolute/path/to/pinned/aegis-assurance-source \
  --output-dir artifacts/aegis-mutation-gaps
```

The tool requires commit `7085b69661fb7e83557f74e0a75b74c7ca9e8e6a` and tree
`9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`. It reads the exact two mutation
definitions from the pinned harness, copies the validator into a new evidence
directory, and applies each mutation once in a disposable copy. Four subprocess
probes preserve raw output, command receipts, exit codes and SHA-256 digests.

## Filesystem isolation admission

On macOS, the existing unisolated-filesystem refusal test skips because the real
backend reports filesystem isolation. That leaves its alternate-platform branch
unexercised. The supplement substitutes a controlled backend that reports a
successful network self-test and `fs_isolated=False`. The actual pinned validator
must refuse replay admission with exit 3. Removing precisely that guard must
change admission to accepted. This constitutes a supplemental detector for the
missing guard.

The synthetic finder output contains no findings and no reproduction command.
The controlled backend refuses all command execution. Thus the test never runs
untrusted code without isolation, even when testing the deliberately weakened
copy. Its minimal finder contract is a validator test fixture, not an activated
or calibrated specialist. This is evidence of guard behavior, not proof of an
isolated reviewer environment.

## Git object type guard

A real local Git blob is supplied where `Subject.files()` expects a commit.
Both the base and `object-type-unchecked` copy must reject it. The base rejects
its type immediately; the mutant subsequently re-hashes the content with the
expected type and rejects the mismatch. No fabricated `cat-file` output is used.

For this probe, removing the early type check preserves the observable safety
property. The supplement records `EQUIVALENT_BEHAVIOR_OBSERVED`, not a killed
mutation or a reproduced acceptance vulnerability. This is a narrow observed
equivalence with a retained defense, not a proof covering every possible Git
input. Diagnostic-text differences are preserved as evidence but do not count
as security failures.

## Result boundaries

The tool exits nonzero if the filesystem detector cannot distinguish the exact
mutation, if either wrong-type object is accepted, if the pin differs, or if a
probe fails. A successful supplement establishes its stated checks only. The
original 66/68 result stays intact; no combined 68/68 score is claimed. Builder
evidence does not establish independent assurance, specialist calibration,
production readiness or certification.
