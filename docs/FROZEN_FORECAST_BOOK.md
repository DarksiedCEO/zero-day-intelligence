# Laboratory frozen forecast book

`PostgresForecastBook` prepares a bounded forecasting experiment without live provider calls or real domain data. It persists one immutable candidate/baseline bundle and one immutable resolution per `(tenant, mission)`. It is a standalone controller library, not an independently owned sealed holdout or public authorization service.

The controller retains separate `SubmissionAuthority`, `ResolutionAuthority` and `ScoringAuthority` object identities. Wrong classes or different instances fail before database access. Workers must never receive these objects, the book or its database configuration. Roles are in-process capabilities; a malicious host owner can create all roles, read the database or rewrite content and hashes. Production identities, independent ownership, signed timestamping and credential isolation remain separate gates.

`FrozenForecastBundle` contains a dataset digest, named baseline, aware forecast/cutoff timestamps, 1..4,096 sorted unique case IDs and 1..8 uniquely named candidates. Every candidate must cover the baseline sample in identical order. Both contract shape and a 4 MiB serialized payload cap apply; permitted individual field maxima do not promise every maximal combination fits. Format version 2 is an exact integer; experimental version 1 is rejected after a timestamp canonicalization defect was found. Stored timestamps normalize to UTC before serialization, including offsets with nonzero seconds; values outside representable UTC range are rejected. Booleans/floats, unknown fields, nonfinite probabilities, duplicate IDs and unchecked nested model mutations are rejected.

`submit(bundle, authority=..., now=...)` requires `forecast_at <= now <= cutoff`, compared by exact instants including DST folds. The named baseline and all candidate probabilities freeze together. Identical retries are idempotent only within the same temporal gate. Changed content conflicts and cannot replace an earlier forecast. Concurrent contradictory requests produce one winner.

`resolve(outcomes, authority=..., now=...)` requires a matching forecast digest and exact complete ordered sample, with exact binary integer outcomes and `cutoff < resolved_at <= now`. Partial, extra, duplicate, future and pre-cutoff results are rejected. Resolutions are immutable; changing an already resolved outcome conflicts. Timestamps and dataset/baseline provenance are supplied by trusted controller code. These checks do not authenticate source timestamps, licenses or actual wall-clock truth.

`score(tenant, mission, authority=...)` requires complete valid stored data and delegates arithmetic to the existing evaluation component. It returns candidate Brier/log-loss summaries against the frozen named baseline, with fixed `UNQUALIFIED_LABORATORY` qualification and `HELD` certification. Zero cases never produce a score. The pure `score_frozen` helper computes validated arithmetic; it is not an ingestion, authority or trusted-time gate.

`frozen(tenant, mission, authority=<submission capability>)` selects only forecast columns. It never transfers outcome bodies into this read path. It can return a valid forecast when separately stored outcomes are corrupt; scoring still denies that corruption. This scoped integrity rule minimizes label handling without claiming OS or independent-owner separation.

Storage uses qualified identifiers, bound values, scoped transaction/advisory locks and the private PostgreSQL ownership contract. Serialized lengths and digest widths are checked before body transfer. There are no unbounded queries, automatic retries, partial resolution acceptance or SQLite fallback. Hash checks detect accidental corruption, not a malicious owner recomputing them. New writes require one affected row, flush deferred constraint triggers and read back exact canonical content/digests before acknowledgement. Suppressed, deleted, rewritten or injected-resolution writes roll back. New-submission confirmation reads only a resolution-absence boolean, not label bodies. Database failures roll back. Sources and receipts remain laboratory data, not factual evidence promotions.

Reproduce contracts and the explicit fresh-owned-server profile:

```sh
.venv/bin/python -m pytest tests/test_forecast_book_contracts.py tests/test_postgres_forecast_book_contracts.py -q
.venv/bin/python -m pytest integration/postgres/test_forecast_book.py -q
```

The first actual domain mission still requires approved licensed data, provider budget, independently owned holdouts and independent assurance. Public synthetic controls prove engineering behavior only. This API does not yet silently alter the existing discovery controller's stages.
