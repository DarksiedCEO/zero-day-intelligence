# Native full unit profile at f079bc9

At producer commit `f079bc985a0a0b817d6aa811b1bd34fb1fa06dea`, tree
`07284d34f215c798fdecb28d79e2b8e89219f753`, the source-bound `unit`
profile passed **1,495 tests** on Python 3.12 and **1,495 tests** on Python
3.14, with zero failures, errors or skips. Both supervisor and child exits
were zero. The selected noneditable wheels matched all 29 runtime source
files. `raw.zip` retains both full summaries, JUnit records and stdout/stderr;
`manifest.json` binds their bytes.

```sh
.venv/bin/python assurance/native-unit-f079/verify.py
.venv/bin/python assurance/native-unit-f079/negative.py
```

The verifier checks the exact Git tree and source blobs, installed runtime
identity, supervisor/JUnit accounting and raw artifact hashes. Three negative
controls reject changed manifest bytes, changed archive bytes and a rebound
failed test count. These are same-team builder results. Hosted CI did not run,
independent assurance remains held, and production is **NOT_CERTIFIED**.
