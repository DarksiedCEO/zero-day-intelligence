# Full native regression after reviewer identity controls

At commit `f20772c9f65ce704b994829639deaf1bb5760d83`, tree
`dad20aa9cfe6aca28413a85ee48d498016ac3c38`, the complete source-bound
native unit suite passed **1,456 tests** on Python 3.12 and **1,456 tests** on
Python 3.14, with zero failures, errors or skips. Both child processes exited
zero and were reaped normally; the supervisor confirmed unchanged tracked
source and matching installed wheel bytes.

`raw.zip` retains both original supervisor summaries, JUnit files, stdout and
stderr. `manifest.json` binds each file and the archive. Recheck with:

```sh
.venv/bin/python assurance/reviewer-identity-unit-f207/verify.py
.venv/bin/python assurance/reviewer-identity-unit-f207/negative.py
```

These are builder regression results. Independent reviewer activation and
production certification remain **HELD**.
