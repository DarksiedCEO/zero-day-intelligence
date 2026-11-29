# Intrinsic source-control core mutation calibration

Four mutations appended; catalog total32. The canonical serialization SHA256 of the original28 entries remains `10bdb4519d5d5e48b6f6b346948edff648adb7b32eb7d3b9e0f12cde4cb23238`. No prior entry, detector guard, exception-class policy or product source was changed by this task.

| Added identity | Singular source change | Existing detector |
| --- | --- | --- |
| intrinsic-current-admission-head-inconsistent-accepted | Bypass CurrentAdmission's original-anchor consistency predicate | test_current_envelope_rejects_a_head_inconsistent_with_its_original_anchor: earlier and same-sequence/different-hash |
| intrinsic-durable-admission-minimum-source-events-ignored | Ignore evidence_head_seq <4*refs | test_durable_envelope_denies_impossible_bound_source_event_count:1 and64 refs |
| intrinsic-guarded-score-clipped-loss-bound-ignored | Bypass canonical clipped log-loss predicate | test_guarded_receipt_denies_loss_outside_canonical_clipping_range: candidate and baseline log loss |
| source-preparation-post-reservation-cutoff-ignored | Remove the cutoff check immediately after charging, before startup | test_cutoff_crossed_while_charging_prevents_startup: startup trap |

The new catalog test first failed at the missing32-entry requirement. With additions, it passed on both Python3.12 and3.14. The entire focused mutation-runner unit file then passed19 tests on each interpreter. Ruff passed for both changed files.

Persistent focused proof ran8 clean baselines and8 actual planted mutants across both interpreter lanes. Every baseline exited0/SURVIVED; every mutant exited1/KILLED. Each lane had seven baseline detector cases and seven mutant failures. All14 actual mutant failure classes are pytest.fail, including the explicit pre-startup trap; no validation, import or arbitrary runtime exception was promoted into a kill. Raw argv/cwd, stdout/stderr, JUnit, classes and plugin hashes are preserved per phase. Each mutation matched exactly once, compiled, and has before/after source, patch and detector hashes in verification.json.

This is **focused working-tree snapshot calibration**, not a pinned full-catalog campaign. Observed HEAD was78004b791d0eb2da847b0a71e8e209cbea81d36b. Frozen durable_source_gate.py matches that Git blob. Concurrently authorized completion work changed source_controller.py and source_evaluation.py outside their retained validator predicates; their frozen byte identities differ from observed HEAD and are explicitly recorded. All three target modules were stable during this proof, and the frozen-input inventory remained unchanged. Those uncommitted completion files and tests are not represented as committed evidence. Full fresh pinned campaign remains parent work.

No installed package was patched. All planted mutations operated on isolated copied src/test subjects. No PostgreSQL catalog, native database, IPC, providers or protected data were touched; no commits were created. The original ledger-budget INCONCLUSIVE result is neither rerun nor relabeled by this proof. Existing queue-expiry INCONCLUSIVE and evidence-cap SURVIVED also remain unchanged outside this core-only task. No certification or independent E4/E5 claim.
