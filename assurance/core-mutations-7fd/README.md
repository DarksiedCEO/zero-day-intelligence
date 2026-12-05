# Current clean-pin core mutation calibration

At producer commit `7fdcc368ff4c5a6972ab4248f1943fd2168a8147`, tree
`da4ed477338c6038c591d3c5c6e23af45ecc2984`, the local native run
returned **33/33 killed mutants with 33 clean baselines**. The observed
shell exit was 0. `raw.zip` retains the report and 330 process evidence
files: JUnit, exception classes, stdout/stderr and detector plugin for each
baseline and mutant. `manifest.json` binds their bytes.

```sh
.venv/bin/python assurance/core-mutations-7fd/verify.py
.venv/bin/python assurance/core-mutations-7fd/negative.py
```

The verifier checks the source tree, exact Git objects, mutation patches,
selected tests, process classifications and original output. The negative
control accepts an untouched copy and rejects changed manifest/archive
bytes. This is builder calibration evidence. Independent AEGIS assurance
and production certification remain **HELD**.
