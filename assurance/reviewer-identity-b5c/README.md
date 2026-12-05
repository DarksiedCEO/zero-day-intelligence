# Reviewer process identity controls

At producer commit `b5c2f4666d1fb732625fdfb459667487f442fc64`, tree
`346f74eba328c85074c95f146ebc789889bdb141`, four source-bound public
transport canaries completed on Python 3.12 and 3.14. Each retained nine
passing native startup controls, fifteen passing actual scope controls,
confirmed staging cleanup, one fixed-reader task and an outer operator record.
The scope process reported UID, effective UID, GID and effective GID equal to
the trusted parent. No model ran.

`raw.zip` retains twelve reservation, receipt and operator records;
`manifest.json` binds their bytes. Recheck with:

```sh
.venv/bin/python assurance/reviewer-identity-b5c/verify.py
.venv/bin/python assurance/reviewer-identity-b5c/negative.py
```

The negative control accepts an untouched copy and rejects eight altered
cases, including a false effective identity with recomputed packet hashes.
This remains same-team builder evidence. The matching identity is the local
implementation owner's account, not a distinct reviewer. Protected-key
custody, qualified specialist activation and certification remain **HELD**.
