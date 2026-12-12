# Core mutation campaign at d722f1c

The clean source-bound builder campaign ran at producer commit
`d722f1c555ba031ab68613c828a92e351ee72181`, tree
`8dc44b6eb55c153601027e1492b4f97d4ab887ab`. It recorded **43/43 killed
mutants** with **43 passing clean baselines** and retained **13/13** original
calibration mutants. `raw.zip` contains the complete report and the stdout,
stderr, JUnit, exception-class and plugin records for both phases of each
mutation. `manifest.json` binds all 431 raw members and the archive bytes.

From the repository root, verify the exact Git source, process evidence and
altered-packet controls with:

```sh
.venv/bin/python assurance/mutations-d722/verify.py
.venv/bin/python assurance/mutations-d722/negative.py
```

The verifier checks the pinned tree and source blobs, test selectors,
mutation patches, clean baseline exits, JUnit accounting and assertion-based
mutant failures. The negative control accepts an untouched packet and rejects
changed manifest identity, changed archive bytes and a rebound source tree.
This is same-team builder calibration, not independent AEGIS assurance or
production certification. Certification remains **HELD**.
