# Selected PostgreSQL profile at 8f4b77a

At producer commit `8f4b77a0ea17595df1073bd0b9b8f10cfd8ece44`, tree
`d38392fbcd4a5e0605ad09e3b073a083884f3355`, the source-bound selected
PostgreSQL profile passed **288 tests on Python 3.12 and 288 on Python 3.14**.
Each run had zero failures, errors, or skips; both supervisor and child exits
were zero. The owned noneditable wheels matched all 29 runtime source files.

`raw.zip` retains both complete summaries, JUnit records, and stdout/stderr.
`manifest.json` binds the raw file bytes and archive hash. From the checkout
root, reproduce the same-team packet check and negative controls:

```sh
.venv/bin/python assurance/selected-postgres-8f4/verify.py
.venv/bin/python assurance/selected-postgres-8f4/negative.py
```

The verifier checks the pinned Git tree and source blobs, installed wheel
identity, supervisor and JUnit accounting, and raw artifact hashes. The
negative control accepts an untouched copy and rejects a changed manifest,
changed archive, and rebound failed-test count. These are **builder results**,
not independent AEGIS assurance, hosted CI, or production certification.
Certification remains **HELD**.
