# Prepare-only source controller advisory review

Reviewed commit `59b7e5f4b55938b586f25b3421cf903544b06090`, tree `9f1afea5e2fdbddbd0464ceb765ef809a87b5034`. The probe imported the reviewed Git blobs into an isolated Python process. It used synthetic data, a clock, and recording stand-ins for storage and the sandbox.

**P2. Cutoff can pass during reservation before sandbox startup.** `SourceController.prepare` checks the cutoff at line 313, charges the reservation at line 315, and samples the clock to check the grant at line 317. That second check omits the cutoff. Advancing the fixture clock by one microsecond beyond cutoff inside reservation reached the real synthesizer's startup-proof entry. The final guard after startup still protects the cognitive worker launch. Recheck both grant and cutoff at the same post-reservation instant before starting the proof. Keep the reservation charged.

**P2. Recovery reads event bodies before validating their stored bounds.** `SourceController._state` at line 186 delegates to the canonical ledger history reader. Its first events query selects all payloads and hashes for the identity, with no limit or byte-length projection. It fetches and parses them before comparing the header budget or the v3 prefix. The ordinary write path caps payloads at 1 MiB. Malformed persisted rows and transaction-local side effects can therefore make the readback exceed that bound before rejection. The ordinary existing-registration and append paths use the same history reader. Enforce count, per-row bounds and an aggregate bound on the canonical read path before transferring bodies. The probe recorded the first events query and stopped before returning any bodies.

The source shows the joint write consumes the reserved slot through the ledger's canonical append. The gate and ledger then confirm the selected rows on that transaction. The recovery sequence holds the evidence, book and mission-header locks and compares the reconstructed forecast and checkpoint with the stored admission. The v2 forecast mapper delegates to the same mapping logic. This was a source and pure-probe review. It did not exercise PostgreSQL transaction visibility, deferred effects, lock waiting or Seatbelt execution.

## Probe

`.venv/bin/python -I -B artifacts/source-controller-59b7e5f-review/probe.py` exited 0 at the pinned baseline. [Probe](probe.py)

```text
Expired cutoff after reservation; reached: ['reservation', 'startup proof entry']
First event query: SELECT seq,event_id,stage,payload,previous_hash,hash FROM events WHERE tenant=? AND mission=? ORDER BY seq
```
