# Selected PostgreSQL profile at f079bc9

This packet retains both source-bound native selected PostgreSQL profile runs
from the implementation branch. The producer source is commit
`f079bc985a0a0b817d6aa811b1bd34fb1fa06dea`, tree
`07284d34f215c798fdecb28d79e2b8e89219f753`.

Both Python 3.12 and 3.14 supervisors reported `PASS` with **288 tests**, zero
failures, errors, or skips. Their regular installed wheels matched the pinned
runtime source. The runs used the explicit macOS 15.4 SDK. The raw archive
contains each complete supervisor summary, JUnit XML, stdout, and stderr.

From the repository root, run:

```sh
python3 assurance/selected-postgres-f079/verify.py
python3 assurance/selected-postgres-f079/negative.py
```

The verifier checks the archive and member hashes, Git commit/tree and source
blobs, wheel identity, child exit, and JUnit accounting. The negative control
requires an unchanged packet to pass and rejects a changed manifest, a changed
archive, and a rebound summary that claims one test failure.

This is same-team **builder evidence only**. It does not establish licensed
real data, independent holdout custody, AEGIS specialist dispatch, hosted CI,
or production certification. Certification remains **HELD**.
