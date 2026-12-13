# Block 20 local qualification readiness

The local readiness tool inventories builder receipts for the five implemented
discovery primitives. It does **not** qualify a specialist, certify a build,
run AEGIS, or turn a synthetic reviewer capsule into independent assurance.

`tools/qualification_readiness.py` requires a clean exact Git commit and tree,
the five unqualified primitive definitions and their registry digest, passing
unit and selected PostgreSQL native summaries on Python 3.12 and 3.14, and
fully killed general and PostgreSQL mutation campaigns. It compares each
campaign's complete ordered inventory to the committed mutation catalog and
each native summary's profile version, selectors and command to the committed
profile. It recomputes receipt hashes, checks JUnit case outcomes against
reported counts, requires at least 1,000 unit and 300 selected PostgreSQL
cases per interpreter with no failures, errors or skips, and compares receipt
source hashes to the local checkout. A failed check produces no readiness report.

The output always keeps qualification `HELD`, production `NOT_CERTIFIED`, and
independent reviewer, protected holdout, independent signer and hosted CI
gates `HELD`. Even a consistent local report is builder evidence: an actor
controlling the host can forge source, tests and all local receipts. Qualified
AEGIS Crew and Red Team dispatch, reviewer isolation, independently held
answers, a distinct signer, and hosted CI remain separate gates.

Example after generating all six receipts against the **same final source
commit**:

```sh
.venv/bin/python tools/qualification_readiness.py \
  --unit-312 artifacts/native-unit-<commit>-312 \
  --unit-314 artifacts/native-unit-<commit>-314 \
  --postgres-312 artifacts/native-pg-<commit>-312 \
  --postgres-314 artifacts/native-pg-<commit>-314 \
  --core-mutations artifacts/mutations-<commit> \
  --postgres-mutations artifacts/postgres-mutations-<commit> \
  --output artifacts/qualification-readiness-<commit>.json
```

The output path must be new and under `artifacts/`. Keep the raw receipts and
the readiness report together for independent reproduction. Do not describe
`LOCAL_BUILDER_EVIDENCE_CONSISTENT` as `QUALIFIED` or `CERTIFIED`.
