# Mutation calibration after persistence confirmation

This records actual results, not an all-green gate or certification.

At code commit `f50b48a9fba6e8165033e6d7b0b8b163c680ffd3`, tree `4acc15965c95dcb26fd7e1a04b0797e63a1a69c5`, both 584-case Python suites executed with zero failures/errors/skips. The unchanged mutation catalogs returned nonzero:

| Catalog | Count classified KILLED | Other outcomes |
| --- | --- | --- |
| Core | 14/15 | ledger-budget-ignored: INCONCLUSIVE; actual LedgerCorruption |
| PostgreSQL | 14/16 | queue-expiry-automatic-redelivery: INCONCLUSIVE; actual QueueConflict. evidence-append-event-cap-ignored: SURVIVED |

Both reports record PINNED_CLEAN and unchanged source. Full baseline/mutant JUnit, actual exception metadata, patch hashes and raw output remain under `artifacts/audit-boundary-review-final/artifacts/final-f50b48a/`. The verification coordinator wrote all command results and then correctly exited nonzero on its aggregate assertion. That failure is retained; no test or production postcondition was weakened to turn it green.

New persistence confirmation independently checks the transaction-visible budget/head/state after writes, before commit. API success returns only after the transaction context commits; the separate probes inspect retained state after return. The observed LedgerCorruption and QueueConflict are explicit denials under the injected omission, not classifier-approved assertion failures; they are therefore not counted as kills. The evidence pre-append omission also remains subject to bounded replay/head checks. These are candidate redundant-defense explanations, requiring separate behavioral calibration and advisory examination; this document does not silently declare equivalence from prose alone.

Historical 15/15 and 16/16 counts remain true only for their earlier pinned subjects. Original AEGIS66/68 is a separate catalog and is never relabeled by Zero-Day builder results. Future fault-control additions or catalog revisions must preserve these raw outcomes, explain their changed patch identities and report separate counts.

## Separate behavioral controls executed

A nine-scenario calibration ran against the same pinned f50b48a source in disposable copies: baseline, original single omission, and an explicitly weakened counterfactual for each of the three cases. All nine control processes exited0 and the owned PostgreSQL instance stopped. Source remained unchanged. Records are under `artifacts/audit-boundary-review-final/artifacts/defended-calibration/`, including `run.py`, per-scenario probe scripts/patches/stdout/stderr/hashes and `report.json`.

- Ledger: baseline denies the second event under requested budget1. The original omission still raises LedgerCorruption and retains one event. Removing the independent persisted-history budget check as an additional counterfactual permits two events; this demonstrates an event-budget violation, not a paid-worker execution claim.
- Queue: baseline holds the expired job and does not redeliver. The original omission raises QueueConflict, rolls back to the original expired RUNNING row and creates no new lease. Additionally weakening the retained-state guard permits QUEUED state and a second lease without explicit retry. The latter is deliberately broken test code, not the production implementation.
- Evidence: with the explicitly declared synthetic limitMAX_EVENTS=1, baseline and the original omission both deny a second event and retain one. Disabling the additional head/metadata count checks permits two in the counterfactual. This is not a default1024-event saturation benchmark.

The report state CALIBRATED_LOCAL_CONTROLS describes successful discrimination by these fixture probes. It does not revise the unchanged catalogs'14/15 and14/16 classifications, promote an INCONCLUSIVE case toKILLED, establish independence or clear a production gate. Advisory examination of these control explanations is a separate step.
