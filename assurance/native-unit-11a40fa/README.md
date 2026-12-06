# Current native full unit profile

At producer commit `11a40faa540fe279f63949f1c1986d2fd71a61cc`, tree
`96673f4eedbfe05355c8c9cbda4d7cb4e507dd56`, the source-bound
`unit` profile passed **1,474 tests** on Python 3.12 and **1,474 tests** on
Python 3.14, with zero failures, errors or skips. Both supervisor and child
exits were zero. The selected noneditable wheels matched all 29 runtime
source files. `raw.zip` retains both complete summaries, JUnit records and
stdout/stderr; `manifest.json` binds their bytes.

```sh
.venv/bin/python assurance/native-unit-11a40fa/verify.py
.venv/bin/python assurance/native-unit-11a40fa/negative.py
```

The verifier checks the exact Git tree and source blobs, installed runtime
identity, supervisor/JUnit accounting and raw artifact hashes. Its three
negative controls reject changed manifest bytes, changed archive bytes and
a rebound failed test count. These are same-team builder results, not hosted
CI or independent assurance. Production remains **NOT_CERTIFIED**.
