# Full native regression after closed reviewer operator protocol

At commit `18bd1b807a45de645e64c377682be8b0f0f1d7f9`, tree
`1ae8b892c788bf1cc81e9d753eef565ea7a310d2`, the complete native
unit suite passed **1,449 tests** on Python 3.12.14 and **1,449 tests** on
Python 3.14.4. Both runs had zero failures, errors or skips and exit code 0.
They used installed macOS SDK 15.4 through `GENESIS_TEST_SDK`.

The two raw JUnit files and SHA-256 manifest are retained. The verifier
checks their bytes, cases and producer Git tree. The negative control first
requires an untouched packet to pass, then rejects changed manifest and
both raw JUnit files.

```sh
.venv/bin/python assurance/reviewer-postfix-unit-18b/verify.py
.venv/bin/python assurance/reviewer-postfix-unit-18b/negative.py
```

These are builder regression results. Qualified reviewer activation and
production certification remain **HELD**.
