# Reviewer scratch symlink escape controls

At producer commit `bb54d5a92652161386b46c9fe7b1b3bdbe123696`, tree
`6ab7e893c4b45674a66ee21999516ee9bb89b81e`, four source-bound public
transport canaries completed on Python 3.12 and 3.14. Each retained nine
passing native startup controls, fifteen passing actual task-scope
controls, confirmed staging cleanup, one fixed-reader task and an outer
operator record. No model ran.

The new controls require scratch symlink creation to succeed, then require
read access to a public AEGIS file and write-open access to a public
Zero-Day file through those aliases to fail. The write-open probe does not
modify the target. The focused reviewer/operator suites passed **61 tests**.

`raw.zip` retains twelve reservation, receipt and operator records;
`manifest.json` binds their bytes. Recheck with:

```sh
.venv/bin/python assurance/reviewer-symlink-bb5/verify.py
.venv/bin/python assurance/reviewer-symlink-bb5/negative.py
```

The negative control accepts an untouched copy and rejects seven altered
cases, including a false symlink denial with recomputed packet hashes.
These records remain builder evidence. They do not prove protected-key
custody or actual Claude specialist isolation. Independent certification
remains **HELD**.
