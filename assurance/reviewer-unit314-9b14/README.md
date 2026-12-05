# Full native Python 3.14 unit profile after reviewer boundary changes

At commit `9b14a25b5bb8f657f0a414d2567ed57e9f130ffb`, tree
`934111ac8ad62225b022e7e4c9b73c30d601c30f`, the complete native
Python 3.14.4 suite passed **1,428 tests**, zero failures, errors or skips,
using installed macOS SDK 15.4 through `GENESIS_TEST_SDK`. The observed
shell exit was 0.

The raw JUnit and SHA-256 manifest are retained. The verifier checks the
bytes, test cases and producer Git tree. The negative control first requires
an untouched packet to pass, then rejects changed manifest and JUnit bytes.

```sh
.venv314/bin/python assurance/reviewer-unit314-9b14/verify.py
.venv314/bin/python assurance/reviewer-unit314-9b14/negative.py
```

This remains builder evidence. Qualified reviewer dispatch and production
certification remain **HELD**.
