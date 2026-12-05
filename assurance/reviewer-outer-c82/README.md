# Outer reviewer operator rejects false inner success

At producer commit `c82ed004dbb35a0f54f6a294b598c6ec4db5c365`, tree
`35436f31c1f76c617744ad817ce636fe276d0a23`, four source-bound public
transport canaries completed on Python 3.12 and 3.14. Each retained nine
passing native startup controls, twelve passing task-scope controls,
confirmed staging cleanup, one fixed-reader task and a completed outer
operator record. No model or AEGIS specialist ran.

The outer operator now rejects an inner receipt that reports incomplete
transport, failed cleanup, wrong source or fixture, nonzero model calls,
repeated/missing commands or failed controls before publishing its own
success. The focused native reviewer and operator suites passed **53
tests** at this change, including false-return injections.

`raw.zip` retains all twelve reservation, receipt and operator records;
`manifest.json` binds their bytes. Recheck with:

```sh
.venv/bin/python assurance/reviewer-outer-c82/verify.py
.venv/bin/python assurance/reviewer-outer-c82/negative.py
```

The negative control accepts an untouched copy and rejects four altered
cases, including false scope and cleanup claims with recomputed hashes.
These records remain builder evidence. Protected-key custody, specialist
dispatch and independent certification remain **HELD**.
