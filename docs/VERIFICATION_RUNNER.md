# Builder verification receipts

`tools/verify_laboratory.py` runs a fixed pytest profile and records its exact child
argv, cwd, selected environment, UTC and monotonic timestamps through child wait,
actual exit status, JUnit counts, and stdout/stderr/JUnit SHA256 hashes. Receipts
are builder evidence, never independent assurance or certification.

Run from a committed, tracked-clean checkout using its own installed environment:

```sh
.venv/bin/python tools/verify_laboratory.py \
  --profile unit --interpreter .venv \
  --sdk /Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk \
  --timeout-seconds 1800 \
  --output "$PWD/artifacts/verification-unit-unique"
```

`--interpreter` accepts only `.venv` or `.venv314` in the current checkout. The
virtual environment directory must be current-owned, regular and not writable by
other users. Standard Python executable symlinks are supported and their resolved
bytes are hashed. Before pytest, an isolated interpreter probe rejects editable
installations, packages outside that environment, extra/missing runtime Python
files, or any installed runtime bytes that differ from current source. The
probe stdout and stderr share a 128 KiB capture limit enforced while reading.
The isolated probe has a monotonic deadline; timeout, excess output or a read
failure triggers an attempted process-group kill and immediate-child reap.
A descendant-held-pipe control proves timely timeout, not that every
descendant was reaped. The preflight remains a builder check of an owned
installed wheel. Source bytes are also bound to the clean Git commit/tree by
the canonical fingerprint.
The supervisor extends that inventory with tracked test/integration Python files.
It compares the actual Python file inventory under both roots (including Git-ignored
files) and the root conftest against the Git set, refusing extra, missing or symlinked
routes before interpreter/pytest admission. Pytest receives the pinned pyproject
configuration explicitly and cannot discover ancestor conftests above this checkout.
Tracked changes anywhere in the checkout fail admission or finalization.

Profile version **9** has two choices:

- `unit`: `tests`.
- `selected-postgres`: explicit `integration/postgres/test_*.py` paths for
  `source_bound_discovery`, `source_evaluation`, `durable_source_gate`,
  `source_gate`, `forecast_book`, `sports`, `observation_binding`, `source_import`,
  `evidence`, `persistence_ack`, `source_controller`, `preparation_dispatch`,
  `completion_dispatch`, `dispatch_workflow`, `dispatch_reconciliation`,
  `ledger`, `ledger_read_limits`, `queue`, and `source_completion`.

The exact profile version and selector list appear in every receipt. This native
profile excludes forced-kill lifecycle suites and does not claim full native
coverage. Version1 covered the first nine selectors; version2 adds source-bound
preparation and bounded ledger reads; version3 adds atomic source completion;
version4 adds the one-attempt trusted preparation dispatcher. Versions5–8 add
the completion dispatcher, composed workflow, reconciliation, and ledger
startup checks. Version9 adds the queue's owned PostgreSQL tests. Future selectors
require an explicit profile version change. The native fixture starts its own fresh PostgreSQL server
through the canonical lifecycle harness; this supervisor owns no database logic.

The supervisor launches the selected interpreter with a fixed isolated Python
bootstrap. It sets the OS `RLIMIT_FSIZE` to 64 MiB, then `exec`s the exact
selected pytest argv. The receipt records both the actual bootstrap `argv`
and underlying `pytest_argv`, plus the per-file limit. This is a hard
**per-file** child write limit inherited by descendants; it is not an
aggregate output-directory quota. A child can create many files below the
limit. The fixed profile selector version is 4.

The environment passed to pytest is constructed from fixed nonsecret fields.
Ambient pytest options, plugin autoloading, PostgreSQL configuration and provider
credentials are not inherited. An explicitly supplied `--sdk` must be a canonical
absolute existing directory; its actual passed path is recorded and never silently
replaced. If omitted, the SDK field is null and no SDK override is supplied;
the tests' documented SDK resolution applies. This does not attest which SDK a
compiler actually opened. PostgreSQL uses the fixture's fixed checkout-local
installation, not an ambient database connection.

`--timeout-seconds` is finite in `(0,32400]`. Optional `--deadline-utc` uses the
existing strict timezone-aware RFC3339 parser. Both admission and child polling
check the absolute deadline, including after host sleep; monotonic timeout is
never extended. On a deadline, wait error or interruption, only the newly owned
pytest process group receives SIGINT, followed if necessary by SIGTERM/SIGKILL
with respective 10/5/5-second waits. Such a run fails regardless of JUnit or exit0.
Escalation is recorded as forced. Direct-child reaping does not establish that
all descendants stopped normally; inspect canonical database lifecycle records.
Forced PostgreSQL termination can leave kernel IPC artifacts; the supervisor
performs no IPC removal and grants no authority to clean historical segments.

Output must name a fresh canonical directory under this checkout's `artifacts/`.
Existing output is never reused. Success requires an actual exit0, at least one
JUnit case, exact aggregate/case totals, no failure/error/skip, and unchanged
clean source identity after waiting. Missing, malformed, oversized or mismatching
JUnit fails closed. Exit0 alone cannot pass. Launch/deadline/source errors yield a
FAILED receipt when output publication remains possible. Setup errors before
fresh directory creation and publication errors return a nonzero CLI exit and
stderr diagnostic. An observed late publication failure revokes the terminal
summary; retained raw files do not constitute PASS.

`summary.json` is published through the canonical macOS no-replacement publisher
only after file flush/fsync. A child-created final summary causes refusal and is
never overwritten or removed; a preexisting staging file is likewise preserved. Directory
fsync/close are mandatory. Timing fields named `before_publication` precede
publication; terminal stdout is emitted only after publication finishes. A crash
or storage failure cannot be made atomic with process exit or terminal delivery.
Neither filesystem finalization nor source reads have a hard elapsed-time bound.
Source inspection uses a 15-second command/checkpoint budget before and another
after execution. In-flight filesystem calls, host sleep and shutdown allow grace.
Child stdout and stderr are drained concurrently through pipes, with a 16 MiB
aggregate capture limit. Exceeding it terminates the owned child process group,
records the failed limit and vetoes PASS even if a child exits zero or leaves
green JUnit. This bounds bytes retained in the two output logs. Direct child
writes to JUnit or other files in the output directory are not live quota
controlled; JUnit is limited to 16 MiB before parsing, but that check occurs
after the child exits. The JUnit parser and all three retained artifact hashes
use bounded descriptor reads with regular-file and stable-identity checks.
A missing, oversized or changed artifact revokes PASS before publication;
the JUnit bytes hashed must match those parsed. Direct-child reaping does not
prove descendants stopped.

The runner is a small deterministic builder supervisor. Same-host/UID tampering,
compromised Python/Git/compiler/kernel, forged JUnit by malicious tests, and
independent reviewer isolation remain outside its attestation claims. No native
run is implied by the supervisor's fake-child unit controls.
