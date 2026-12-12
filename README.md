# Zero-Day Intelligence — Operation Genesis

**Restricted offline laboratory. Independent assurance and production certification are held.**

The implemented loop runs Scout, Synthesizer, Experimenter, Adversary and Arbiter
as deterministic components. Cognitive synthesis runs in a restricted macOS
process without outcome labels, provider credentials, network, forking or access
to the repository. Evaluation stays in the authority process.

This synthetic demonstration does not establish live model execution, predictive
skill, novelty, competitive superiority or an independently owned hidden benchmark.

## Run locally

The execution backend requires macOS and `/usr/bin/sandbox-exec`. Other platforms
fail closed. Python 3.12+ and uv are required. From this repository:

```sh
uv sync --frozen --no-editable
uv run --frozen --no-editable zero-day-lab --fixture positive --database artifacts/positive.sqlite --output artifacts/positive.json
uv run --frozen --no-editable zero-day-lab --fixture negative --database artifacts/negative.sqlite --output artifacts/negative.json
```

The positive public fixture yields `HELD`: a candidate improves on the named
cutoff baseline, while assurance and replication remain absent. The negative
control yields `NO_DISCOVERY`. Both retain `certification: HELD` and
`qualification: UNQUALIFIED_LABORATORY`.

Exit 0 means a laboratory computation completed; it never certifies anything.
Exit 2 means failure, 3 unavailable execution or a busy mission, and 4 an unknown
result. Artifact paths must remain below the working directory.

Each mission binds its definition, data and code digests. Reusing an identity
with changed inputs is rejected; use a new local database for a new experiment.
Completed packets recover without another cognitive execution. Stage capacity
checks and a cross-process mission lock prevent local execution races.

Use `--no-editable`: hidden path-file flags on this host caused editable installs
to expose a console script without an importable package.

## Test and examine

```sh
uv run --frozen --no-editable pytest
uv run --frozen --no-editable ruff check src tests tools
uv run --frozen --no-editable mypy
uv run --frozen --no-editable python tools/mutation_check.py --output artifacts/mutations
```

On this macOS host, the default Command Line Tools SDK 27.0 does not link the
test-owned SysV guard shim. Select the already installed compatible SDK 15.4
for the native unit profile:

```sh
GENESIS_TEST_SDK=/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk \
  uv run --frozen --no-editable pytest tests
```

The default-SDK failure and the exact-head Python 3.12/3.14 source-bound reruns
are retained in [native unit matrix evidence](assurance/native-unit-matrix-f0c537d/README.md).

Mutation checks use fresh copies and clean baselines, retain JUnit/raw output,
and treat collection errors, empty runs, skips and timeouts as inconclusive.
An existing evidence directory is refused.

The GitHub workflow runs builder-side CI on the implementation branch. A green
run is not a protected independent merge gate or production certification.

## Real PostgreSQL laboratory profile

An explicit second persistence backend and transactional job queue are available.
Build the pinned server as described in [bootstrap instructions](docs/POSTGRES_BOOTSTRAP.md).
The binaries and verified manifest remain local ignored artifacts; they are not
a production distribution. The profile always creates its own private cluster,
uses a Unix socket with TCP disabled, and stops that owned instance afterward.

```sh
uv run --frozen --no-editable pytest integration/postgres
uv run --frozen --no-editable python tools/postgres_lab.py --pg-bin artifacts/postgres-lab/install/bin --discover
uv run --frozen --no-editable python tools/postgres_mutation_check.py --output artifacts/postgres-mutations
```

Missing or invalid server/configuration is a hard profile failure, not a skipped
integration run or a SQLite fallback. The ordinary CLI continues to select the
SQLite laboratory explicitly. The PostgreSQL demo records its actual backend.
Queue `SUCCEEDED` means delivery was acknowledged; candidate certification remains
`HELD`. See [ledger](docs/POSTGRES_LEDGER.md) and [queue](docs/JOB_QUEUE.md) contracts.

## Implemented laboratory boundaries

- Strict immutable contracts and default-deny tenant/mission/session authorization.
- Closed cognitive schemas that reject outcome labels and authority fields.
- Bounded state machine, candidate generation and step budgets.
- Explicit local SQLite ledger with atomic stages, idempotency and corruption detection.
- Brier/log-loss scoring with chronological cutoffs and nonempty finite samples.
- Controller-owned evidence lineage, exact source spans and transitive retraction.
- OS isolation with positive/negative controls and explicit resource limits.

SQLite is a deliberately selected laboratory backend. The private PostgreSQL
profile exercises the same ledger semantics and a bounded local queue. A managed
production backend, production queue authority, external secret management and
production tenant isolation remain deferred. A database writer can recompute the hash chain; it is not a
signed audit trail. Evidence lifecycle has separate in-memory and bounded PostgreSQL laboratory APIs.
Neither is a durable production knowledge service or an independently qualified semantic memory.

## AEGIS readiness

Canonical AEGIS v4 is pinned at
`7085b69661fb7e83557f74e0a75b74c7ca9e8e6a`, tree
`9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`, and remains unchanged.

Its original mutation suite recorded **66/68**, with both survivors reproduced
serially. A Zero-Day supplement distinguishes a filesystem-admission coverage
gap from an object-type mutation that retains rejection via the later hash check.
It does not relabel the original count.

```sh
uv run --frozen --no-editable python tools/aegis_mutation_gaps.py --aegis-source /absolute/path/to/pinned/aegis --output-dir artifacts/aegis-supplement
```

All 22 installed Crew files match the pin. Complete dispatch, calibration and
independent assurance remain undemonstrated. The local runner is not yet a
provider-backed Crew integration. No paid calls, main-branch changes, merges or
deployments are part of this laboratory.

## Requirements and decisions

- [Current engineering status and open gates](docs/GENESIS_STATUS_2026-12-11.md)
- [Week-one exit decision and remaining gates](docs/WEEK_ONE_EXIT_DECISION.md)
- [Week-one certification handoff](docs/WEEK_ONE_CERTIFICATION_HANDOFF.md)
- [Latest Fortress laboratory checkpoint](docs/FORTRESS_LAB_STATUS_2026-12-11.md)
- [Latest implementation and evidence checkpoint](docs/FORECAST_BOOK_REPORT.md)

- [Mission](docs/GENESIS_MISSION.md)
- [Master architecture](docs/ARCHITECTURE_DECISIONS.md)
- [Authority matrix](docs/AUTHORITY_MATRIX.md)
- [Threat model](docs/THREAT_MODEL.md)
- [Control coverage](docs/CONTROL_COVERAGE.md)
- [Engineering decisions](docs/ENGINEERING_DECISIONS.md)
- [Isolation details and limits](docs/ISOLATION.md)
- [Evaluation conventions](docs/EVALUATION.md)
- [Evidence lifecycle](docs/EVIDENCE_LIFECYCLE.md)
- [Durable laboratory evidence](docs/POSTGRES_EVIDENCE.md)
- [Frozen forecast book](docs/FROZEN_FORECAST_BOOK.md)
- [Versioned primitive registry](docs/PRIMITIVE_REGISTRY.md)
- [AEGIS mutation supplement](docs/AEGIS_MUTATION_GAPS.md)
