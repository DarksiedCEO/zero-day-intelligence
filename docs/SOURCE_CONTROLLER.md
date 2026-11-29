# Source-bound mission preparation

`SourceController` prepares public synthetic missions on an owned PostgreSQL instance. Its explicit version-3 request takes a mission, a format-2 source manifest, a named baseline and sorted case probabilities. It derives the dataset digest from the manifest and restores the Observations from the evidence journal. The request has no outcome or caller-supplied Observation fields.

```python
from zero_day.source_controller import SourceController, SourcePreparationRequest

controller = SourceController(mission_ledger, durable_admissions, sandbox)
request = SourcePreparationRequest(
    format_version=3, mission=mission, manifest=manifest,
    baseline_name="public-half", baseline=baseline,
)
prepared = controller.prepare(request, principals=mission_grants)
original = controller.historical(request, principals=read_grants)
```

Construct the gate, ledger and real `SandboxRunner` for the same owned laboratory scope. The gate retains the evidence and submission authorities and controller clock. Preparation checks OBSERVE, SYNTHESIZE and EXPERIMENT grants for the mission. Historical reads require a fresh OBSERVE grant. These roles remain with the trusted test or controller process.

## What commits

The definition binds the canonical v3 request, actual runtime and code digest, primitive registry, backend and adapter. Existing v2 definitions retain their meaning and require their original compatible code/runtime to replay. Reusing a registered tenant/mission key with another definition conflicts.

Scout receives current, owner-derived observations and records their ordered digests. The ledger charges a SYNTHESIZED reservation before dispatch. After the reservation commits, the controller checks the synthesis grant and cutoff before starting the isolation proof. If the cutoff passed while the ledger was charging the reservation, the charge remains pending and the next authorized prepare call closes it as abandoned. The controller checks the grant and cutoff again immediately before launching the worker. The worker receives observations and bounded generation limits. The source snapshot can change during computation.

After synthesis, the gate rechecks every source under the evidence tenant lock. The same owned transaction locks the forecast identity, admission inventory and mission header, verifies the reservation, and authorizes the freeze at its decision instant. It writes the fresh canonical forecast, durable source admission and version-3 SYNTHESIZED checkpoint. The checkpoint stores the ordered hypotheses, original forecast time and definition, manifest, forecast and admission digests. The ledger and gate both confirm the final writes after deferred effects. The response carries the original admission and checkpoint hash after commit.

## Recovery

| State | Observable behavior |
| --- | --- |
| Valid STARTED/SCOUTED prefix without a charged dispatch | An explicit prepare call can resume after checking the definition, current bindings, budget, grants and cutoff. |
| Reservation left by a dispatch without a committed checkpoint | The next authorized prepare call records an abandoned attempt in the charged slot and denies further dispatch. An active mission lock yields busy. |
| Matching completed checkpoint and admission | Prepare validates current source eligibility and returns the original decision. Historical reads verify the original pair and checkpoint and remain available after retraction or cutoff. Their clock sample authorizes access; the original admission time comes from storage. |
| Occupied forecast without a matching admission and checkpoint, missing companion, or conflicting history | Preparation denies the request. It never adopts an existing forecast or repairs missing historical evidence. |
| Transport or commit acknowledgment failure | The operation may have committed. Reopen with the exact request and read the stored checkpoint/admission. A missing or unavailable read alone cannot establish the cause of the original failure. |

The current check describes source state at the locked read. A later retraction preserves the historical record. This API ends at preparation and carries `UNQUALIFIED_LABORATORY` and `HELD`. Durable guarded completion, atomic terminal disposition and certification are outside this contract.
