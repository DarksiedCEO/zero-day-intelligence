# Synthetic sports source mutation calibration

At producer commit `645e951bc5112adf5669d085b14c22c820c82ad4`, tree
`a754f61c055ca8b023858ca9dfa966aa3c54e76d`, the native mutation
campaign returned **43/43 killed mutants with 43 clean baselines** and exit
zero. The original 13/13 calibration mutants remained killed. Five new
mutants probe duplicate JSON keys, outcome-label admission, a false synthetic
marker, forged source hashes and the source-byte size bound.

The first attempt at `8216127cabe65ed849b41938d4d3cf02343127eb`, tree
`6a6108f3025cb63c8cd5e468b20a5c01fd1a2219`, exited nonzero at
**42/43**. Its oversized mutant survived because the test's oversized input
was invalid JSON. A valid oversized synthetic document was then added; the
failed report is retained as `failed-report.json` with a manifest hash.

`raw.zip` retains the successful report and 430 process evidence files.
`manifest.json` binds the archive and the failed report.

```sh
.venv/bin/python assurance/sports-source-mutations-645/verify.py
.venv/bin/python assurance/sports-source-mutations-645/negative.py
```

The verifier checks the exact Git trees, source and detector blobs, patches,
clean baselines, selected failures and the earlier survivor. Three negative
controls reject changed manifest, successful archive and failed-attempt
bytes. This is same-team builder calibration, not independent assurance.
Production remains **NOT_CERTIFIED**.
