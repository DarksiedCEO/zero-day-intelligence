# Current clean-pin core mutation calibration

At producer commit `646a30f1fbc56e1b077da086d0fe30e9e7842eb6`, tree
`6a56e4f4ab41cc83534b1ee1ccb5388bc0e6c88d`, the local native run
returned **33/33 killed mutants with 33 clean baselines**. The observed
shell exit was 0. `raw.zip` retains the report and 330 process evidence
files: JUnit, exception classes, stdout/stderr and detector plugin for each
baseline and mutant. `manifest.json` binds their bytes.

```sh
.venv/bin/python assurance/core-mutations-646/verify.py
.venv/bin/python assurance/core-mutations-646/negative.py
```

The verifier checks the source tree, exact Git objects, mutation patches,
selected tests, process classifications and original output. The negative
control accepts an untouched copy and rejects changed manifest/archive
bytes. This is builder calibration evidence. Independent AEGIS assurance
and production certification remain **HELD**.
