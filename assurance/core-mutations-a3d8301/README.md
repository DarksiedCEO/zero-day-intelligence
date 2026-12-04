# Core mutation calibration at `a3d8301`

This packet preserves the original clean-pin, 32-defect core mutation run at
commit `a3d830102fd50c687e2b912af17aae0a0e327c15`, tree
`a32d18e69502f8e3367ef6510ff757ead9a0a8b3`. The source map, patch
inputs, detector hashes, JUnit output, exception classes, stdout and stderr
are retained in `raw.zip` and bound by `manifest.json`.

The builder-side result is **32/32 mutants killed with 32 clean baselines**.
The original 13-mutant subset also killed 13/13. This is same-team verification
of mutation evidence, not independent AEGIS assurance or production certification.
Certification remains **HELD**.

Recompute the packet checks from the repository root:

```sh
python3 assurance/core-mutations-a3d8301/verify.py
python3 assurance/core-mutations-a3d8301/negative.py
```

`pack.py` documents the one-time archive construction. It refuses to overwrite
the preserved packet. The raw mutation report includes the exact Python
interpreter, process commands, exit codes, per-mutant classifications and
source identities. The verifier checks those against the pinned Git commit and
requires real JUnit failures in the mutant processes. Neither the archive nor
the verifier establishes reviewer isolation or specialist dispatchability.
