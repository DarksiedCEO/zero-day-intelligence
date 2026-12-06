# Clean-pin sports mutation calibration

At producer commit `79ef4f73c07f4244c60db3eca6d5a25e3f855621`, tree
`163145e3d0537f1175aa6b1ff6873ee2f1bedb2f`, the local native run
returned **38/38 killed mutants with 38 clean baselines**. The original
13/13 calibration mutants also remain killed. The observed shell exit was 0.
`raw.zip` retains the report and 380 process evidence files, including JUnit,
exception classes, stdout/stderr and detector plugins. `manifest.json`
binds their bytes.

```sh
.venv/bin/python assurance/sports-mutations-79ef4f7/verify.py
.venv/bin/python assurance/sports-mutations-79ef4f7/negative.py
```

The verifier binds the exact Git tree, source blobs, mutant patches,
detectors, process classifications and outputs. The negative control
rejects changed manifest/archive bytes. This is same-team builder evidence.
Independent assurance and production certification remain **HELD**.
