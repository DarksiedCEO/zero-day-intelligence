# Development checkpoint — November 29, 2026

This checkpoint preserves restricted offline laboratory engineering. It is not
production certification or proof that the week-one mission is complete.

Parent revision: `b79379dbef65751cb5cd3813f57b4c8af448fbd2`.

## Changes

- Retain the actual PostgreSQL child process for shutdown and restart authority;
  mutable PID files cannot redirect shutdown or establish successful cleanup.
- Record lifecycle format 2, including actual readiness probes, child reaping and
  forced-containment failures. Preserve source-bound historical format 1 auditing.
- Add six persistence-confirmation mutation cases without relabeling earlier
  inconclusive or surviving mutations.
- Add a bounded public-synthetic soak driver and tests for deadlines, failure
  handling, output limits and nonblocking heartbeat behavior.

## Verification scope

Fresh precommit results are recorded below. Raw local test logs and JUnit reports
are retained under `artifacts/precommit-*` and are not remote evidence artifacts.
The initial restricted PostgreSQL run failed at `initdb`: the outer execution
sandbox denied `shmget`. Native verification uses the same tests with the host
access needed by PostgreSQL and macOS Seatbelt.

- `.venv/bin/ruff check src tests tools integration`: exit 0.
- `.venv/bin/mypy src`: exit 0, 21 source files.
- `.venv/bin/python -m pytest tests -q`: 551 passed, exit 0.
- Native `.venv/bin/python -m pytest tests integration/postgres -q`:
  655 passed, zero failures/errors/skips, exit 0 (111.39 seconds).
- `git diff --check`: exit 0.

These are builder-side Python 3.12 checks. This checkpoint does not claim fresh
Python 3.14 execution or independent reproduction.

## Remaining work

- Execute a short native soak against the committed source before an extended run.
- Execute the newly added mutation cases and retain their actual results.
- Obtain fresh pinned-source advisory review and independent assurance where
  isolation and reviewer authority permit.
- Add an absolute wall-clock cutoff before using the soak driver for a fixed
  unattended window; its current duration bound uses a monotonic clock.

The soak driver has contract tests but this checkpoint does not claim an actual
successful soak. Public synthetic outcomes cannot establish predictive skill.
Independent Crew activation, reviewer isolation and certification remain held.
Production status: **NOT_CERTIFIED**.
