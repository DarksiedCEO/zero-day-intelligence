# Reviewer staging cleanup before success publication

At producer commit `3cfc06f84a742ffc8aba6b9fbf8311da3c17d6aa`, tree
`f82834f7fc5f9de96f2aae15b6e2db62b4f97902`, four source-bound public
synthetic transport canaries completed on Python 3.12 and 3.14. Each has
nine passing native startup controls, twelve passing scope controls, one
fixed-reader task, a completed operator record and a confirmed staging
cleanup field in the inner receipt. No model or AEGIS specialist ran.

The source now removes the temporary staging root and checks its absence
before publishing a success receipt. Native regressions inject both a
cleanup exception and a cleanup that leaves the root behind; neither can
publish a receipt. The focused suite passed **23 tests** at this change.

`raw.zip` retains all twelve reservation, receipt and operator records;
`manifest.json` binds their bytes. Recheck with:

```sh
.venv/bin/python assurance/reviewer-cleanup-3cf/verify.py
.venv/bin/python assurance/reviewer-cleanup-3cf/negative.py
```

The negative control accepts an untouched copy and rejects four altered
cases, including false scope and cleanup claims with recomputed receipt,
operator and archive hashes. These records remain builder evidence.
Protected-key custody, specialist dispatch and independent certification
remain **HELD**.
