# Local workflow evidence replay while hosted CI is blocked

At source commit `646a30f1fbc56e1b077da086d0fe30e9e7842eb6`, tree
`6a56e4f4ab41cc83534b1ee1ccb5388bc0e6c88d`, the 40 retained
assurance verifiers listed in that revision's laboratory workflow exited 0
when run locally. The synthetic negative fixture returned `NO_DISCOVERY`
with certification `HELD`. The recorded output and its SHA-256 manifest are
retained here. Recheck with:

```sh
.venv/bin/python assurance/local-workflow-646/verify.py
.venv/bin/python assurance/local-workflow-646/negative.py
```

This is a same-team consistency check of recorded local subprocess results.
It cannot independently prove that the commands ran. The separate current
core mutation packet retains original JUnit/process bytes. GitHub Actions
jobs were blocked before steps by the account limit, and this local replay
does not substitute for hosted CI or independent assurance.
