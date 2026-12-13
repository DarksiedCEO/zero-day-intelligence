# Block 19 handoff — evidence decay and STALE propagation

**Status: controller expiry and STALE propagation implemented in the local laboratory; full source-bound evidence and independent assurance remain pending.** Continue on `codex/genesis-implementation` with local-only work until GitHub access is authorized. Production remains `NOT_CERTIFIED`.

The implementation adds a strict version-bound `ExpiryDecision`, an injected
trusted clock, an authorized expiry API in both backends, and a version 3
PostgreSQL journal operation. The decision time is recorded and replay does
not sample the reopening host's clock. Exact deadline expiry, transitive
invalidation, stale source rejection, malformed operation denial and
recomputed-hash journal tampering have focused regression coverage. The
controller supplies the deadline; no automatic freshness policy is claimed.

## Baseline behavior and constraints before this implementation

- `EvidenceState.STALE` is vocabulary in `src/zero_day/contracts.py`, but `EvidenceLedger.transition` deliberately denies direct `STALE` promotion. Keep that denial for unqualified callers.
- `EvidenceRecord` has no timestamp, expiry, or decay reason. Neither `Observation.observed_at` nor a binding's `imported_at` alone is an authorized expiry decision.
- `EvidenceLedger._invalidate` already validates reachable lineage before changing records and marks transitive dependents `CONTESTED`. Its write path is serialized by the process-local lock.
- `EvidenceLedger._derive_locked` currently excludes several disputed parent states; it must also exclude `STALE`. A stale root must not regain a factual state through `transition`.
- `SourceGate` requires a current `SOURCE_REPORTED` binding, so a stale root should fail source admission without a new authority path.
- `postgres_evidence.py` has versioned typed operations, deterministic replay, tenant advisory locking, bounded journal capacity, exact result confirmation, and historical v1/v2 events. Replay must never decide expiry using the replay host's current clock.

## Implementation and verification sequence

1. **Contract and policy.** Define a versioned, controller-owned expiry decision with strict UTC-aware chronology and an explicit trusted-clock input. Reuse `LosslessAwareDatetime` and `instant_microseconds` patterns. Deny absent, naive, malformed, unrepresentable, or model-supplied authority. Specify exact boundary behavior and repeated-expiry disposition.
2. **In-memory state.** Add a dedicated authorized expiry method. After validating the decision and clock, call the existing atomic invalidation path to mark the root `STALE` and transitive dependents `CONTESTED`. Preserve terminal-state precedence and reject stale parents for new derived records. Define whether repeated expiry is idempotent or denied; the current invalidation path increments a root version on each call and must not be reused for repeats without an explicit rule. Keep direct generic `transition(..., STALE)` denied.
3. **Durable journal.** Add a distinct versioned operation and exact result contract. Record the validated expiry decision and decision time. Extend `decode_operation`, `_apply`, owner API, and replay while retaining historical v1/v2 decoding. Check journal admission and exact post-write replay before acknowledgement; uncertain writes remain held for reconciliation.
4. **Consumers and negative controls.** Verify binding and source admission fail closed for stale records. Test pre-expiry denial, exact expiry boundary, wrong tenant/authority, forged or faulty clocks, poisoned cross-tenant lineage with no partial update, repeated operation, descendant propagation, historical reopen, journal tampering, and rollback. Add meaningful mutation controls for the new policy and propagation guards.
5. **Evidence.** Run focused tests on Python 3.12 and 3.14, then clean-pin unit, selected PostgreSQL, local replay, and mutation profiles. Retain raw receipts and tamper controls; request independent AEGIS reproduction before any certification claim.

## Scope and estimate

This is Wave 3, Block 19 in `ARCHITECTURE_DECISIONS.md`. It is estimated at **16–32 focused engineering hours**, subject to actual defects and compatibility findings. It does not require live provider calls or licensed sports data to begin. It does not remove the hosted CI, protected holdout, independent reviewer, or signer gates.
