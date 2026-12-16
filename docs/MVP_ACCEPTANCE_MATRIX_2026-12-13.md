# Functional MVP acceptance matrix — updated December 16, 2026 (Pacific)

This matrix separates local builder execution from the functional MVP and
Fortress certification gates. The current source-bound builder checkpoint is
`da9b63b96cd52e15776d237c4426f3d2ab15bc7c`: 1,945 unit and 610 selected
PostgreSQL tests returned exit 0 on each of Python 3.12 and 3.14, with zero
failures/errors/skips; 76/76 general and 104/104 PostgreSQL planted defects
were caught. The separate phased-controller and contract suites passed 106
tests on each interpreter. Ruff and mypy passed. See [the exact evidence index](../assurance/phased-isolated-scout-da9b63b/README.md).
No row grants production authority.

At later commit `e1166156b15480dd066fbb0eaefebf536931a2ae`, the phased
Adversary gained a bounded isolated worker. The [source-bound local record](../assurance/phased-isolated-adversary-e116615/README.md)
shows 1,951 full unit tests and 77 phased PostgreSQL tests passing on each of
Python 3.12 and 3.14. A hosted run for that commit is pending. This narrows
one local dispatch gap but does not activate or qualify the proposed 26 roles.
The [bounded AEGIS advisory](AEGIS_ADVERSARY_ADVISORY_2026-12-16.md) found an
overstated counterevidence task claim; the registry wording has been narrowed.

| Requirement | Current evidence | Status and next proof |
| --- | --- | --- |
| Five-primitive end-to-end loop | `source_controller.py`, `source_completion.py` and the selected owned PostgreSQL profile execute the local source mission. | **Builder executed** with public synthetic fixtures. A live provider and real source are held. |
| Authorization, budgets, isolation and recovery | Fixed profiles, negative controls, replay and planted-defect campaigns at the tested source. The source-bound Scout final freshness check and stage append are serialized against source retraction; the phased Scout and Synthesizer paths recheck cutoff before staging. A later [owned child-process recovery test](../assurance/phased-sigkill-874e58f/README.md) kills the child after resolution commit and resumes exact completion from reconstructed database handles on Python 3.12 and 3.14. | **Builder tested** within the local trusted-controller boundary. A separate reviewer later reran that focused case twice with a builder-supplied verified PostgreSQL archive; independent binary custody and full hostile runtime qualification remain held. |
| Frozen baseline and explicit negative outcome | The source workflow and the [held domain demo](INTEGRATED_LAB_DEMO.md) freeze inputs before outcomes; the demo returns `NO_DISCOVERY` even with a favorable toy score. | **Builder executed**. Synthetic scores establish no predictive skill or advertising lift. |
| Reproducible local packet | The original [retained packet](../assurance/integrated-demo-39f96b4/README.md) is byte-identical across Python 3.12 and 3.14. The later [version 6 owner-write packet](DURABLE_ADMISSION_LAB.md) binds two ordered sports admissions and resolutions plus advertising source, forecast, admission and outcome bodies to an exact commit/tree and SHA-256; its separate local verifier returned exit 0. | **Same-team structural check.** The packet verifier cannot reproduce the stopped database or authenticate independent custody or signature. |
| Domain data joined to durable evidence | The owner journals exact public synthetic sports/ad bytes. The [atomic sports admission gate](DURABLE_DOMAIN_ADMISSION.md) writes two guarded HELD admission rows. The [version 6 synthetic sidecar](DURABLE_ADMISSION_LAB.md) stores and reads back each sports outcome before the next forecast, then atomically writes the advertising forecast and separate immutable admission before a later outcome in the same owned PostgreSQL session. HELD scores are recomputed from stored forecast/outcome inputs. | **Partly implemented, held.** The local durable mechanism is builder tested; source rights, independently sealed outcomes and real-domain evaluation remain absent. No separate score row is needed for the current derived score. Local resolution receipts remain internal to the trusted controller. |
| Proposed 26 MVP specialist definitions | Fifteen templates are data-only; five primitive runtime roles are deterministic. A [five-role preflight](SPECIALIST_QUALIFICATION.md) validates singular tasks, definition digests and local scope. Data-only [Synthesizer and Scout draft bindings](SPECIALIST_GENOMES.md) check registered singular tasks, schemas, current worker wire fields and sandbox invocation values. `SourceController` and the phased PostgreSQL controller exercise bounded isolated Scout metadata paths; both also use isolated Synthesizer paths with fresh authority and worker binding. The phased controller now sends reduced Adversary score summaries through an isolated worker and validates its response before the challenge stage. | **Partly implemented, held.** These local checks are tested; no 26-role activation, individual qualification, all-path isolated dispatch or independent reviewer proof exists. Do not create roles to satisfy a count. |
| Licensed real domain data and live provider | No authorized licensed dataset, provider credentials or spending authority is in this local evidence. | **Held.** Prove source rights, timestamp custody, frozen predictions and named real baselines before a skill claim. |
| Independent assurance and certification | AEGIS v4 local preflight found 91 self-tests with one platform skip and 66/68 original mutations caught. A [source-bound static grant inventory](AEGIS_REVIEWER_DISPATCH_GATE.md) found 22 pinned roles, 12 Red Team, all 22 declaring Bash and Read; installed hook presence was observed. Reviewer isolation, dispatch, holdouts and distinct signer remain unverified. | **Held / NOT_CERTIFIED.** Independent AEGIS Crew and Red Team reproduction, protected evaluation and a separate verdict authority are required. |
| Hosted CI and release | The first [hosted run 49845236569](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/49845236569) exposed an archived reviewer path check tied to the producer checkout. After a source-only repair, [run 49849064713](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/49849064713) at `032560e` passed 1,946 tests and killed 76/76 general mutants; its [artifact is indexed](../assurance/hosted-ci-032560e/README.md). The later [run 49853219613](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/49853219613) at `ca77d73` also passed 1,946 tests with zero failures/errors/skips and 76/76 mutants killed; its [artifact is indexed](../assurance/hosted-ci-ca77d73/README.md). | **Builder hosted checks passed at `ca77d73`; release held.** Later Adversary changes need their own checks. Independent certification remains held. No merge or deployment is authorized. |

Measured by these nine stated requirements: four have local builder
demonstrations, two are partly implemented and three remain unmet. This is a
count of evidence states, not a percentage of engineering effort or a
certification score.

The sports admission gate reports a lost commit acknowledgment as uncertain
and requires exact historical reconciliation. The advertising gate likewise
reports uncertainty and denies a blind retry; its owner state must be
inspected. The current integrated packet remains an offline mechanism check
and **does not complete Block 26 or the functional MVP**. The next proofs are
isolated specialist dispatch, licensed real data, sealed holdouts and hosted
CI when authorized.
