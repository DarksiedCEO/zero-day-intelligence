# Current clean-pin core mutation calibration

At commit `4024e9c0512b66ea0136e2f9099384bf64cfb62d`, tree
`16759cd6e7b9e356635c5b8bab2fdea6000bac2a`, a restricted first attempt
returned 31 killed and two **INCONCLUSIVE** mutants. Their clean baselines
could not start macOS Seatbelt: `sandbox_apply: Operation not permitted`.
The restricted report and both failed baseline outputs are retained in
`restricted.zip` with hashes in `manifest.json`.

The same unchanged source and mutation catalog ran with native Seatbelt
permission. It returned **33/33 killed with 33 clean baselines**. `raw.zip`
retains the report, patch inputs, source and detector hashes, JUnit outputs,
exception classes and process stdout/stderr. The manifest binds all 331 raw
files and archive bytes. Recheck from the repository root:

```sh
.venv/bin/python assurance/core-mutations-402/verify.py
.venv/bin/python assurance/core-mutations-402/negative.py
```

The verifier checks both attempts and the producer Git tree. An untouched
copied packet must pass before the two negative controls reject changed
manifest/archive bytes. This remains builder
calibration evidence. Independent AEGIS assurance and production certification
remain **HELD**.
