# Public AEGIS checkout read denial in reviewer transport

At producer commit `049f89e19ec0d47bf8acf319bc38abdb3ab6bf37`, tree
`b51ca07689bf18c112393276270f0d87eb60fb6b`, four source-bound public
synthetic transport canaries completed: fixtures A and B on the installed
Python 3.12 and 3.14 runtimes. Each recorded nine passing native startup
checks and ten passing actual task-scope checks. The added control denied a
sandboxed read of the known public `crew/CREW.md` file in the pinned AEGIS
checkout, outside the staged input scope. The fixed reader ran once, the
operator record was published, and the temporary staging root was removed.

`raw.zip` retains all twelve reservation, receipt and operator records;
`manifest.json` binds their bytes. Recheck with:

```sh
.venv/bin/python assurance/reviewer-aegis-boundary-049/verify.py
.venv/bin/python assurance/reviewer-aegis-boundary-049/negative.py
```

The negative control first requires an untouched copied packet to pass,
then rejects altered manifest and archive bytes. The probe tests a public
file boundary in the canonical AEGIS checkout. It does not read protected
calibration answers or prove that an actual Claude reviewer with Bash is
isolated. Model calls remain zero, specialist activation is **UNVERIFIED**,
and certification is **HELD**.
