# Functional MVP acceptance matrix — updated December 16, 2026 (Pacific)

This matrix separates local builder execution from the functional MVP and
Fortress certification gates. The current source-bound builder checkpoint is
`da9b63b96cd52e15776d237c4426f3d2ab15bc7c`: 1,945 unit and 610 selected
PostgreSQL tests returned exit 0 on each of Python 3.12 and 3.14, with zero
failures/errors/skips; 76/76 general and 104/104 PostgreSQL planted defects
were caught. The separate phased-controller and contract suites passed 106
tests on each interpreter. Ruff and mypy passed. See [the exact evidence index](../assurance/phased-isolated-scout-da9b63b/README.md).
No row grants production authority.

At the pushed source checkpoint `1eb432e6fe84dfb875df19f94fefdde08ad64b0a`
(tree `b6605f91f69eabbee077e5b803fa4074fa9202ac`), full local unit suites
passed 1,982/1,982 and owned PostgreSQL suites passed 732/732 on each of
Python 3.12 and 3.14. Ruff, mypy and 76/76 builder planted-defect mutations
passed. The source laboratory completed two cycles with 48 resolved public
synthetic cases and its packet auditor returned `CONSISTENT`. These are local
builder results. At that same source revision, the hosted PostgreSQL job
passed six selected tests, while the core hosted job was canceled before any
steps after failing to acquire a macOS ARM runner on both the initial attempt
and one targeted rerun. A later workflow-only runner change requires fresh
hosted execution; it does not retroactively establish a pass at this source
revision.

At earlier commit `e1166156b15480dd066fbb0eaefebf536931a2ae`, the phased
Adversary gained a bounded isolated worker. The [source-bound local record](../assurance/phased-isolated-adversary-e116615/README.md)
shows 1,951 full unit tests and 77 phased PostgreSQL tests passing on each of
Python 3.12 and 3.14. The later `c9d22f2` revision passed the hosted
laboratory, including this worker. This narrows
one local dispatch gap but does not activate or qualify the proposed 26 roles.
The [bounded AEGIS advisory](AEGIS_ADVERSARY_ADVISORY_2026-12-16.md) found an
overstated counterevidence task claim; the registry wording has been narrowed.
At subsequent commit `27c92c51f595ba54990b7e3bd34c321bb79f67fd`,
source completion also uses the isolated Adversary, with transaction rollback
on worker failure. Its [local evidence](../assurance/source-isolated-adversary-27c92c5/README.md)
records 1,951 unit and 726 owned PostgreSQL tests on Python 3.12 plus 50
source-completion tests on Python 3.14. The legacy SQLite controller gained
isolated Adversary dispatch at `1007511`; `168b116` repairs committed-stage
replay after a bounded AEGIS reliability review reproduced a ledger conflict.
The repaired full local Python 3.12 unit suite passed 1,964/1,964. The
[source-bound Crew advisory](AEGIS_SOURCE_COMPLETION_ADVISORY_2026-12-16.md)
reproduced rollback and contention in a bounded scope and retained the
independent-assurance hold.
The [fresh PostgreSQL schema baseline](POSTGRES_SCHEMA_LINEAGE_LAB.md)
fingerprints 12 current tables and detects deliberate column and schema ACL
drift. One [pinned historical upgrade rehearsal](POSTGRES_SCHEMA_LINEAGE_LAB.md)
preserves one row each in `missions`, `events`, `pending`, and `jobs` with
full-row digests while converging an 11-table schema to the fresh 12-table
catalog. Versioned production migrations, rollback and a general
prior-release upgrade matrix do not exist. The
[bounded Crew advisory](AEGIS_POSTGRES_CI_ADVISORY_2026-12-16.md) retains the
data, supply-chain and test-integrity holds.

| Requirement | Current evidence | Status and next proof |
| --- | --- | --- |
| Five-primitive end-to-end loop | `source_controller.py`, `source_completion.py` and the selected owned PostgreSQL profile execute the local source mission. | **Builder executed** with public synthetic fixtures. A live provider and real source are held. |
| Authorization, budgets, isolation and recovery | Fixed profiles, negative controls, replay and planted-defect campaigns at the tested source. The source-bound Scout final freshness check and stage append are serialized against source retraction; the phased Scout and Synthesizer paths recheck cutoff before staging. A later [owned child-process recovery test](../assurance/phased-sigkill-874e58f/README.md) kills the child after resolution commit and resumes exact completion from reconstructed database handles on Python 3.12 and 3.14. | **Builder tested** within the local trusted-controller boundary. A separate reviewer later reran that focused case twice with a builder-supplied verified PostgreSQL archive; independent binary custody and full hostile runtime qualification remain held. |
| Frozen baseline and explicit negative outcome | The source workflow and the [held domain demo](INTEGRATED_LAB_DEMO.md) freeze inputs before outcomes; the demo returns `NO_DISCOVERY` even with a favorable toy score. | **Builder executed**. Synthetic scores establish no predictive skill or advertising lift. |
| Reproducible local packet | The original [retained packet](../assurance/integrated-demo-39f96b4/README.md) is byte-identical across Python 3.12 and 3.14. The later [version 6 owner-write packet](DURABLE_ADMISSION_LAB.md) binds two ordered sports admissions and resolutions plus advertising source, forecast, admission and outcome bodies to an exact commit/tree and SHA-256; its separate local verifier returned exit 0. | **Same-team structural check.** The packet verifier cannot reproduce the stopped database or authenticate independent custody or signature. |
| Domain data joined to durable evidence | The owner journals exact public synthetic sports/ad bytes. The [atomic sports admission gate](DURABLE_DOMAIN_ADMISSION.md) writes two guarded HELD admission rows. The [version 6 synthetic sidecar](DURABLE_ADMISSION_LAB.md) stores and reads back each sports outcome before the next forecast, then atomically writes the advertising forecast and separate immutable admission before a later outcome in the same owned PostgreSQL session. HELD scores are recomputed from stored forecast/outcome inputs. | **Partly implemented, held.** The local durable mechanism is builder tested; source rights, independently sealed outcomes and real-domain evaluation remain absent. No separate score row is needed for the current derived score. Local resolution receipts remain internal to the trusted controller. |
| Proposed 26 MVP specialist definitions | Fifteen templates are data-only; five primitive runtime roles are deterministic. A [five-role preflight](SPECIALIST_QUALIFICATION.md) validates singular tasks, definition digests and local scope. Data-only [Synthesizer and Scout draft bindings](SPECIALIST_GENOMES.md) check registered singular tasks, schemas, current worker wire fields and sandbox invocation values. `SourceController` and the phased PostgreSQL controller exercise bounded isolated Scout metadata paths; both also use isolated Synthesizer paths with fresh authority and worker binding. Both PostgreSQL completion paths and the legacy controller send reduced Adversary score summaries through an isolated worker and validate its response before the challenge stage. A [source dispatch inventory](PRIMITIVE_DISPATCH_INVENTORY.md) records declared controller paths for all five primitives. | **Partly implemented, held.** These local checks are tested; no 26-role activation, individual qualification or independent reviewer proof exists. The source inventory does not prove runtime dispatch. Do not create roles to satisfy a count. |
| Licensed real domain data and live provider | No authorized licensed dataset, provider credentials or spending authority is in this local evidence. | **Held.** Prove source rights, timestamp custody, frozen predictions and named real baselines before a skill claim. |
| Independent assurance and certification | AEGIS v4 local preflight found 91 self-tests with one platform skip and 66/68 original mutations caught. A [source-bound static grant inventory](AEGIS_REVIEWER_DISPATCH_GATE.md) found 22 pinned roles, 12 Red Team, all 22 declaring Bash and Read; installed hook presence was observed. Reviewer isolation, dispatch, holdouts and distinct signer remain unverified. | **Held / NOT_CERTIFIED.** Independent AEGIS Crew and Red Team reproduction, protected evaluation and a separate verdict authority are required. |
| Hosted CI and release | [Run 49895524943](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/49895524943) at `f7fade3` completed both separate macOS jobs: core JUnit 1,978 tests, zero failures/errors/skips, 76/76 general mutants caught; PostgreSQL JUnit four selected restore/schema/upgrade tests, zero failures/errors/skips, with pinned build manifest. At `1eb432e`, [run 49908376971](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/49908376971) passed six selected PostgreSQL tests, but the core job was canceled before executing any steps on both attempts because no macOS ARM runner was acquired. | **Builder hosted workflow passed at older `f7fade3`; current-source core CI held.** The selected PostgreSQL CI cases do not prove versioned production migrations. Independent certification remains held. No merge or deployment is authorized. |

Measured by these nine stated requirements across retained revisions: five
have builder demonstrations (including hosted CI at `f7fade3`), two are partly
implemented and two remain unmet. At the current source checkpoint
`1eb432e`, the stricter current-revision count is **four builder demonstrated,
three partial and two unmet** because full hosted CI has not passed at that
revision. These are counts of evidence states, not a percentage of
engineering effort or a certification score.

The sports admission gate reports a lost commit acknowledgment as uncertain
and requires exact historical reconciliation. The advertising gate likewise
reports uncertainty and denies a blind retry; its owner state must be
inspected. The current integrated packet remains an offline mechanism check
and **does not complete Block 26 or the functional MVP**. The next proofs are
qualified specialist dispatch, licensed real data, sealed holdouts and hosted
CI when authorized.
