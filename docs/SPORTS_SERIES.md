# Synthetic sports chronological comparator

`zero_day.sports_series.compare_synthetic_rounds` compares independently
frozen, public synthetic sports rounds. It does not access live sports data,
contact providers, place wagers, establish predictive skill, or certify work.

Each input round carries its original `SportsForecastSample`, exact
`FrozenForecastBundle`, and later `SportsOutcomeSample`. The comparator passes
them through `resolve_sports`, which checks the frozen forecast identity,
case set, and event chronology. The series then requires one tenant, unique
mission and case identities, strictly increasing cutoffs, and **every** prior
outcome resolved before the next forecast time. Limits are 32 rounds and 4096
total cases. It rejects a series that cannot meet these conditions.

The first resolved round provides history only. It yields no score. Before
scoring each later round, the comparator computes a predeclared constant
Laplace climatology: `(prior positive outcomes + 1) / (prior case count + 2)`.
Only earlier resolved rounds contribute. The evaluated round's outcomes are
used to score its already frozen candidate probabilities, never to set its
baseline. Candidate and baseline Brier scores and log losses are computed by
the existing `evaluate` function. Each scored round records its training
count, baseline probability, forecast and outcome digests, and candidate
summaries. A single history round is a held receipt with no evaluated scores,
not a passing score.
The receipt also records ordered forecast and outcome digests for **every**
input round, including the history-only round, so an altered historical case
identity changes the receipt even when the baseline probability stays equal.
Serialized receipts include the bounded source rounds and recompute their
identities and scores on parse. A caller cannot relabel, omit, or change a
reported score while retaining the original input rounds. The receipt still
does not authenticate who supplied those rounds.

This comparator stays separate from the persisted forecast book. It is a
pure local laboratory calculation. Directly supplied timestamps, source
hashes, labels, and role identities remain caller claims. It does not supply
independent data custody, licensed sources, hidden holdouts, or market and
human baselines. All receipts say `UNQUALIFIED_LABORATORY` and `HELD`.

Focused check:

```sh
.venv/bin/python -m pytest tests/test_sports_series.py -q
```
