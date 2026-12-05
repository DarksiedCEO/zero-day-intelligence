# Public checkout write-authority denial in reviewer transport

At producer commit `ce7b50ea8389fa11c2b6384e7fce001ea14ffb14`, tree
`e0d1a79dc99fec30a76d032fbc9eb293d3f62af4`, four source-bound public
synthetic transport canaries completed: fixtures A and B on the installed
Python 3.12 and 3.14 runtimes. Each recorded nine passing native startup
checks and twelve passing actual task-scope checks. The added controls denied
opening public files in both the Zero-Day and pinned AEGIS checkouts for
writing. The probe used `O_WRONLY` without truncation or writes, so even a
mistakenly allowed open would not change file contents. The fixed reader ran
once, the operator record was published, and the staging root was removed.
The canonical AEGIS checkout remained clean.

`raw.zip` retains all twelve reservation, receipt and operator records;
`manifest.json` binds their bytes. Recheck with:

```sh
.venv/bin/python assurance/reviewer-write-ce7/verify.py
.venv/bin/python assurance/reviewer-write-ce7/negative.py
```

The negative control first requires an untouched copied packet to pass,
then rejects altered manifest and archive bytes. These checks do not prove
that an actual Claude reviewer with Bash is isolated from protected keys or
the implementation branch. Model calls remain zero, specialist activation
is **UNVERIFIED**, and certification is **HELD**.
