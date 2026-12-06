# Full native regression after synthetic sports intake

At commit `4b2a053d66d986c77d593a0479d3644022483739`, tree
`55e2667ae49aa83b923b61eba0c4d8766fd50914`, the complete native
unit suite passed **1,472 tests** on Python 3.12 and **1,472 tests** on Python
3.14, with zero failures, errors or skips. Both source-bound supervisors
confirmed child exit zero, normal reaping, unchanged tracked source and
matching noneditable installed wheel bytes.

`raw.zip` retains the original summaries, JUnit files, stdout and stderr.
`manifest.json` binds the eight files and archive. Recheck with:

```sh
.venv/bin/python assurance/sports-unit-4b2/verify.py
.venv/bin/python assurance/sports-unit-4b2/negative.py
```

The negative control rejects changed manifest, archive and a rebound false
test count. This is same-team builder regression evidence. It does not prove
real sports predictive skill, licensing or production certification.
