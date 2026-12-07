# Synthetic sports source native unit profile

At producer commit `c205f567295a2a21e50918686077916bb134cfac`, tree
`98234843e0ce9a73e805970f8cc7ae62b56fcd39`, the full source-bound
`unit` profile passed **1,484 tests** on Python 3.12 and **1,484 tests** on
Python 3.14, with zero failures, errors or skips. Both supervisor and child
exits were zero. The installed regular wheels matched all 29 runtime source
files. `raw.zip` retains both summaries, JUnit files and stdout/stderr.
`manifest.json` binds all eight files.

```sh
.venv/bin/python assurance/sports-source-unit-c205/verify.py
.venv/bin/python assurance/sports-source-unit-c205/negative.py
```

The verifier checks Git source identity, installed runtime identity and
JUnit/child accounting. Three negative controls reject changed manifest
or archive bytes and a rebound failure count. This is same-team builder
evidence; hosted CI and independent assurance remain held.
