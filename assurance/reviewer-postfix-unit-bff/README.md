# Full native regression after reviewer cleanup ordering fix

At commit `bffac1406a919418be54e26c41e33225963c7393`, tree
`29dcca18420d98952d765ac5b1b6b7ecc97e02f6`, the complete native
unit suite passed **1,430 tests** on Python 3.12.14 and **1,430 tests** on
Python 3.14.4. Both runs had zero failures, errors or skips and exit code 0.
They used the installed macOS SDK 15.4 through `GENESIS_TEST_SDK`.

The two raw JUnit files and SHA-256 manifest are retained. The verifier
checks their bytes, cases and producer Git tree. The negative control first
requires an untouched packet to pass, then rejects changed manifest and
both raw JUnit files.

```sh
.venv/bin/python assurance/reviewer-postfix-unit-bff/verify.py
.venv/bin/python assurance/reviewer-postfix-unit-bff/negative.py
```

These are builder regression results. Qualified reviewer activation and
production certification remain **HELD**.
