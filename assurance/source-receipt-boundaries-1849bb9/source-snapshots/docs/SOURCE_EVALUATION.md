# Guarded evaluation of public synthetic forecasts

A laboratory controller can resolve and score a fresh outcome while checking the sources recorded at forecast admission. `SourceEvaluator` takes the actual durable admission owner and the forecast book's retained resolution and scoring handles. Its input is an exact `OutcomeBundle`. Both capabilities and the admission owner's evidence and submission capabilities are checked before storage access and clock use.

```python
from zero_day.source_evaluation import SourceEvaluator

evaluator = SourceEvaluator(
    admissions,
    resolution_authority=resolution_authority,
    scoring_authority=scoring_authority,
)
receipt = evaluator.evaluate(outcomes)
```

The admission, scoped manifest, frozen forecast and original evidence head come from storage. All bound Observations must remain current and must have been available at forecast time. The outcome must match the frozen tenant, mission, forecast SHA and ordered case IDs. Each case requires an exact binary outcome with `cutoff < resolved_at <= evaluated_at`. The retained controller clock supplies `evaluated_at` once, after acquiring the evidence tenant lock and forecast book mission lock. Commit occurs after the writes and final checks.

On one owned PostgreSQL connection the evaluator checks the original admission anchor and current refs, requires an unresolved forecast and applies the book's canonical resolution. Once the source check passes, an identical pre-existing resolution conflicts. After the update and constraint flush it confirms the selected admission again. The scoring owner reads the exact persisted forecast and outcome bytes and computes the canonical metrics. The evaluator checks candidate identities and sample sizes against the frozen forecast. The guarded receipt requires distinct candidates, one shared count of at most 4,096 cases, and identical baseline Brier and log loss for every candidate. Before commit the evaluator verifies the actual source journal bytes against the original current head. A later retraction can change source eligibility.

The returned format-1 receipt contains the original admission, manifest, forecast and outcome digests, both evidence heads and times, and the canonical laboratory score with each candidate's sample count, Brier score, baseline Brier score, Brier improvement and clipped log losses. It carries `UNQUALIFIED_LABORATORY` and `HELD`. The scoped manifest identifies the public synthetic sources. The frozen case IDs identify the ordered forecast and outcome sample.

## Recovery and scope

The outcome update is durable. The guarded evaluation receipt is ephemeral. After a lost reply the public book can recompute numerical scores from persisted forecast and outcome bytes. Those rows cannot identify which entry point resolved the outcome, establish source eligibility at the original decision or recover the original evaluation head and time. A retry checks current source eligibility before checking whether the forecast is resolved. An eligible, resolved forecast returns a conflict. A later retraction can instead produce an evidence denial even after a successful commit. A denial before the resolution check leaves the original commit outcome undetermined. A transport error produces no automatic retry. A pre-commit scoring or verification failure rolls the outcome update back.

This operation covers the selected admission, forecast, outcome and tenant evidence chain under the local controller and database owner's authority. Mission-ledger disposition, phased profile v3 integration, proof of external label authenticity, independent qualification and durable evaluation provenance remain separate work.

Exported guarded receipts also enforce intrinsic sample bounds: distinct candidates, a common count within the frozen case cap, identical baseline metrics, and log losses within the canonical clipping range. The latter bound is derived from both floating-point epsilon endpoints with four upward ULPs for aggregation rounding. Direct scorer acknowledgments use the same check. This validation rejects impossible artifacts; it does not authenticate their origin. Canonical endpoint scores for samples of 1, 3 and 4,096 cases remain valid.
