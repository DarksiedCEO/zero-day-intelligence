# Offline mission budget laboratory

`tools/mission_budget_lab.py` provides a synthetic USD accounting owner over an operator-provisioned SQLite file. The only dispatch effect is an integer counter in that owner’s process. The discovery controllers have no connection to this sidecar. It has no provider adapter, network connection, credentials or paid-call capability.

A microunit is one millionth of a US dollar. Section 13 of `ARCHITECTURE_DECISIONS.md` proposes maximum mission ceilings of 500,000 for micro consultation, 5,000,000 for standard investigation, 25,000,000 for advanced discovery and 100,000,000 for deep research. Configuration requires an explicit synthetic cap between zero and the corresponding ceiling. No cap or a zero cap admits no positive reservation. Use integer microunits throughout.

## Host API

Import `mission_budget_lab` with the repository’s `tools/` directory available to the host. The operator chooses a new, previously nonexistent file in a private directory and retains the actual four grants. The following example uses a fixed laboratory clock.

Initialization creates the SQLite file with owner-only mode `0600`, including
under a restrictive process umask. Every open requires an owner-UID regular
file with exactly one link and mode `0600`; a public-mode file is denied before
SQLite access. The operator-provisioned parent directory and same-UID path
replacement remain outside this file-mode check.

```python
from datetime import UTC, datetime, timedelta
from pathlib import Path

from mission_budget_lab import BudgetLedger, Cost, Grant, Request, Role, Scope

now = datetime(2026, 1, 1, tzinfo=UTC)
scope = Scope(
    mode="OFFLINE_SIMULATION", ledger_id="lab", tenant_id="demo", mission_id="mission-1",
    definition_sha256="a" * 64,
)
grants = {
    role: Grant(scope=scope, role=role, expires_at=now + timedelta(minutes=5))
    for role in Role
}
owner = BudgetLedger(Path("fresh-budget.sqlite"), scope, tuple(grants.values()), clock=lambda: now)
owner.initialize(grants[Role.CONFIGURE])
owner.configure(grants[Role.CONFIGURE], "micro", 500_000)
request = Request(
    operation_key="fixture-1", request_sha256="b" * 64, maximum_micro_usd=400_000,
    tariff_id="synthetic-v1", adapter_id="counter-v1",
)
owner.reserve(grants[Role.WORK], request)
claim = owner.claim(grants[Role.WORK], request)
assert claim.fresh and owner.synthetic_dispatches == 1
owner.settle(grants[Role.RECONCILE], request, Cost(
    actual_micro_usd=120_000, record_id="fixture-bill-1", evidence_sha256="c" * 64,
))
balance = owner.balance(grants[Role.READ])
assert (balance.cap, balance.spent, balance.held, balance.available) == (500_000, 120_000, 0, 380_000)
```

`initialize` exclusively creates the file. A later owner reopens the provisioned path by constructing an instance with matching scope and operator-issued grants, then calling a scoped operation. Skip `initialize` when reopening. The file stores its ledger ID, format 2, a fresh store-generation ID and immutable configuration per tenant/mission. Format 1 was an earlier prototype without durable confirmation identities. Opening it raises a schema error. Provision a fresh version 2 laboratory store. There is no automatic migration or historical backfill. A new mission in the same file also needs a separate explicit cap. Trusted host code chooses a stable logical operation key, digest of its synthetic request, and a maximum derived from the synthetic tariff. Retrying with a different key denotes a different operation and consumes additional capacity.

Identity of the retained grant, matching role and scope, and an unexpired aware clock are required. A grant with the same serialized fields is insufficient. The owner checks permission before SQLite I/O, after it acquires the database writer lock and before acknowledging its decision. After a claim commits it checks again before incrementing the synthetic counter. Expiry, interruption or lost acknowledgement in that interval can leave the claim held with no simulated dispatch. A separately provisioned reconciler can subsequently resolve it. Trusted host code must keep grants, owner construction and clocks away from worker input.

## Accounting and recovery

| Persisted phase | Charge and allowed operations |
|---|---|
| RESERVED | The ledger holds the original maximum. The first valid claim or a pre-claim release can win. Exact reserve retries return the stored operation. |
| CLAIMED_HELD | The ledger continues holding the maximum. Only the caller whose own fresh claim is independently confirmed can increment its local counter. If another owner already settled the claim before confirmation, the caller sees the settlement and suppresses its simulated dispatch. Retried claims return `fresh=False`. A trusted synthetic reconciliation can settle an amount from zero through the maximum. |
| RELEASED_UNSENT | The maximum has been returned. Equal release retries return the stored receipt. The same key cannot dispatch. |
| SETTLED | The actual amount is spent and the remainder has returned to available capacity. Reconciliation retries must match the original cost record ID, evidence digest and amount. The cost record ID is unique across missions within that tenant. |

For example, after holding 400,000 against a 500,000 cap, availability is 100,000. Settlement for 120,000 brings availability to 380,000. The balance always derives from the persisted decisions. Original configuration and transition times are retained when reopened. Historical reads require a currently valid read grant. Reusing a request key with altered identity, attempting a pre-claim release after dispatch claim, or settling above the reserved maximum raises a conflict and retains the existing state.

`BudgetUncertain` means the commit or its independent confirmation could not establish the outcome. Read `attempt(read_grant, original_key)` before deciding how to proceed. An existing claim represents a possible dispatch regardless of the current process’s counter. A counter starts at zero in a new owner. It cannot recover evidence of original execution. A lost response authorizes no retry or refund. A settle or reserve repeated with the same key and exact data cannot charge twice. There is no operation to erase a prior attempt or mint a replacement dispatch permission. An unsent claim may remain held indefinitely if no acceptable settlement arrives.

## Storage and bounds

SQLite `BEGIN IMMEDIATE` serializes competing owner instances on the same file. Each operation owns and closes its own connection. A one-second busy timeout surfaces contention. Each new decision receives a host-generated 256-bit random write ID. Before commit the writer verifies the affected row count and the complete bounded sequence of old and new decisions for the mission. After commit returns and the writer closes, a second connection verifies the store generation and the full expected history prefix, including this specific write ID. Other owners may have appended valid later decisions. Equal requests at the same clock time cannot substitute for the originating write. The second connection holds the SQLite writer lock while checking the latest phase and grant and incrementing the local counter, so competing settlement cannot interleave with that local decision. A silent rollback or an unverifiable confirmation yields no success acknowledgement. If the writer's commit raises, the caller sees uncertainty immediately even if the write ultimately persisted. Schema and header checks reject unsupported shapes and mismatched store ID. A failed initialization can leave its newly created file for inspection.

Each mission admits at most 1,024 distinct attempts for its lifetime. Its maximum history has 3,073 decisions, including initial configuration and at most three per attempt. Metadata bounds precede fetching event bodies, with a 4,096-byte cap per body. Replays verify canonical bytes, scope, phase, cost identity, capacity and nondecreasing UTC instants. The owner stores identifiers and digests, never a source body, provider response or billing credentials. These limits apply within a mission. They do not impose a global file-size limit or prevent a trusted filesystem operator from rolling back or copying a store.

The trusted local host owns the operator grants, database directory, process, synthetic evidence and costs. The sidecar makes no external exactly-once guarantee or claim about the accuracy of provider billing. A paid integration would require separate authority, an enforceable cost bound, credential custody, a durable reconciliation policy and an atomic budget/stage decision in the chosen runtime’s database. Adding it to the runtime also requires versioning the runtime source closure and preserving earlier mission-definition identities.

The focused checks are in `tests/test_mission_budget_lab.py`. Run `python -I -B -m pytest -q -p no:cacheprovider -W error tests/test_mission_budget_lab.py` from the repository root with the project dependencies installed.
