# Closed reviewer receipt and operator boundary

At producer commit `84bde617725c3ec5e37977e9f610669d5c288ad7`, tree
`66a443073f7318731a75a762de6c67a42a25416b`, four source-bound public
transport canaries completed on Python 3.12 and 3.14. Each retained a
canonical reservation, nine passing native startup controls, twelve
passing task-scope controls, confirmed cleanup, one fixed-reader task and
a completed outer operator record. No model ran.

The outer operator now requires the exact 26-field inner success receipt.
It rejects an added certification claim, a different source path or a
contradictory command return. The focused reviewer and operator suites
passed **58 tests** at this change, including these false-return injections.

`raw.zip` retains all twelve reservation, receipt and operator records;
`manifest.json` binds their bytes. Recheck with:

```sh
.venv/bin/python assurance/reviewer-closed-84b/verify.py
.venv/bin/python assurance/reviewer-closed-84b/negative.py
```

The negative control accepts an untouched copy and rejects six altered
cases, including an extra `CERTIFIED` field with recomputed packet hashes.
These records remain builder evidence. Protected-key custody, specialist
dispatch and independent certification remain **HELD**.
