# Functional MVP acceptance matrix — December 13, 2026 (Pacific)

This matrix separates local builder execution from the functional MVP and
Fortress certification gates. The latest tested source is
`39f96b40719de8ba1d75bf3e4104043c9260404e`, tree
`d6745afa521d5d969ff2b8bc5508423bed9068aa`. Its source-bound receipts
are indexed in [Fortress laboratory status](FORTRESS_LAB_STATUS_2026-12-12.md).
No row grants production authority.

| Requirement | Current evidence | Status and next proof |
| --- | --- | --- |
| Five-primitive end-to-end loop | `source_controller.py`, `source_completion.py` and the selected owned PostgreSQL profile execute the local source mission. | **Builder executed** with public synthetic fixtures. A live provider and real source are held. |
| Authorization, budgets, isolation and recovery | Fixed profiles, negative controls, replay and planted-defect campaigns at the tested source. | **Builder tested** within the local trusted-controller boundary. Independent hostile runtime qualification remains held. |
| Frozen baseline and explicit negative outcome | The source workflow and the [held domain demo](INTEGRATED_LAB_DEMO.md) freeze inputs before outcomes; the demo returns `NO_DISCOVERY` even with a favorable toy score. | **Builder executed**. Synthetic scores establish no predictive skill or advertising lift. |
| Reproducible local packet | The [retained packet](../assurance/integrated-demo-39f96b4/README.md) is byte-identical across Python 3.12 and 3.14 and passes an exact-source [local verifier](INTEGRATED_PACKET_VERIFICATION.md). Both domain case hashes derive from exact public synthetic bytes. | **Same-team verified**; the fixed demo does not exercise the grant, eligibility planner or admission table and has no independent custody or signature. |
| Domain data joined to durable evidence | The owner atomically journals exact public synthetic sports/ad bytes and issues held domain receipts. A [snapshot](DURABLE_DOMAIN_MANIFEST.md) and [eligibility planner](DURABLE_DOMAIN_GATE.md) recheck all ordered sports cases and current [mission grant](POSTGRES_MISSION_GRANT.md) under one PostgreSQL transaction. A [preparatory admission table](POSTGRES_DOMAIN_ADMISSION.md) validates bounded historical rows. | **Partly implemented, held.** No domain forecast is admitted; the table has no guarded write or immutability boundary. The local issuer label is not independently authenticated. See the [binding plan](DOMAIN_SOURCE_BINDING_PLAN.md). |
| Proposed 26 MVP specialist definitions | Fifteen templates are data-only; five primitive runtime roles are deterministic. | **Not activated or qualified.** Define concrete singular contracts and prove individual dispatch, scope and qualification where the MVP needs them. Do not create roles to satisfy a count. |
| Licensed real domain data and live provider | No authorized licensed dataset, provider credentials or spending authority is in this local evidence. | **Held.** Prove source rights, timestamp custody, frozen predictions and named real baselines before a skill claim. |
| Independent assurance and certification | AEGIS v4 local preflight found 91 self-tests with one platform skip and 66/68 original mutations caught. Reviewer isolation, dispatch, holdouts and distinct signer remain unverified. | **Held / NOT_CERTIFIED.** Independent AEGIS Crew and Red Team reproduction, protected evaluation and a separate verdict authority are required. |
| Hosted CI and release | Local packet verifiers and tests ran; GitHub was not contacted. | **Held** pending the founder's GitHub go-ahead and hosted runner availability. No merge or deployment is authorized. |

The next engineering block is a versioned domain forecast/admission ledger
that repeats grant, evidence and forecast checks in the same transaction as
immutable writes. It needs lossless uncertain-commit recovery and targeted
PostgreSQL tests. The current integrated packet is an offline mechanism check
and **does not complete Block 26 or the functional MVP**.
