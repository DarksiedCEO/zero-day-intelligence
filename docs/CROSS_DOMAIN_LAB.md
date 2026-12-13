# Synthetic cross-domain offset experiment

`zero_day.cross_domain_lab` is one reversible Block 25 laboratory experiment.
It tests that a source-side calculation can be frozen before target labels are
seen. It does **not** establish a transferable real-world mechanism, sports
forecasting skill, advertising effectiveness, or causal lift.

The caller supplies a closed synthetic sports forecast sample, its exact
frozen forecast and later resolved binary outcomes. `freeze_transfer` checks
them through `resolve_sports`, then compares a fixed offset grid of `-0.2`,
`0`, and `+0.2` against the *sports baseline* using mean Brier loss. Ties
prefer zero. The selected offset is clipped into `[0, 1]` when applied to the
separate synthetic advertising baseline. This target vector is frozen using
`freeze_advertising` before target outcomes enter the API.

Source and target must share one laboratory tenant but have distinct missions
and disjoint case IDs. Every source result must be resolved strictly before
the target forecast time. Source and target samples are each bounded to 64
cases by their existing contracts. The plan carries all supplied source and
target inputs, exact digests, selected offset, source fit score and target
frozen forecast; direct parsing rederives and checks them.

Only `complete_transfer` accepts later target binary outcomes. It revalidates
the plan and uses `compare_advertising`, which checks exposure chronology and
recomputes descriptive Brier/log-loss scores. The completion receipt binds the
advertising receipt to the complete validated source/target plan, including
source history that could produce the same target vector. An equal-baseline
source case selects the zero offset and provides a no-improvement negative
control.

All timestamps, labels, source digests and the claim of synthetic origin are
caller assertions. No provider, licensed dataset, randomized assignment,
protected holdout, independent evaluator or paid call is involved. All plans
and results are `UNQUALIFIED_LABORATORY` and `HELD`; the receipt's
interpretation is `EXPERIMENT_ONLY_NO_TRANSFER_CLAIM`. This one toy grid is a
workflow check, not completion of the cross-domain discovery subsystem.

Focused check:

```sh
.venv/bin/python -m pytest -q tests/test_cross_domain_lab.py
```
