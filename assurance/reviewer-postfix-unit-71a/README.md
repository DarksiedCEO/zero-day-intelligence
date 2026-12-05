# Full native regression after reviewer symlink controls

At commit `71acb78b2fb3355b71e27db45665a57afd423bfb`, tree
`18ba88b7b870c2ec2152d4b974b15e7aa9d4b148`, the complete native
unit suite passed **1,452 tests** on Python 3.12.14 and **1,452 tests** on
Python 3.14.4. Both runs had zero failures, errors or skips and exit code 0.
They used installed macOS SDK 15.4 through `GENESIS_TEST_SDK`.

The two raw JUnit files and SHA-256 manifest are retained. The verifier
checks their bytes, cases and producer Git tree. The negative control first
requires an untouched packet to pass, then rejects changed manifest and
both raw JUnit files.

```sh
.venv/bin/python assurance/reviewer-postfix-unit-71a/verify.py
.venv/bin/python assurance/reviewer-postfix-unit-71a/negative.py
```

These are builder regression results. Qualified reviewer activation and
production certification remain **HELD**.
