# Synthetic advertising response calibration

`zero_day.advertising_lab` is a bounded, offline Block 24 laboratory aid. It
does not call an ad platform, ingest customer data, spend money, estimate
incremental advertising lift, or certify a specialist.

The caller supplies one typed `SyntheticAdSample` containing one to 64 sorted,
unique fixture case IDs, baseline probabilities and source digests. It also
supplies one to eight candidate probability vectors covering those exact
cases. `freeze_advertising` binds the sample hash and vectors into the existing
`FrozenForecastBundle` with the named `synthetic-ad-baseline-v1` baseline.
The supplied forecast and cutoff must precede each claimed exposure.

`resolve_advertising` requires later binary responses for those same cases,
each strictly after its claimed exposure and no later than the caller's
controller time. It checks the complete frozen forecast and its digest before
returning an `OutcomeBundle`. `compare_advertising` reuses `score_frozen` for
Brier and log-loss comparisons against the predeclared probabilities.

An equal-to-baseline candidate is the negative control: it has zero Brier
improvement. Even a fixture with a better descriptive score yields a receipt
marked `DESCRIPTIVE_CALIBRATION_ONLY`, `NOT_ESTIMATED` causal lift,
`UNQUALIFIED_LABORATORY` and `HELD`. Empty samples, mismatched or reordered
case sets, a changed frozen forecast, early or future labels, and forged
receipt status are rejected.
The bounded receipt carries the declared synthetic sample, frozen forecast
and resolved outcomes. Parsing rechecks their chronological binding, digests
and scores. This checks internal
consistency, not independent origin or the truth of the synthetic fixture.

The sample's `synthetic=True`, timestamps, case IDs and source digests are
caller assertions. This module cannot prove when predictions were actually
frozen, authenticate data origin, establish randomized treatment assignment,
or rule out selection bias. No positive advertising effectiveness claim is
supported by these synthetic fixtures. Real-data promotion requires separate
licensing, custody, holdout and independent evaluation gates.

Focused check:

```sh
.venv/bin/python -m pytest -q tests/test_advertising_lab.py
```
