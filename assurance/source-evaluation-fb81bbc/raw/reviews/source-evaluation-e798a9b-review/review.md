# Guarded source evaluation review

Reviewed commit `e798a9b9de592e29123ebd78b96fc71a27ea52d0`, tree `c55c62e9f57e764d45e10c7357ab5a4304ab0880`.

## Findings

**P2. The exported guarded receipt accepts impossible score samples.** In `src/zero_day/source_evaluation.py:53`, receipt validation ties the nested score to the outer identity and digests, but leaves several independently checkable common-sample invariants unchecked. The public JSON parser accepted a sample count of 4,097 (the frozen contract permits 4,096), duplicate candidate IDs, different counts for two candidates and different baseline log losses for two candidates. Each fixture starts from the existing public synthetic receipt test and changes only nested scores. A healthy evaluator checks IDs and counts against the stored forecast. The public typed receipt can still describe a sample the canonical scorer cannot produce. Require unique candidate IDs, a shared bounded count and the same baseline Brier and baseline log loss for all candidates in the new guarded receipt. The existing forecast-book receipt can keep its current contract. See `receipt_probe.py` and `runs.txt`.

**Recovery wording needs a condition.** The recovery paragraph in `docs/SOURCE_EVALUATION.md` says a guarded retry conflicts on a resolved forecast. At `src/zero_day/source_evaluation.py:103`, the evaluator verifies the current admission before it checks whether the forecast is resolved. A retracted source can therefore cause an evidence denial even when the earlier resolution committed. The existing lost-reply integration test explicitly expects both outcomes at different times. Clarify the documented exception so callers do not interpret an evidence denial as proof of rollback.

## Scope and evidence

The reviewed evaluator checks retained handles and snapshots the typed request before its connection. The current-admission read checks the stored evidence anchor and bound observations. The same connection reaches the fresh-only canonical resolution, selected-admission readback, canonical score of checked stored inputs, and final evidence-byte scan. The public book retains its idempotent entry point. The guarded receipt remains ephemeral.

Four focused pure files passed under both installed runtimes. Source inspection and the offline receipt probe were the review methods. This review performed no native PostgreSQL transaction or IPC operation.
