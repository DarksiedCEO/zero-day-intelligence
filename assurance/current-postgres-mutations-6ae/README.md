# Current-revision PostgreSQL mutation calibration

At commit `6ae73403b0918fc806c6c1c935cf43a51aa016f8`, tree
`4a48ca1cfff0ee93c3dde3190cb65d42b411bb31`, the 44-defect PostgreSQL
mutation catalog returned exit 0, `PASSED`, **44/44 killed**, 44 clean
baselines, `PINNED_CLEAN`, unchanged source and normal stop of its fresh owned
PostgreSQL server.

`raw.zip` retains the report, lifecycle, server log and 440 baseline/mutant
process files. `manifest.json` binds all 444 files and the archive by SHA-256.
The same-team verifier checks original Git blobs, one-site mutation patches,
detector hashes, process classifications, JUnit accounting, accepted failure
classes and normal lifecycle. The tamper test first requires an untouched
copy to pass, then rejects changed manifest and archive bytes:

```sh
.venv/bin/python assurance/current-postgres-mutations-6ae/verify.py
.venv/bin/python assurance/current-postgres-mutations-6ae/negative.py
```

This builder campaign measures detection of its 44 planted defects. It does
not establish complete defect coverage, licensed data validation, qualified
independent review or production certification. Certification remains **HELD**.
