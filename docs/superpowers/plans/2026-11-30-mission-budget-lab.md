# Mission Budget Laboratory Implementation Plan

Use the executing-plans and test-driven-development workflows in the authorized working tree. The owner coordinates release of the global source editing barrier, full test runs and commits.

**Goal**
Provide bounded, transactional mission accounting for synthetic USD amounts with one-shot local dispatch claims and durable resolution of uncertain outcomes.

**Architecture and stack**
A typed Python 3.12/3.14 sidecar owns a fresh SQLite file. A scope-bound trusted host supplies four distinct grants, a clock and immutable operation specifications. Canonical append-only decisions replay into a balance and per-operation snapshots. Only a newly committed claim increments a private, synthetic local dispatch counter. Review the source design in `artifacts/mission-budget-design/design.md`.

## Global constraints

Only new `tools/mission_budget_lab.py`, `tests/test_mission_budget_lab.py`, `docs/MISSION_BUDGET_LAB.md` and this plan are source deliverables. All validation receipts go under `artifacts/mission-budget-lab-work/`. No provider, network, subprocess, external database, recursive worker, automatic retry, real payment, or changes to runtime closure. Model financial authority is absent. The trusted host provisions synthetic capabilities. The existing discovery controller has no monetary gate.

## Implementation and verification

1. Write the focused tests first and record pytest red before creating the component. Bootstrap imports inside tests so a missing component yields an identifiable failed assertion. The baseline includes both schema and ledger cases, alongside the existing full-suite coordinator barrier.
2. Define strict immutable Scope, Grant, Request and Cost contracts. BudgetLedger(path, scope, grants, clock=...) retains capabilities with identity checks. `initialize(config_grant)` exclusively creates a file. `configure(config_grant, tier, cap)` explicitly registers an immutable mission ceiling. `balance(read_grant)` and `attempt(read_grant, key)` authorize reads. Enforce the micro, standard, advanced and deep thresholds in integer USD microunits and default-deny a missing cap.
3. Implement `reserve(work_grant, request)`, `release(work_grant, request)`, `claim(work_grant, request)`, and `settle(reconcile_grant, request, cost)`. Give each one strict transition, scope, capacity and identity checks. Exact retries return the stored decision; claim additionally returns one fresh synthetic observation only after confirmed commit. Use one writer lock, fresh grant checks and bounded stored-row replay. Verify the proposed row sequence after every write, before commit. Keep immutable decisions, original times and a tenant-unique settlement record ID.
4. Against temporary owned SQLite files reproduce concurrent reserve, claim, release and settle orders, failed/lost commit acknowledgements, rollback/suppressed DML, schema drift, invalid persisted decisions, resource caps and resource closure. Compare fresh reopened state, local counter and exact capacities. Tests that inject faults wrap only a real connection’s commit or install an ephemeral trigger in the test connection.
5. Run focused unit tests under both supported interpreters with warnings as errors. Run Ruff and scoped strict mypy over the new module and record failures and corrections. Check exact source/test SHA-256 before handoff. The coordinator owns the broad suite barrier and commit.

## Review focus

- A copied authority or the wrong tenant/definition must never access the store. Check grant expiry after lock acquisition.
- A replayed claim and a commit acknowledgement lost before local dispatch each leave no second fresh dispatch opportunity.
- Racing maximally sized holds conserve money, and repeated cost IDs never settle two operations in billing scope.
- Trigger-suppressed writes and damaged storage cannot yield a successful receipt.
- All connections close on failure, and a full attempt table remains readable and settleable while new IDs are denied.

## Commit confirmation correction

The advisory storage fault returned normally from a SQLite commit while discarding the transaction. Pre-commit verification alone acknowledged a nonexistent decision. Add tests first for initialization and every fresh transition, a competing owner issuing the same request at the same clock time, later legitimate appends, expiry and unavailable independent confirmation. Introduce a fresh version 2 store with a generation ID and host-generated per-write IDs. Verify the exact durable history prefix on a new connection before any fresh acknowledgement. Keep the lock through the local claim phase check and synthetic counter increment. A commitment whose confirmation cannot be established remains uncertain. Preserve the original failed and corrected runs under `artifacts/mission-budget-lab-work/commit-confirmation/`.
