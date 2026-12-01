# Mission budget mutation calibration — NOT_PASSED

Exact subject2cf726f16d3fdfd261cf382f48f720b6496fb1a2/tree23e149c6854f37ab9f0bb75ee88e0ed0fb2cca6f, from artifacts/mission-budget-execution-2cf726f/checkout. Both regular installed Python runtime closures matched source before execution. All work was artifact-only; no tracked implementation/tests/docs/lock or prior32/44/18catalog was edited. Synthetic offline SQLite fixtures only; model/provider invocations0, real spend0, qualificationHELD, no independent assurance/certification.

## Actual immutable campaign

14singular source mutations ×2Python lanes =28mutant executions, EACH following its own exact designated one-case clean baseline in a fresh snapshot. All28baselines exited0 with no failure/error/skip. Final distribution:

| Classification |3.12|3.14|Total|
|---|---:|---:|---:|
|KILLED|12|12|24|
|INCONCLUSIVE|1|1|2|
|SURVIVED|1|1|2|

Parent session87775 actually exited1 (observed tool chunka09bb5). Summary is NOT_PASSED; sourcePINNED_CLEAN/source_unchanged=true. Accepted kills have20pytest.fail and4builtins.AssertionError failure records. Two ordinary FileNotFoundError failures remain INCONCLUSIVE, not kills. Survivor runs exit0. No detector, runtime guard or classifier was weakened to reach a quota.

Catalog targets retained-role identity, expiry, available capacity, stable reservation identity, claim replay, claimed-hold release, overcharge, durable decision prefix, unpredictable nonce, store generation, preconfirmation counter effect, callback/counter-lock deadlock, missing-cap default denial and tier ceiling. Canonical mutation_check.run_tests/classify/apply_patch remain unchanged. The harness reuses the previously executed transport machinery with only18→14count constants/docstring changes; harness-reuse-and-controls.json binds that equivalence and seven pure testcase-identity controls. Source/test hashes, single-patch counts, before/after snapshot maps, raw stdout/stderr/JUnit/classes/plugin records and interpreter/installed manifests are retained under execution-2cf726f/. verification.json was derived from actual raw artifacts and retains builder-attributed parent returns.

## Detector gap1 — retained-role identity mutant INCONCLUSIVE

Mutation removes only self._grants.get(role) is not grant from the typed role admission. The designated test_authority_identity_scope_and_expiry_are_checked_before_io uses an uncreated budget.sqlite and patches sqlite3.connect as its I/O trap. With the predicate removed, the equal copied WORK grant passes remaining scope/role/expiry validation; _connect() reaches filesystem lstat BEFORE the connect trap and raises FileNotFoundError. The runtime guard was bypassed, but the existing detector fails with an ordinary exception rather than an intended assertion/pytest.fail, correctly yielding INCONCLUSIVE.

Necessary focused detector: use an actual retained WORK grant's model_copy() against an owner, patch that owner's _connect entry to pytest.fail('unauthorized storage reached'), and require BudgetDenied before storage entry. Keep clean positive authority paths separate. Alternatively provision a real store before installing a complete storage-entry trap. Do not classify FileNotFoundError as a kill.

## Detector gap2 — generation guard mutant SURVIVED

Mutation removes only if generation is not None and actual != generation. Existing same-clock competing-claim test exercises exact decision prefix/nonce but never changes the store generation. Its unmutated prefix guard still denies that schedule, so removing generation validation survives the designated test. This is a missing-generation exercise, not evidence that generation is unnecessary.

Necessary detector: configure/reserve normally; during the next claim only, delegate Connection.commit() to real SQLite and then execute UPDATE budget_store SET generation=? with a different valid64hex generation. Preserve the exact event history and other header/schema fields. Independent confirmation must raise BudgetUncertain and synthetic_dispatches stay0. This directly isolates the generation boundary without weakening prefix or nonce checks.

## Additional diagnostic probes — not campaign reclassification

Actual minimal code is gap_probes.py. It imports separately copied baseline/single-mutant tool modules from the exact clone, uses controlled clocks and fresh SQLite files, and performs the two missing exercises above. Both CPython3.12 and3.14 detector processes exited0 (tool chunk4ff7db) because they asserted BOTH the healthy denial and the planted defect:

* Equal copied grant: healthy baseline BudgetDenied; identity mutant acknowledges RESERVED400000.
* Generation changed after real claim commit, same event history: healthy baseline BudgetUncertain/counter0; generation mutant returns fresh=True/CLAIMED_HELD/counter1.

Exact source hashes and outcomes are in gap-results-312.json/gap-results-314.json with stdout/stderr retained. These are ADVISORY_GAP_PROBE_NOT_A_CATALOG_RECLASSIFICATION. They do not turn the original two INCONCLUSIVE or two SURVIVED outcomes into kills. The coordinator received the exact code/paths and is adding separate test-only detectors; no remediation/test strengthening was performed by this investigator.

## Next immutable checkpoint

Preserve this entire v1catalog/results. After the coordinator supplies a new test-only commit and matching clean installed clone, create a separately named catalog revision: keep ALL fourteen source old/new patches unchanged; update only the two designated test selectors and refresh the full test-file hash binding for the new pinned test bytes (all entries share that file). Then repeat all designated baselines and both lanes. Do not edit this historical catalog/report or retrospectively bind these executions to the new commit. Portable curation is deferred until the coordinator requests it or the strengthened campaign is complete.
