# Source-bound mission completion

`SourceCompletion` resolves an already prepared, public synthetic v3 mission. A successful transaction stores the exact book outcomes and four mission events together. The EXPERIMENTED event contains the original guarded evaluation receipt, including its evaluation time and evidence head. The final event records HELD or NO_DISCOVERY. Both dispositions carry `UNQUALIFIED_LABORATORY` and certification `HELD`.

```python
from zero_day.source_completion import SourceCompletion, SourceCompletionRequest

service = SourceCompletion(preparation_controller, evaluator)
request = SourceCompletionRequest(
    format_version=3,
    preparation=preparation_request,
    definition_sha256=prepared.definition_sha256,
    checkpoint_sha256=prepared.checkpoint_sha256,
    admission_sha256=prepared.admission.admission_sha256,
    outcomes=typed_outcome_bundle,
)
packet = service.complete(request, principals=completion_grants)
original = service.historical_completion(request, principals=read_grants)
```

Configure preparation and evaluation with the same durable admission owner. The evaluator retains the real evidence, submission, resolution and scoring handles. Provide fresh mission grants for EXPERIMENT, CHALLENGE and ARBITRATE. Historical reads require OBSERVE. The caller supplies case labels through the typed book contract after the forecast cutoff. The generating worker receives no labels and completion starts no subprocess.

## Transaction and recovery

Under the execution session lock, the cooperating owners use one data transaction. They take the evidence tenant lock, book identity and row locks, admission row lock and mission header lock in that order. They verify the original preparation, current bound source references, exact admission and all four remaining mission slots. A complete mission requires at least seven steps. The book enforces the ordered resolved cases, forecast identity and chronology. An already resolved row requires a matching committed mission decision for replay.

When replaying a terminal mission, the controller rechecks the required live grants or historical OBSERVE grant after acquiring the owner and mission-header locks. It checks authority before reconstructing the terminal decision and immediately before recomputing the original score. Live scoring requires EXPERIMENT, and historical scoring requires OBSERVE. Preparation reads of a completed mission also recheck EXPERIMENT or OBSERVE before verifying its terminal stages. It authorizes the deterministic Adversary and Arbiter at their use points. A fresh completion appends EXPERIMENTED, CHALLENGED, ARBITRATED and the terminal event, with no execution reservation. Each append requires the exact previous prefix. After all writes and deferred effects, the owners verify the ledger history, header, pending set, original admission, forecast, outcomes, canonical score and evidence byte chain. The caller receives the packet after commit. The stored evaluation time denotes the resolution decision. The commit can finish later.

The terminal hash comes from the stored event chain. It appears in the returned packet. Each event payload binds earlier data via the ledger predecessor and excludes its own hash. The packet includes the ordered source manifest, guarded score and both evidence anchors. During parsing, the ledger digest function reconstructs sequences 4 through 7 from the SYNTHESIZED checkpoint, definition, tenant, mission and canonical event payloads. The reconstructed terminal hash must match the packet. This verifies consistency within the supplied packet. Recovery additionally checks the owning journal, admission and book.

The packet declares the producer's CPython release, code digest and primitive-registry digest. Parsing checks their formats and permits a different reader runtime. The four terminal events bind the definition digest, which alone cannot verify those three declarations. To verify build provenance, compare the declarations with the retained producer build and recompute the definition digest from that build and the exact original preparation request.

| Durable state | Behavior |
| --- | --- |
| Matching preparation and unresolved forecast | Explicit completion can proceed when source eligibility, grants, chronology and budget allow it. |
| Standalone resolution, missing companion, pending dispatch or partial completion suffix | Deny. No score, replacement time or terminal event can repair missing mission provenance. |
| Matching terminal record | Verify the exact incoming request, stored outcome bytes, original anchors, score, challenge and disposition. Historical completion returns the original packet. Live completion also requires current source eligibility. |
| Later retraction | Block fresh evaluation and live reuse. A verified historical packet remains available. A later unrelated source append preserves the original head and evaluation time in that packet. |
| Lost response around commit | Reopen and call historical completion with the same request and a fresh read grant. A verified terminal record recovers the original decision. An unavailable or rejected read cannot establish whether a write committed. The API performs no automatic retry. |
| Failure before commit | PostgreSQL rolls back the outcome and all four completion stages. The previously committed preparation remains available. |

Use the compatible code and interpreter that prepared the mission. Its definition includes the package code digest, registry digest and runtime identity. Upgrading the package changes that definition. V2 and pre-upgrade histories keep their original identities. The standalone evaluator retains its ephemeral response contract. External label authenticity, database rollback resistance and independent qualification require separate evidence.
