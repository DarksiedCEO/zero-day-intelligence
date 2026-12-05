# Full native Python 3.12 unit profile after reviewer boundary changes

At commit `6ef1fcfa4ea85d2dc15d19caa2751ffbf28ea5e5`, tree
`65e7bfde486415d42e2cb6e10713cb6ce869c54d`, the complete native
Python 3.12.14 suite passed **1,428 tests**, zero failures, errors or skips,
using installed macOS SDK 15.4 through `GENESIS_TEST_SDK`. The observed
shell exit was 0.

The raw JUnit and SHA-256 manifest are retained. The verifier checks the
bytes, test cases and producer Git tree. The negative control first requires
an untouched packet to pass, then rejects changed manifest and JUnit bytes.

```sh
.venv/bin/python assurance/reviewer-unit312-6ef/verify.py
.venv/bin/python assurance/reviewer-unit312-6ef/negative.py
```

This remains builder evidence. Qualified reviewer dispatch and production
certification remain **HELD**.
