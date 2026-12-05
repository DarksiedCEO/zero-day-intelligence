# Reviewer operator reservation binding

At producer commit `14ee2643b7849549faf7ec03d454d595daeeb118`, tree
`dca9dd9125f67f76377d6d3041c36e00886c56ac`, four source-bound public
transport canaries completed on Python 3.12 and 3.14. Each retained a
canonical immutable reservation, nine passing native startup controls,
twelve passing task-scope controls, confirmed staging cleanup, one fixed
reader task and a completed outer operator record. The operator bound the
original reservation and inner receipt hashes. No model ran.

The outer operator now checks the reservation's attempt, fixture and held
authority fields before publication and checks the same file identity again
after its source postflight. A changed or foreign reservation prevents
`operator.json`. The focused reviewer and operator suites passed **55 tests
per runtime** at this change, including reservation mismatch and postflight
mutation injections.

`raw.zip` retains all twelve reservation, receipt and operator records;
`manifest.json` binds their bytes. Recheck with:

```sh
.venv/bin/python assurance/reviewer-reservation-14e/verify.py
.venv/bin/python assurance/reviewer-reservation-14e/negative.py
```

The negative control accepts an untouched copy and rejects five altered
cases, including a false reservation hash with recomputed packet hashes.
These records remain builder evidence. Protected-key custody, specialist
dispatch and independent certification remain **HELD**.
