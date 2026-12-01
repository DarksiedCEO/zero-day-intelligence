# Offline mission budget sidecar — advisory hostile review

Scope: retained tools/mission_budget_lab.py, tests/test_mission_budget_lab.py and docs/MISSION_BUDGET_LAB.md working-tree bytes, identified and copied in subject-identities.json/subject/. This is an unintegrated SQLite synthetic accounting sidecar. No controller integration, provider dispatch, real money, network, PostgreSQL, IPC or independent certification is involved. No implementation/tests/docs/lock were edited by this reviewer. Builder remediation may proceed concurrently; these results apply to the retained reviewed bytes, not a later fix.

## Important finding B1: normal-return suppressed commit can acknowledge a fresh claim twice

The transaction owner checks INSERT rowcount, canonical history readback and schema inside the writer transaction, then accepts a normal return from db.commit(). It does not independently establish the decision persisted after the writer closes. claim() receives fresh=True and increments its local synthetic dispatch counter from the pre-commit state.

Controlled adapter fault: subclass sqlite3.Connection and override commit() either to return None without committing, or call self.rollback() then return None. This is an injected commit-acknowledgement/storage-adapter fault, consistent with the existing suppressed-DML/commit-error test model; it is not a claim that unmodified native SQLite normally lies about commit. All SQL execution, locking, row counts and transaction-local reads otherwise delegate to real SQLite.

Reproduction: initialize/configure/reserve normally; inject the fault only during first claim; restore the original connection factory; reopen through a fresh BudgetLedger and retry the exact same request. BOTH CPython3.12 and3.14 observed:

* First caller returns fresh=True and CLAIMED_HELD, increments its counter to1.
* Independent reopening sees the persisted state still RESERVED.
* Second caller returns fresh=True and increments another counter to1, yielding2 synthetic dispatches for the same operation key.

Healthy commit control yields one fresh claim and total synthetic count1. Exact detector is probe.py; lane312/results.json and lane314/results.json contain all three cases each, raw stdout/stderr are retained. Both detector commands exited0 because they intentionally assert the defect and healthy control; that does NOT mean the subject passed qualification.

Relevant reviewed locations: _transaction() commit acknowledgement, _decide() return of local replay state, claim() fresh dispatch increment. Existing focused tests exercise commit exceptions both before/after actual commit and INSERT suppression, but not a normal-return no-op/rollback commit.

Recommended correction: after commit, independently reopen the private store and verify the bounded expected decision/history with current scoped authority before returning a confirmed fresh claim. Reject unconfirmed writes with controlled uncertainty/corruption and no dispatch. Checking only in_transaction is insufficient because rollback-then-normal-return clears it too. Preserve existing uncertain-commit semantics; never reinterpret an exception or absent acknowledgement as permission to dispatch. Recheck scope/expiry at the final dispatch boundary. Handle legitimate concurrent later decisions explicitly rather than silently trusting transaction-local state or requiring an unsafe unbounded read. Fresh regressions should cover configure/reserve/claim/release/settle, both silent variants, independent-reader failures and healthy competing owners.

The parent and assigned builder received the exact reproducer. No remediation verification is claimed in this packet.

## Additional actual controls

additional_controls.py loads ONLY the retained reviewed source snapshot and uses fresh SQLite files in this artifact directory. Its3.12 run exited0 and observed:

* Same operation key in three tenant/mission scopes remained isolated, each with its own100000hold.
* Copied grant identity denied; model_copy negative and boolean amounts denied by semantic revalidation.
* Eight independent owners competing for400000remaining capacity admitted exactly four100000reserves, denied four and preserved held500000.
* Eight independent healthy-commit claim callers for the same key admitted exactly one fresh claim and one total synthetic counter increment.

These are bounded positive/negative/concurrency controls, not proof of all schedules or all authority/recovery behavior. Source inspection also found post-writer-lock and pre-counter expiry checks, immutable per-scope cap replay and tenant-wide cost-record uniqueness; existing tests target these paths, but they were not rerun or promoted to new independent evidence here. No additional concrete defect was established in the bounded review. An advisory review with one demonstrated finding is not certification or an all-controls assurance verdict.

## Exact commands and limitations

From the repository root:

    .venv/bin/python -I -B artifacts/mission-budget-hostile-review/probe.py
    .venv314/bin/python -I -B artifacts/mission-budget-hostile-review/probe.py
    .venv/bin/python -I -B artifacts/mission-budget-hostile-review/additional_controls.py

The first two process results were observed exit0 (tool chunks1fc494/e058be); the third exit0 (e30d73). probe.py originally writes results.json at the packet root; each lane's resulting outputs were moved into its dedicated lane directory immediately after execution. No fabricated JUnit exists. The initial source hash in each probe result matches the retained subject identity; the additional controls deliberately import the copied snapshot so concurrent builder edits cannot change their subject. Temporary SQLite files were created inside this owned artifact directory and removed by TemporaryDirectory; no existing database was accessed.

The trust model excludes malicious same-UID filesystem replacement/rollback and a compromised native library/host. Fault-adapter injection is explicit and synthetic. No real external exactly-once guarantee was tested or inferred. This packet contains all regular files in its inventory, excluding only exact root inventory.json.
