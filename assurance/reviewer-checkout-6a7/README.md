# Public checkout-read denial in reviewer transport

At commit `6a7df77c42e686dc3e2bda103b3f903230de3371`, tree
`25ac16749688c6a4e7760cfbd390d26cf578a3f7`, four source-bound public
synthetic transport canaries completed: fixtures A and B on Python 3.12.14
and 3.14.4. Each recorded nine passing native startup checks and nine
passing actual task-scope checks. The added control denied a sandboxed read
of the known public `docs/GENESIS_MISSION.md` file outside the staged input
scope. The fixed reader task then ran once, the operator record was
published, and the temporary staging root was removed.

`raw.zip` retains the 12 reservation, receipt and operator records;
`manifest.json` binds their bytes. Recheck with:

```sh
.venv/bin/python assurance/reviewer-checkout-6a7/verify.py
.venv/bin/python assurance/reviewer-checkout-6a7/negative.py
```

The negative control first requires an untouched copied packet to pass,
then rejects altered manifest and archive bytes. The checkout probe tests
the public file boundary; it does not read protected calibration answers or
prove that an actual Claude reviewer with Bash is isolated. Model calls
remain zero, specialist activation is **UNVERIFIED**, and certification is
**HELD**.
