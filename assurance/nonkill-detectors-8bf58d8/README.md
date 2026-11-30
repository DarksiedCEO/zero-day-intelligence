# Test-only nonkill detector checkpoint

Subject `8bf58d824b93e2dbef4185f9b6aedceaf178eb0f`, tree `e890c2187f644647be345c388a80ea7732abd047`. Three selected test bodies were strengthened after [read-only diagnosis](diagnosis-fa3/report.md) and [fresh advisory review](fresh-advisory-review/review.md). No runtime, mutation-catalog descriptor or failure-class policy changed.

## Actually executed at this pin

| Scope | Result | Saved evidence |
| --- | --- | --- |
| Complete unchanged core catalog |32/32 KILLED, including original13/13; top-level exit0; PINNED_CLEAN and source_unchanged.|[Original report](pinned-8bf58d8/core-mutations-8bf58d8/report.json), [parent wait](pinned-8bf58d8/pinned-verification/core-parent-exit.json) |
| Full unit profile, Python3.12 |1,193 tests; zero failures/errors/skips; actual child exit0 and reaped.|[Supervisor summary](pinned-8bf58d8/unit-venv/summary.json), [JUnit](pinned-8bf58d8/unit-venv/junit.xml) |
| Full unit profile, Python3.14 |1,193 tests; zero failures/errors/skips; actual child exit0 and reaped.|[Supervisor summary](pinned-8bf58d8/unit-venv314/summary.json), [JUnit](pinned-8bf58d8/unit-venv314/junit.xml) |
| Static checks |Ruff All checks passed; strict runtime mypy no issues in28 source files; combined parent process exit0.|[Ruff](pinned-8bf58d8/pinned-verification/ruff.stdout.log), [mypy](pinned-8bf58d8/pinned-verification/mypy.stdout.log) |

The parent directly observed core session13064/chunk109988, unit sessions67770/chunk121cce and53183/chunk27061c, and static session78948/chunk3471ca. Curation verified saved records rather than claiming independent observation of those waits. [Attribution](parent-attributed-receipts.json)

All32 exact source patches, detector hashes, before/after source identities, raw baseline/mutant artifact hashes and accepted actual assertion/pytest.fail classes were checked. Every baseline passed a nonzero case set; each mutant failed without setup errors/skips under the unchanged classifier. Unit summary/JUnit/output hashes and exact source Git blobs were checked. Fresh read-only metadata probes confirmed both regular installed packages match all28 runtime source modules. The clone remained tracked clean. These are installed content checks, not preserved wheel archives or signed build provenance. [Curation verification](verification.json)

Unsupported `--lane` attempts exited2, and relative-output attempts exited1 before test admission. Their original metadata remains in [unit-argument-errors.json](pinned-8bf58d8/pinned-verification/unit-argument-errors.json); they are not test executions or discarded suite failures.

## Detector meaning and limitations

The ledger detector preserves the actual eight-thread successful/idempotent path and the original BudgetExhausted expectation, then asserts that an exhausted append cannot attempt event INSERT. The original planted omission now reaches a genuine pytest.fail at that earlier boundary. The production header/history confirmation and rollback guards remain intact. This demonstrates a test of early write admission; it does not claim the old mutant previously committed unsafe state or performed extra paid work.

The earlier [working-tree proof](working-tree-sqlite/report.md) remains separately attributed: two SQLite baselines and two actual mutants over both interpreters, before this pin. Its raw artifacts and source/test identities are retained. It is not retroactively relabeled as an8bf full campaign. The fresh review adds a separate SQLite baseline/trace and confirms delegation to the real transaction owner; it is same-host advisory examination, not independent assurance.

**PostgreSQL queue/evidence detector changes are UNEXECUTED at this checkpoint.** Their syntax/source examination is not native proof. The proposed queue detector observes the actual transaction-visible HELD recovery target state before delegating to the unchanged fallback confirmation. The evidence detector allows existing-source replay but rejects applying the new over-cap operation before work. Actual clean/mutant runs, failure classes, rollback observations and retained positive paths require a later serial native lane after the endurance server's normal reap. No PostgreSQL campaign or native-start claim is made here.

The historical fa3 results remain exactly ledger-budget INCONCLUSIVE, queue-expiry INCONCLUSIVE and evidence-cap SURVIVED. Selected old raw phases are retained under [historical-fa3](historical-fa3/) with the diagnosis index. New core32/32 at a new test pin does not rewrite those results or clear the two pending PostgreSQL calibrations. No broader CI success follows from this packet. Host-history/CI work at057 is separate and excluded.

No suite, mutation campaign, database, native helper, IPC cleanup, provider call or installed hotpatch ran during curation. The only new subprocesses read regular installed-package metadata. No active endurance artifacts were copied, no source files were edited and no commits were made. Executables, database contents, virtual environments and bytecode are excluded. This packet is builder evidence; it grants no independent E4/E5 standing, production certification or security exception.

## Inventory correction

The initial outer inventory claimed all regular packet files except itself, but
its basename filter also omitted diagnosis-fa3/inventory.json and
working-tree-sqlite/inventory.json. It listed551 entries while the actual original
payload contained553. The exact original is retained as initial-inventory.json,
SHA25658f2ff3b315104e970f7a5b424c17a9e482c272e3c395dff8a618bcac80cb1fc.
The corrected inventory includes both nested inventories and the new correction
metadata, excluding only this packet's exact root inventory.json path. The small
stdlib validator under artifacts/nonkill-inventory-correction checks the complete
actual path set, counts, bytes and hashes; the original failure is retained.
No raw evidence, classifications, runtime, tests or historical curate.py changed.
