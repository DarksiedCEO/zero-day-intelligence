# Synthetic sports forecasting intake

`zero_day.sports` is a pure, offline domain adapter for the proposed sports
forecasting proving ground. Version 1 accepts **public synthetic** inputs
only. It does not fetch sports data, verify licensing, make predictions,
contact a provider, place wagers or establish predictive skill.

`SportsForecastSample` contains sorted unique case IDs, source hash claims,
event start times, cutoff-time baseline quotes and no outcome field. It is
limited to 64 cases to match the current source manifest bound. Quote times
must precede or equal the forecast time; the forecast must precede or equal
the common cutoff; every event must start after the cutoff. Timestamps are
canonicalized to UTC before the sample digest is computed, so equivalent
offset representations have one identity. `freeze_sports` maps the sample
and supplied typed candidate probabilities into the existing
`FrozenForecastBundle` with an explicit synthetic baseline name.

`sports_sample_from_sources` is the closed bytes-only intake for new
synthetic cases. It accepts at most 64 exact source documents, at most
16 KiB each and 1 MiB total. Each document must explicitly say synthetic,
contain only case ID, event start, quote time and baseline probability,
and carry no outcome label. Duplicate JSON keys and nonfinite values fail.
The adapter computes each case's SHA-256 from the exact supplied bytes;
changed whitespace or values produce a different source identity. The
result then passes the same case-order and chronology checks. Direct
`SportsForecastSample` construction remains available for typed internal
tests, so its `source_sha256` remains a caller claim.

`SportsOutcomeSample` is separate and must bind the exact forecast hash.
`resolve_sports` requires the original forecast sample, the unchanged frozen
bundle and an aware controller-supplied current time. It rejects missing,
reordered or extra case IDs, changed baseline/cutoff content, outcomes at or
before the event start and results dated after that current time. The returned
`OutcomeBundle` can be scored with the existing Brier/log-loss evaluator.

An owned PostgreSQL integration control freezes the synthetic sports bundle,
restarts its fresh private server, reopens with new retained role objects,
resolves later outcomes and recomputes its named-baseline score. It remains a
laboratory persistence control, not a licensed-data or independent holdout
demonstration.

Even computed source hashes do not authenticate a producer, timestamp,
license or independent custody. Directly supplied source SHA fields are
caller claims. The
controller clock is supplied, not independently attested. These pure contracts
do not seal a holdout or make outcomes inaccessible to a caller that already
has them. Before real-data promotion, a separate licensed source owner,
timestamped custody, independent hidden holdout and source-bound admission
must be established. All results remain `UNQUALIFIED_LABORATORY` and
certification remains `HELD`.

Focused check:

```sh
.venv/bin/python -m pytest tests/test_sports.py -q
.venv/bin/python -m pytest integration/postgres/test_sports.py -q
```
