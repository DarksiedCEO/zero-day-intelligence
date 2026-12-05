# Local workflow evidence replay while hosted CI is blocked

At source commit `7fdcc368ff4c5a6972ab4248f1943fd2168a8147`, tree
`da4ed477338c6038c591d3c5c6e23af45ecc2984`, all **64 retained
assurance verifiers** listed in that revision's laboratory workflow exited
0 when run locally. The synthetic negative fixture returned
`NO_DISCOVERY` with certification `HELD`. The local subprocess record and
its SHA-256 manifest are retained here.

```sh
.venv/bin/python assurance/local-workflow-7fd/verify.py
.venv/bin/python assurance/local-workflow-7fd/negative.py
```

This is a same-team consistency check of recorded local results. It cannot
independently prove every subprocess ran. The companion mutation packet
retains original JUnit/process bytes. GitHub Actions jobs remain blocked
before steps by the account limit, and local replay does not substitute for
hosted CI or independent assurance.
