# Selected PostgreSQL and mutation calibration

Pinned Zero-Day commit `022278b6c81a03106f215d63c39adc9ee259b93a`, tree
`be46a41dc650eb6a20143bb013ab346e40d416fb`.

The source-bound `selected-postgres` integration profile completed on Python
3.12.14 and 3.14.4, serially, using fresh owned PostgreSQL servers. Each
supervised run returned `PASS`, child exit 0, **287 tests passed**, zero
failures/errors/skips, clean tracked source before and after, an installed
wheel matching all 28 runtime source files, and a normally reaped child.

The original `tools/postgres_mutation_check.py` catalog then ran on one fresh
owned server. It returned exit 0 with **44/44 planted defects killed** and
44 clean baselines. All mutant JUnit processes exited 1 with accepted assertion
or explicit pytest failure classes; no collection error, skip or empty test
was counted as a kill. The retained report records `PINNED_CLEAN`, unchanged
source and normal server stop. This supersedes no earlier historical count:
prior source pins and incomplete runs remain their own evidence.

`raw.zip` retains 452 original files: both profile summaries, JUnit, stdout and
stderr; the mutation report; each baseline/mutant process receipt; and the
mutation server lifecycle/log. `manifest.json` binds their exact bytes.
Recheck with:

```sh
python3 assurance/postgres-calibration-022278b/verify.py
```

The verifier recomputes Git source and detector hashes, single-site mutation
patches, raw process checksums, JUnit accounting, exception classes, profile
results and lifecycle status. This is same-team builder evidence. The selected
profile excludes separate forced-stop/crash suites; the mutation catalog does
not cover every possible defect. Neither establishes licensed-data forecasting,
qualified reviewer activation, independent assurance or production
certification. Certification remains **HELD**.
