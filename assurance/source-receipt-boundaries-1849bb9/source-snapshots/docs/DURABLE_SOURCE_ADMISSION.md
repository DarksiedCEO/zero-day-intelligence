# Durable source admission

An offline laboratory controller can persist a source-gated freeze decision and recover it by tenant and mission after a lost reply. The admission remains `UNQUALIFIED_LABORATORY` with certification `HELD`.

Construct `DurableSourceGate` with the evidence and forecast owners for the same owned database and schema, their retained authority handles, and the controller's aware clock. The caller supplies the same exact typed frozen forecast and format-2 manifest accepted by `SourceGate`.

```python
from zero_day.durable_source_gate import DurableSourceGate

gate = DurableSourceGate(
    evidence, book,
    evidence_authority=evidence_authority,
    submission_authority=submission_authority,
    clock=controller_clock,
)
decision = gate.submit(forecast, manifest)
saved = gate.historical(forecast.tenant_id, forecast.mission_id)
current = gate.verify_current(forecast.tenant_id, forecast.mission_id)
```

| Operation | Meaning |
| --- | --- |
| `submit` | Requires a fresh forecast identity. Returns the stored forecast, the full original v2 receipt and a domain-separated durable admission digest after commit. Existing forecasts conflict, including identical retries. |
| `historical` | Reads both stored rows, verifies their bytes, scope, identity, hashes and original chronology, and returns the original decision. Later resolution or retraction preserves this history. The read has no clock dependency. |
| `verify_current` | Also replays the evidence journal, checks the original head at its recorded sequence and verifies each bound Observation remains eligible. Returns the same admission and the current validated head. A later unrelated append can advance that head. A later retraction denies current use. |

After a transport failure, read the identity explicitly and compare the recovered forecast and manifest digests to the original request. An absent admission raises `AdmissionMissing`. An invalid stored pair raises an integrity error. A connectivity error leaves the outcome uncertain. The gate performs no automatic retries.

## Storage and write order

The opt-in constructor adds `source_admissions_v1` to the existing, marked laboratory schema on PostgreSQL 18. It verifies the live relation and column shape, constraints, forecast foreign key and write guards. Reopening requires the canonical composite primary index as the only index and checks that the immutable trigger covers updates to every column. A mismatched catalog shape raises an error. The installed guard rejects ordinary updates, deletions and truncation. The exact forecast bytes stay with the canonical forecast book. The admission row records its forecast digest, full source manifest, original evidence head and original UTC decision time. Both rows must remain available for historical recovery.

A tenant can store up to 1,024 admissions and 16 MiB of receipt bytes. Each receipt is limited to 128 KiB. Before loading admission receipt bodies or writing the forecast, submission checks the locked inventory metadata for one available row and enough space for the exact new receipt. A tenant at either limit can still read its existing admissions. The v1 durable digest is SHA-256 over canonical UTF-8 JSON for the object with `domain` equal to `zero-day.durable-source-admission.v1`, integer `format_version` equal to 1, and `receipt` equal to the original canonical v2 receipt.

One owned transaction holds the evidence tenant lock and then the forecast book mission lock through commit. The gate replays the evidence once, checks the sources and samples the clock once under both locks. This UTC decision instant determines the receipt bytes and is passed to the book for cutoff validation. Commit occurs after capacity validation, both writes and final readback. After the admission insert and constraint flush it reads back the bounded tenant admission inventory and confirms the exact unresolved forecast bytes. It verifies the actual source journal bytes against the initial hash chain again, without a second semantic replay. A mismatched write, missing row, collateral tenant admission or altered source chain aborts the transaction.

## Compatibility and scope

Existing callers continue to use the ephemeral v2 gate or the idempotent public book. Opening a durable gate adds empty storage to existing owned labs. Older forecast rows carry no durable admission and receive no backfill. Reopen a mission profile using the compatible runtime already required by that profile's code digest.

This is a local historical record under a trusted controller, database owner and clock. Whole-database replacement or rollback remains within that trust boundary. A current read describes eligibility while the locks were held. Atomic mission preparation, scoring, terminal disposition, independent custody and external source authenticity require separate mechanisms.

Exported envelopes reject intrinsic contradictions even without storage access: the original head must contain at least four journal events for every distinct bound source, a current head cannot precede the original anchor, and equal sequence numbers require equal hashes. A larger current sequence alone cannot establish ancestry; the live owner still verifies the retained anchor and chain. These checks validate consistency and do not authenticate a supplied artifact.
