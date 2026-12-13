# Held synthetic integration packet

`zero_day.integrated_lab` joins existing **offline synthetic** sports-series
and cross-domain advertising laboratory receipts. It is an engineering check
of typed contracts, chronology, frozen inputs, and replay. It does not complete
Block 26, activate the proposed 26 MVP specialists, demonstrate discovery
quality, or establish production readiness.

The workflow has two calls:

1. `freeze_integrated(rounds, target_sample)` validates at least two resolved
   synthetic sports rounds, computes their prior-only chronological comparison,
   and uses the final sports round to freeze the cross-domain advertising
   target. The target outcome type is absent from this call and from the plan.
2. `complete_integrated(plan, target_results, now=...)` validates the frozen
   plan and only then scores later synthetic target outcomes. Its receipt
   retains the exact plan and cross-domain result. Every receipt's disposition
   is `NO_DISCOVERY`, qualification is `UNQUALIFIED_LABORATORY`, and
   certification is `HELD`, regardless of a favorable toy score.

The plan validator recomputes the sports series, binds the final round's
sample, forecast and results to the transfer plan, and checks the target plan
digest. The completed receipt binds the entire plan digest to the scored
target. The underlying sports and advertising contracts enforce case sets,
tenant and mission scope, source-before-target chronology, frozen forecast
identity, and later outcome times. A serialized plan or receipt is revalidated
on parse. The whole construction remains bounded by the existing sports and
advertising case and candidate limits and the 32-round series limit.

The observation cross-reference helper is deliberately outside this packet.
Its receipt is a point-in-time lexical signal tied to a source manifest and
current evidence reader. These synthetic sports and advertising fixtures have
no authenticated mapping to such a source owner or manifest. Including a
cross-reference here would imply a provenance link the contracts cannot prove.

All timestamps, source hashes, labels and tenant claims in these fixtures
remain caller supplied. Recomputed digests establish internal consistency,
not source authenticity or independent custody. There is no live provider,
licensed data, protected holdout, calibrated specialist, distinct signer,
hosted CI result or independent AEGIS review in this module. A real integrated
MVP needs those separately gated capabilities.

Focused check:

```sh
.venv/bin/python -m pytest tests/test_integrated_lab.py -q
```
