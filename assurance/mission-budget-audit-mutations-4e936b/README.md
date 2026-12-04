# Read-only budget auditor mutation calibration

This packet preserves the actual mutation run at commit
`4e936b347426b5ddcee01ec70173cfa725458205`, tree
`744a3a171cfbaacc30db16c28f3810acaa152ee4`. It is same-team builder
evidence; qualification and certification remain **HELD**.

The exact 14 singular mutation definitions were retained from the prior
catalog. Five designated selectors were changed to the newly added or existing
stronger detectors. Each of Python 3.12.14 and 3.14.4 executed 14 clean
single-case baselines, then 14 mutants using the corrected canonical runner
with `-I -B`. Every baseline passed and every mutant produced an accepted
assertion failure: **28/28 KILLED**. The terminal runner exited zero. This
catalog result does not imply that every possible defect is detectable.

The prior 620dcd6 catalog remains separately preserved with 8 killed, 5
survived and 1 inconclusive per interpreter. Its original results were not
rewritten or relabeled. The exact corrected runner, detector catalog, all 397
raw output files, JUnit, exception class records, source maps, wheel identities
and per-mutant receipts are in this packet. The original `run.py` is preserved
byte-for-byte; it is execution evidence and is not reformatted to satisfy
current style checks.

Verify the packet with:

```sh
python3 -I -B assurance/mission-budget-audit-mutations-4e936b/verify.py
```

The verifier checks the ZIP member inventory, Git source and tree, unchanged
source maps, original patch definitions, exact single-case JUnit, accepted
failure classes and every process output digest. It does not rerun the
mutants or claim independent reviewer activation. No model call, provider,
payment, production database or real spend participated.
