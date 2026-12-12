# Offline binary forecast evaluation

`zero_day.evaluation` is a deterministic authority-side scoring component. It
accepts frozen predictions and subsequently resolved binary outcomes, returning
the sample count, candidate and named-baseline Brier scores, candidate and
baseline logarithmic loss, and baseline-minus-candidate Brier improvement.

For cases `(p_i, y_i)`, Brier loss is the arithmetic mean of `(p_i - y_i)^2`.
Logarithmic loss is the arithmetic mean of `-log(p_i)` when the outcome is one
and `-log(1 - p_i)` otherwise. Only the logarithmic calculation clips
probabilities into `[1e-15, 1 - 1e-15]`. This explicit finite scoring convention
penalizes contradictory certainty without serializing Infinity or NaN. It does
not alter the Brier calculation or imply a probability estimate was calibrated.

Every input uses strict immutable validation. Outcomes must have exact integer
type and value zero or one; booleans and numeric strings are rejected.
Probabilities must be finite and within `[0, 1]`. Case identifiers must be
nonblank, at most 128 characters, and unique within the sample. Empty samples
cannot produce scores. The evaluator revalidates model instances at entry,
including instances modified through unchecked Pydantic copy APIs.
The standalone evaluator accepts at most 4,096 cases. It rejects a larger
reported sequence before validating entries and also stops at the limit if a
custom sequence underreports its length. This bounds per-case scoring work;
it does not prove the caller's own sequence implementation is trustworthy.

All timestamps must be timezone-aware. Forecasts must be frozen at or before the
mission cutoff, while outcomes must resolve strictly after it. Equivalent
timezone representations compare by their actual instant. Source timestamp
authenticity and prevention of pre-cutoff access to outcomes require separate
provenance and isolation controls.

The component receives outcomes only in the authority-owned evaluation stage.
Cognitive workers must receive predictions and observations without held-out
outcome labels. Python model boundaries, module boundaries and directories alone
do not establish a sealed evaluator. OS isolation and independent holdout
ownership remain separate acceptance gates.

Tests use public synthetic fixtures and independently recomputed arithmetic.
Those fixtures establish engineering behavior only. Neither a lower loss on
these fixtures nor positive `brier_improvement` demonstrates predictive skill,
statistical significance, novelty, independent replication or certification.
Baseline identity is a legitimate negative control with exactly zero
improvement. This component performs no wagering, network access or paid calls.
