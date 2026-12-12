# Native full unit profile at 8f4b77a

At producer commit `8f4b77a0ea17595df1073bd0b9b8f10cfd8ece44`, tree
`d38392fbcd4a5e0605ad09e3b073a083884f3355`, the source-bound `unit`
profile passed **1,505 tests** on Python 3.12 and **1,505 tests** on Python
3.14, with zero failures, errors or skips. Both supervisor and child exits
were zero. The selected noneditable wheels matched all 29 runtime source
files. `raw.zip` retains both full summaries, JUnit records and stdout/stderr;
`manifest.json` binds their bytes.

```sh
.venv/bin/python assurance/native-unit-8f4/verify.py
.venv/bin/python assurance/native-unit-8f4/negative.py
```

The verifier checks the exact Git tree and source blobs, installed runtime
identity, supervisor/JUnit accounting and raw artifact hashes. Three negative
controls reject changed manifest bytes, changed archive bytes and a rebound
failed test count. These are same-team builder results. Hosted CI did not run,
independent assurance remains held, and production is **NOT_CERTIFIED**.
