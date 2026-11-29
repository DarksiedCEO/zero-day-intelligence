# Offline build metadata in source completion packets

The terminal suffix can be internally consistent while the packet names a different build. At both reviewed revisions, four independently changed fields or spellings passed JSON parsing with the same terminal head. Each change produced a different definition digest when checked with the exact original preparation request.

| Change from the positive fixture | Packet-only JSON parse | Definition recomputed with original preparation |
| --- | --- | --- |
| Different well-formed CPython runtime identity | Accepted | Differs from recorded definition |
| Runtime spelling `local` | Accepted | Differs from recorded definition |
| Different lowercase 64-character code digest | Accepted | Differs from recorded definition |
| Different lowercase 64-character primitive-registry digest | Accepted | Differs from recorded definition |

The positive fixtures used the actual `_packet_build()` and `_definition(preparation, build)` functions from each revision. They used the ledger digest for their four-event suffix. The probe varied only the indicated build field in the serialized packet. Every variant retained the same supplied definition, checkpoint and terminal hash. These are parser fixtures with synthetic data. [Reproducible probe](probe.py) · [4fc2a1e results](4fc2a1e.json) · [3b7ab46 results](3b7ab46.json)

**Offline scope.** At `3b7ab46`, the parser validates sequences four through seven with the supplied definition digest and checkpoint. Its suffix guarantee holds for the bytes it names. Computing the definition also requires the complete canonical preparation, including the mission and baseline. Those inputs are outside the packet. The guarded score similarly needs the original forecast and outcomes for independent numerical recomputation. A well-formed alternative build digest cannot be distinguished from the originating digest using the packet alone.

**Owner scope.** Both service paths calculate the local build and hash the supplied complete preparation with it. They compare that value with the requested definition and the mission header. They also check the admitted forecast, checkpoint, original outcomes and score. These pure observations establish a limitation of standalone interpretation. They establish no defect in owner recovery, storage or grants.

**Smallest clarification.** Document that packet-only readers can verify the terminal suffix and its deterministic disposition. Build metadata requires the original preparation to recompute the definition and trusted build evidence to identify the producing software. A reader with the originating forecast and outcomes can also recompute the score. This clarification requires no payload or digest changes. If strict lexical producer validity is desired, require the runtime spelling emitted by `_runtime()`, which is `CPython-<major>.<minor>.<micro>`. Comparing the values to the reader’s installed build would reject legitimate cross-runtime inspection. The packet remains an unsigned laboratory result with certification HELD.
