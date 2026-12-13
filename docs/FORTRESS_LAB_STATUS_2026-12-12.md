# Fortress laboratory checkpoint — December 12, 2026 (Pacific)

## Latest held domain admission scaffold checkpoint — December 13

At clean source `39f96b40719de8ba1d75bf3e4104043c9260404e`, tree
`d6745afa521d5d969ff2b8bc5508423bed9068aa`, a closed held record and
owned PostgreSQL table support bounded historical reads for a future atomic
sports forecast admission. The table has no public insert API or database
immutability guard. No forecast or admission is written by this slice.

| Source-bound check | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full installed-wheel unit profile v15 | 1,824 pass; zero fail/error/skip | 1,824 pass; zero fail/error/skip | [Unit](../assurance/native-unit-39f96b4/README.md) |
| Selected PostgreSQL profile v15 | 558 pass; zero fail/error/skip | 558 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-39f96b4/README.md) |
| Local workflow replay | 117/117 verifiers and fresh `NO_DISCOVERY` | 117/117 verifiers and fresh `NO_DISCOVERY` | [Replay](../assurance/local-replay-39f96b4/README.md) |
| General mutations | 70/70 planted defects caught | Not repeated | [General mutations](../assurance/mutations-39f96b4/README.md) |
| PostgreSQL mutations | 88/88 planted defects caught | Not repeated | [PostgreSQL mutations](../assurance/postgres-mutations-39f96b4/README.md) |

Five same-team packet verifiers accepted the untampered records and rejected
21/21 altered controls. The [readiness report](../assurance/readiness-39f96b4.json)
returned `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD`, production
`NOT_CERTIFIED`. The [fixed synthetic demo](../assurance/integrated-demo-39f96b4/README.md)
was byte identical across Python versions, SHA-256
`f5dc50a41944a885c575dafbdb0bdbca3883297c75ccba77897d9a5c0cdb9e3b`,
with `NO_DISCOVERY`/`HELD`. It does not exercise the new admission table.

Initial attempts are excluded from passing evidence: a native unit run under
the default host sandbox failed 74 isolation/shared-memory tests; the
permitted native run passed. A first 88-case PostgreSQL mutation campaign
had one inconclusive case because its patch changed schema shape during
setup; the corrected mutation was tested at `39f96b4` and all 88 were
killed. GitHub was not contacted. Independent AEGIS dispatch, reviewer
isolation, protected holdouts, real licensed data, provider authority,
distinct signer, and atomic forecast admission remain held.

## Latest local mission-grant and held domain gate checkpoint — December 13

At clean source commit `dcf49dbc46994607d46d35c2f2cc07cae62cc0a3`,
tree `bdc584a8c07ec38f60f161a47512ddfd76dbb14b`, the owned laboratory
mission-grant ledger can issue and revoke bounded local grants. The held
domain planner checks an exact current grant, all ordered evidence bindings,
and an unused forecast identity in one read transaction. It retains the
grant body and digest in the plan. It writes no forecast or admission row,
and does not authenticate an external issuer or source producer.

| Source-bound check at `dcf49db` | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full installed-wheel unit profile v14 | 1,816 pass; zero fail/error/skip | 1,816 pass; zero fail/error/skip | [Unit](../assurance/native-unit-dcf49db/README.md) |
| Selected PostgreSQL profile v14 | 555 pass; zero fail/error/skip | 555 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-dcf49db/README.md) |
| Local workflow replay | 117/117 verifiers and fresh `NO_DISCOVERY` | 117/117 verifiers and fresh `NO_DISCOVERY` | [Replay](../assurance/local-replay-dcf49db/README.md) |
| General mutations | 70/70 planted defects caught | Not repeated | [General mutations](../assurance/mutations-dcf49db/README.md) |
| PostgreSQL mutations | 86/86 planted defects caught | Not repeated | [PostgreSQL mutations](../assurance/postgres-mutations-dcf49db/README.md) |

All five same-team packet verifiers accepted their untampered packets and
rejected 21/21 altered controls. The [readiness report](../assurance/readiness-dcf49db.json)
returned `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD`, production
`NOT_CERTIFIED`. The [fixed synthetic demo](../assurance/integrated-demo-dcf49db/README.md)
was byte identical across Python versions, SHA-256
`74472fd73697ce498fe7338185cb91a101977ed8f6297591d69c002a7de93e3d`,
with `NO_DISCOVERY`/`HELD`. It does not exercise the new mission-grant gate.

An earlier source-bound campaign at `16ecd222` had a deadline-sensitive
Python 3.14 unit failure under concurrent heavy test lanes and three
surviving negative-control mutations. The corrected 3.14 unit run was
isolated, and all three controls were repaired and killed at `dcf49db`.
Only the final clean-source results above are counted as passing evidence.
Independent AEGIS dispatch, reviewer isolation, protected holdouts, real
licensed data, provider authority, distinct signer, and atomic forecast
admission remain held. GitHub was not contacted.

## Latest local held domain eligibility checkpoint — December 13

At clean source commit `6303d36d634b9731f152d94c66664ebf7806a428`,
tree `246ffd435a54b3d3f1841689f66e34d697e38157`, the durable evidence
owner can snapshot all ordered synthetic sports bindings under one tenant
transaction lock. A controller-scoped domain planner can also check current
bindings, chronology and an unused forecast identity in one read transaction.
Both outputs remain `HELD`; neither writes or admits a forecast. The existing
mission/principal and import clock are controller assertions, not independent
durable authority or source custody.

| Source-bound check at `6303d36` | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full unit profile v13 | 1,809 pass; zero fail/error/skip | 1,809 pass; zero fail/error/skip | [Unit](../assurance/native-unit-6303d36/README.md) |
| Selected PostgreSQL profile v13 | 538 pass; zero fail/error/skip | 538 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-6303d36/README.md) |
| Local workflow replay | 117/117 verifiers and fresh `NO_DISCOVERY` | 117/117 verifiers and fresh `NO_DISCOVERY` | [Replay](../assurance/local-replay-6303d36/README.md) |
| General mutations | 70/70 planted defects caught | Not repeated | [General mutations](../assurance/mutations-6303d36/README.md) |
| PostgreSQL mutations | 80/80 planted defects caught | Not repeated | [PostgreSQL mutations](../assurance/postgres-mutations-6303d36/README.md) |

Five same-team packet verifiers and 21/21 altered controls passed. The
[readiness report](../assurance/readiness-6303d36.json) returned
`LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD`, production
`NOT_CERTIFIED`. The [fixed synthetic demo](../assurance/integrated-demo-6303d36/README.md)
was byte identical across Python versions, SHA-256
`6a93c426847e91e957a30cbdeb5868555d551a812245f1cb521ca2e551271190`,
with `NO_DISCOVERY`/`HELD`. It does not exercise the new domain planner.

An initial direct unit run without the explicit SDK had 31 native C test
failures; the fixed source-bound runner with the SDK passed on both versions.
An initial 3.14 receipt was made by the 3.12 controller and failed readiness;
both 3.14 profiles were rerun with the correct controller. An 80/80 mutation
attempt at `e1c7c72` was inconclusive because new untracked inputs appeared
during the run; the final `6303d36` campaign has a clean source pin.
Independent AEGIS dispatch, reviewer isolation, protected holdouts, real
licensed data, provider authority, distinct signer, and a mission-bound
atomic forecast admission remain held. GitHub was not contacted.

## Latest local durable domain import checkpoint — December 13

At clean source commit `748c120d1ede8c659e778d55da3f3f8c9cc6ebef`,
tree `c055d5741c66eaf62637cb47e85710ae59e282a2`, public synthetic
sports and advertising cases can be bound by the evidence owner from exact
retained bytes. A distinct version 4 PostgreSQL event supports mixed old
Observation and new domain replay, with atomic source import and owner result
confirmation. A held sports manifest can map current owner-issued cases in
memory, but its checks are sequential and its mission label is caller
supplied. No domain forecast gate or Block 26 completion is claimed.

| Source-bound check at `748c120` | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full unit profile v11 | 1,803 pass; zero fail/error/skip | 1,803 pass; zero fail/error/skip | [Unit](../assurance/native-unit-748c120/README.md) |
| Selected PostgreSQL profile v11 | 516 pass; zero fail/error/skip | 516 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-748c120/README.md) |
| Local workflow replay | 117/117 verifiers and fresh `NO_DISCOVERY` | 117/117 verifiers and fresh `NO_DISCOVERY` | [Replay](../assurance/local-replay-748c120/README.md) |
| General mutations | 70/70 planted defects caught | Not repeated | [General mutations](../assurance/mutations-748c120/README.md) |
| PostgreSQL mutations | 79/79 planted defects caught | Not repeated | [PostgreSQL mutations](../assurance/postgres-mutations-748c120/README.md) |

Five same-team packet verifiers passed and 21/21 altered packets were
rejected. The [readiness report](../assurance/readiness-748c120.json) returned
`LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD`, production
`NOT_CERTIFIED`. The [held synthetic demo](../assurance/integrated-demo-748c120/README.md)
was byte identical across Python versions with SHA-256
`e0a0e2c46d8162ad378089399274761433690b441e073232514a3b2490f24fbf`.
Earlier `52f4e25` mutation and unit attempts failed because old exact
mutation anchors became ambiguous after adding domain code; those attempts
are not counted as passing evidence. The repaired mutation lineage and new
detectors were retested at this commit. GitHub was not contacted.

Independent AEGIS Crew/Red Team dispatch, reviewer isolation, protected
holdouts, licensed data, live provider authorization and a distinct signer
remain held. Source custody and domain mission admission still require the
future atomic forecast gate. This evidence is builder-side only.

## Latest local source-byte and replay checkpoint — December 13

At clean source commit `9fb1667137a2ef73ffdf37cd5f80d522c5d82c07`,
tree `7e43ca0fb30275af96a5a40f62eeda3901274a1d`, both synthetic domain
cases in the [held integration demo](../assurance/integrated-demo-9fb1667/README.md)
derive their checksums from exact parsed source bytes. The Python 3.12 and
3.14 packets were byte identical, SHA-256
`8f931c490ff5b4166b30e2a74a997284dd07c0b9b0b881a75eeff6777c72188f`,
and each passed the exact-source same-team verifier. The replay runner's fresh
negative mission has a bounded 60 second cap after a Python 3.14 mission
completed in about 29 seconds alone and one earlier 30 second replay timed out.
The timed-out attempt was retained as a failed local artifact, not counted as
a pass. A separate type-check repair made the readiness tool pass mypy across
all 63 checked source files.

| Source-bound check at `9fb1667` | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full unit profile v10 | 1,773 pass; zero fail/error/skip | 1,773 pass; zero fail/error/skip | [Unit](../assurance/native-unit-9fb1667/README.md) |
| Selected PostgreSQL profile v10 | 503 pass; zero fail/error/skip | 503 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-9fb1667/README.md) |
| Local workflow replay | 117/117 verifiers; fresh `NO_DISCOVERY` | 117/117 verifiers; fresh `NO_DISCOVERY` | [Replay](../assurance/local-replay-9fb1667/README.md) |
| General mutations | 69/69 planted defects caught | Not repeated | [General mutations](../assurance/mutations-9fb1667/README.md) |
| PostgreSQL mutations | 77/77 planted defects caught | Not repeated | [PostgreSQL mutations](../assurance/postgres-mutations-9fb1667/README.md) |

All five local packet verifiers accepted their unaltered packets and rejected
21/21 altered copies. The [retained readiness report](../assurance/readiness-9fb1667.json)
returns `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD`, production
`NOT_CERTIFIED`. The 3.12 installed wheel briefly contained 17 duplicate
`* 2.py` files after refresh; their hashes were recorded in an ignored local
artifact and only those extras were removed before the exact-source checks.
No GitHub operation or independent reviewer dispatch occurred. Domain source
custody, durable owner binding, licensed data, specialist qualification,
protected holdouts and independent signing remain outstanding.

## Held integrated laboratory follow-up — December 13

At clean source commit `d360cc69377368806e51d4827d1945bbffb30f09`,
tree `5a0381f28a383470839d31835180d87e106690ac`, the offline
integration packet joins the prior-only synthetic sports series with the
frozen toy sports-to-advertising target. A local command produced identical
17,980-byte packets on Python 3.12 and 3.14, SHA-256
`1a0106f1e20429333dcd59d77fa834bf03bf50badb83826a005568d88e080876`.
Its verifier accepted each packet at the exact source and rejected a changed
disposition even with a recalculated supplied hash. The retained
[demo packet](../assurance/integrated-demo-d360cc6/README.md) remains
`NO_DISCOVERY`, `UNQUALIFIED_LABORATORY`, `HELD`.

| Source-bound check at `d360cc6` | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full unit profile v10 | 1,746 pass; zero fail/error/skip | 1,746 pass; zero fail/error/skip | [Unit](../assurance/native-unit-d360cc6/README.md) |
| Selected PostgreSQL profile v10 | 503 pass; zero fail/error/skip | 503 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-d360cc6/README.md) |
| Local workflow replay | 117/117 verifiers and synthetic `NO_DISCOVERY` | 117/117 verifiers and synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-d360cc6/README.md) |
| General mutation campaign | 69/69 planted defects caught | Not repeated | [General mutations](../assurance/mutations-d360cc6/README.md) |
| PostgreSQL mutation campaign | 77/77 planted defects caught | Not repeated | [PostgreSQL mutations](../assurance/postgres-mutations-d360cc6/README.md) |

Five same-team evidence packet verifiers passed and 21/21 altered packets
were rejected. The [readiness report](../assurance/readiness-d360cc6.json)
returned `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` and
production `NOT_CERTIFIED`. A read-only same-team review found no concrete
defect in each new slice, but this is not independent AEGIS dispatch. The
domain packet does not yet bind exact sports source bytes to the durable
evidence owner; the [prerequisite](DOMAIN_SOURCE_BINDING_PLAN.md) requires a
new versioned owner format. Hosted CI, protected holdout custody, qualified
specialists, licensed real data, authorized provider use and a distinct
signer remain held. GitHub was not used.

## Follow-up local-only sports receipt and PostgreSQL checkpoint — December 13

At clean source commit `d0cd4036e74d44d61338658f84c26f8d2bc99ded`, tree
`bf258bab735564932345852a132c107d64d845f1`, synthetic sports series
receipts include their bounded input rounds and recalculate declared scores
when parsed. This closes a same-team receipt integrity gap; the caller's
synthetic labels remain unauthenticated. Source-bound unit profile v10 passed
1,725/1,725 on both Python 3.12 and 3.14, with zero failures, errors or
skips. The general planted-defect campaign caught 68/68, including the
new score-replay detector. Local workflow replay passed 117/117 verifiers
at this source pin and returned `PASS_BUILDER_ONLY`.

After duplicate-named files were removed from the disposable installed
packages, selected PostgreSQL profile v10 passed 503/503 on each Python
version at the same clean source pin. The retained
[PostgreSQL packet](../assurance/selected-postgres-d0c/README.md) verifies
both receipts and rejects 4/4 altered packets. Two earlier setup attempts
timed out before the PostgreSQL tests and are not counted as test results.
All of these checks are same-team builder evidence. GitHub hosted CI and
independent assurance remain held; production is `NOT_CERTIFIED`.

## Latest local-only provisional cross-domain experiment checkpoint

At clean source commit `448ccbc4d089370398c508e024650bbee618819e`, tree
`5ff9874106f34739036b57b15c89bee653d34e9b`, a fixed-grid synthetic
offset experiment freezes a target advertising vector after resolving earlier
synthetic sports cases, before target labels are accepted. This is a bounded
two-phase workflow test, not proof of transferable discovery, predictive
skill, advertising lift, or completion of Block 25. Direct plan and receipt
parsing revalidate source/target bindings. Same-team read-only review found
no concrete code defect and corrected one documentation overclaim.

| Source-bound check at `448ccbc` | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full unit profile v10 | 1,723 pass; zero fail/error/skip | 1,723 pass; zero fail/error/skip | [Unit](../assurance/native-unit-448/README.md) |
| Selected PostgreSQL profile v10 | 503 pass; zero fail/error/skip | 503 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-448/README.md) |
| Local workflow replay | 117/117 verifiers and synthetic `NO_DISCOVERY` | 117/117 verifiers and synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-448/README.md) |
| General mutation campaign | 67/67 planted defects caught | Not repeated | [General mutations](../assurance/mutations-448/README.md) |
| PostgreSQL mutation campaign | 77/77 planted defects caught | Not repeated | [PostgreSQL mutations](../assurance/postgres-mutations-448/README.md) |

Five same-team packet verifiers passed and 21/21 altered packets were
rejected. The local readiness checker returned
`LOCAL_BUILDER_EVIDENCE_CONSISTENT`; qualification remains `HELD`, production
remains `NOT_CERTIFIED`. Independent AEGIS Crew/Red Team dispatch, protected
holdout custody, a distinct signer, hosted CI, licensed real data and
authorized live provider execution remain outstanding. GitHub was not used.

## Latest local-only discovery-aid checkpoint

At clean source commit `830b4fd0ab8f8eb7d18827db8cabfc1b4512a646`, tree
`89a181b84c297d34067354923e6e821204b035de`, the laboratory has bounded
observation cross-reference, prior-only synthetic sports series comparison,
and synthetic advertising response calibration. Cross-reference and both
domain receipts remain `HELD`; no novelty, predictive skill, or causal lift
is established. Two read-only same-team reviews found and led to sports
receipt lineage and inventory fixes; a read-only advertising review led to
binding the declared synthetic sample into its receipt.

| Source-bound check at `830b4fd` | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full unit profile v10 | 1,714 pass; zero fail/error/skip | 1,714 pass; zero fail/error/skip | [Unit](../assurance/native-unit-830/README.md) |
| Selected PostgreSQL profile v10 | 503 pass; zero fail/error/skip | 503 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-830/README.md) |
| Local workflow replay | 117/117 verifiers and synthetic `NO_DISCOVERY` | 117/117 verifiers and synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-830/README.md) |
| General mutation campaign | 65/65 planted defects caught | Not repeated | [General mutations](../assurance/mutations-830/README.md) |
| PostgreSQL mutation campaign | 77/77 planted defects caught | Not repeated | [PostgreSQL mutations](../assurance/postgres-mutations-830/README.md) |

All five same-team packet verifiers passed and 21/21 altered-packet controls
were rejected. The local Block 20 readiness checker returned
`LOCAL_BUILDER_EVIDENCE_CONSISTENT` with qualification `HELD` and production
`NOT_CERTIFIED`. These are local builder results. Hosted CI, independent AEGIS
Crew/Red Team dispatch, protected holdout custody, a distinct signer, licensed
real data and authorized live provider execution remain outstanding. No GitHub
action occurred.

## Latest local-only concurrent evidence budget checkpoint

At source commit `c1757dd3b6ce1282da949278f496656f421556e2`, tree
`a868e04d7f9aaee8493c7150a1fd56a6c006af7c`, the transient evidence
ledger serializes raw and derived insertion, observation binding, and
transition or invalidation writes. A same-team adversarial review found a
budget race for concurrent callers at the prior revision. The new two-thread
regression and its lock-bypass mutation detector passed on both Python
versions. The lock is process-local and does not provide distributed
coordination.

| Source-bound check at `c1757dd` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,635 pass; zero fail/error/skip | 1,635 pass; zero fail/error/skip | [Unit](../assurance/native-unit-c17/README.md) |
| Selected PostgreSQL profile v9 | 497 pass; zero fail/error/skip | 497 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-c17/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-c17/README.md) |

The [PostgreSQL mutation packet](../assurance/postgres-mutations-c17/README.md)
at the same source pin caught 74/74 planted faults. The
[general mutation packet](../assurance/mutations-c17/README.md) caught 54/54,
including the raw-write lock bypass. All five packet verifiers passed and
21/21 altered-packet controls were rejected. These are offline builder results.
Hosted CI, independent AEGIS Crew/Red Team dispatch, protected holdout
custody, authorized real data/provider execution and a distinct signer remain
HELD. Production is **NOT_CERTIFIED**. No GitHub action occurred.

At retained packet commit `c3d549f5def6f1e32d16f76c28baa15e58aa5a03`,
tree `8f424dc142582661a4de406d9b44262016f04397`, a bounded
[two-interpreter public synthetic source smoke](../assurance/source-soak-c3d-smoke/README.md)
completed two cycles and 48 resolved cases per Python version after the
lock change. The offline source auditor reported `CONSISTENT` for each
unsigned run. The packet verifier passed and 2/2 altered packets were
rejected. This is local workflow evidence, not independent assurance or
predictive skill.

At local commit `82087c5b4a5e098c65fb7f868196edc25916c095`, tree
`c656dc837a9461f2262fcf7feae2f487dc4c2a3a`, a bounded
[Python 3.12 source endurance packet](../assurance/source-soak-820-endurance/README.md)
retains 20 alternating public synthetic cycles and 480 resolved cases on
one owned PostgreSQL server. The run completed with `cycle_limit`, normal
server stop and unchanged source. The offline auditor reported `CONSISTENT`;
the packet verifier passed and 3/3 altered packets were rejected. This
does not exercise licensed data, a live provider or independent holdouts.

At local commit `42d6a0025faf21541c67eef5bf21efff1a8bfdd3`, tree
`625202004a2393443a8e0dc5c84bb013857bc8a6`, the matching
[Python 3.14 source endurance packet](../assurance/source-soak-42d-endurance-314/README.md)
retains 20 alternating public synthetic cycles and 480 resolved cases.
It completed with normal server stop and unchanged source; the offline
auditor reported `CONSISTENT`, and 3/3 altered packets were rejected.
These two endurance packets have different documentation producer pins;
neither is independent assurance or proof of real-world discovery.

## Earlier local-only retained-evidence budget checkpoint

At source commit `919ec39cdec914e72782f76aca3e1f310e925827`, tree
`156ec9403fdf920b6e8bc7dbb2681d0fa0c430ca`, the transient evidence
ledger limits retained records, distinct tenant/source bytes and span quote
bytes, including quotes in observation binding receipts. Rejected operations
leave existing records and bindings intact. Focused and adjacent tests passed
129/129 on each Python version. A same-team read-only review found no
material bypass or partial update. These limits do not bound exact Python
process memory, temporary parser allocations or CPU.

| Source-bound check at `919ec39` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,634 pass; zero fail/error/skip | 1,634 pass; zero fail/error/skip | [Unit](../assurance/native-unit-919/README.md) |
| Selected PostgreSQL profile v9 | 497 pass; zero fail/error/skip | 497 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-919/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-919/README.md) |

The [PostgreSQL mutation packet](../assurance/postgres-mutations-919/README.md)
at the same source pin caught 74/74 planted faults. The
[general mutation packet](../assurance/mutations-919/README.md) caught 53/53
with native permissions, including four new evidence budget guards. All five
packet verifiers passed and 21/21 altered-packet controls were rejected.
These are offline builder results. Hosted CI, independent AEGIS Crew/Red Team
dispatch, protected holdout custody, authorized real data/provider execution
and a distinct signer remain HELD. Production is **NOT_CERTIFIED**. No GitHub
action occurred.

At retained packet commit `4ce86fbe9055c1c70438c6b4b76ef1deda50b898`,
tree `07445d67eb86603aa310c1ea67b88ac2417252a4`, a bounded
[two-interpreter public synthetic source smoke](../assurance/source-soak-4ce-smoke/README.md)
completed two cycles and 48 resolved cases per Python version. The offline
source auditor reported `CONSISTENT` for each unsigned run; the packet
verifier passed and 2/2 altered packets were rejected. It establishes local
workflow consistency only, not independent assurance or predictive skill.

## Earlier local-only evidence and forecast expression checkpoint

At source commit `f4efc733bd4891580c579eabc617704616c98d6e`, tree
`c229de007f5350c8528e38bb53d10f570b55362e`, the PostgreSQL evidence
journal and forecast book reject oversized stored catalog expressions before
rendering defaults, CHECKs, index expressions and predicates. Each component
has four focused regressions covering fail-closed reopen and preservation of
existing rows. Same-team read-only reviews found no material defect. Stored
expression size does not strictly bound deparse CPU or output expansion.

| Source-bound check at `f4efc73` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,611 pass; zero fail/error/skip | 1,611 pass; zero fail/error/skip | [Unit](../assurance/native-unit-f4e/README.md) |
| Selected PostgreSQL profile v9 | 497 pass; zero fail/error/skip | 497 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-f4e/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-f4e/README.md) |

The [PostgreSQL mutation packet](../assurance/postgres-mutations-f4e/README.md)
at the same source pin caught 74/74 planted faults. The
[general mutation packet](../assurance/mutations-f4e/README.md) caught 49/49
with native permissions. All five packet verifiers passed and 17/17
altered-packet controls were rejected. These are offline builder results. Hosted CI,
independent AEGIS Crew/Red Team dispatch, protected holdout custody,
authorized real data/provider execution and a distinct signer remain HELD.
Production is **NOT_CERTIFIED**. No GitHub action occurred.

## Earlier local-only ledger expression and mutation checkpoint

At source commit `ab797623d680d1134d07f8ba3b710a6691002c89`, tree
`36df518fe0b9deefcee9481a83905ef214f7df04`, the PostgreSQL mission
ledger checks stored expression size before rendering defaults, CHECKs,
index expressions and predicates on reopen. Four oversized-expression
regressions passed in the focused 89/89 ledger suite on both Python
versions and preserved stored rows after rejection. A same-team read-only
review found no material issue. Stored size does not strictly bound
deparse CPU time or expansion.

| Source-bound check at `ab79762` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,611 pass; zero fail/error/skip | 1,611 pass; zero fail/error/skip | [Unit](../assurance/native-unit-ab7/README.md) |
| Selected PostgreSQL profile v9 | 489 pass; zero fail/error/skip | 489 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-ab7/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-ab7/README.md) |

The [PostgreSQL mutation packet](../assurance/postgres-mutations-ab7/README.md)
at the same pin caught 74/74 planted faults. The [general mutation packet](../assurance/mutations-ab7/README.md)
caught 49/49 with native permissions, including two new SQLite schema
guards. Its first default-sandbox attempt killed 47 and left two native
process controls INCONCLUSIVE; that report is retained. All five packet
verifiers passed and 17/17 altered-packet controls were rejected. These
are same-team offline builder results. Hosted CI, independent AEGIS
Crew/Red Team dispatch, protected holdout custody, authorized real
data/provider execution and a distinct signer remain HELD. Production
is **NOT_CERTIFIED**. No GitHub action occurred.

## Earlier local-only SQLite ledger checkpoint

At source commit `a82cc608aff16da57d837875bf07c889e261d38f`, tree
`13208afeabcf1bb51d1a9a1fef054196c9419ed3`, the offline SQLite
mission ledger rejects partial or counterfeit preexisting tables and
relevant schema drift inside one transaction without repairing stored
rows. Focused unit tests passed 64/64 on each Python version. A valid
prior DDL indentation remains accepted, with its own regression. Two
same-team read-only reviews found no material issue; schema parsing
precedes bounded checks and a same-user owner can alter the file later.

| Source-bound check at `a82cc60` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,609 pass; zero fail/error/skip | 1,609 pass; zero fail/error/skip | [Unit](../assurance/native-unit-a82/README.md) |
| Selected PostgreSQL profile v9 | 485 pass; zero fail/error/skip | 485 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-a82/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-a82/README.md) |

All three packet verifiers passed and 11/11 altered-packet controls were
rejected. These are same-team offline builder observations. The latest local
PostgreSQL mutation campaign remains the 74/74 packet at `d409806`;
it predates this SQLite-only source change and does not calibrate the
new SQLite guard. Hosted CI, independent AEGIS Crew/Red Team dispatch,
protected holdout custody, authorized real data/provider execution and a
distinct signer remain HELD. Production is **NOT_CERTIFIED**. No GitHub
action occurred.

## Earlier local-only marker and queue checkpoint

At source commit `616b763d9eb33fc025e90aa73debd0e3dc54d762`, tree
`5bd4d548acc002e90f8f6994b7453b107b2e4e53`, the shared schema
marker validates actual schema ownership and bounded canonical table shape
before its row is trusted. The queue limits catalog rows before expression
rendering and compares its complete canonical table shape. Focused owned
PostgreSQL suites passed 85/85 ledger tests and 37/37 queue tests on both
Python versions. Separate same-team read-only reviews found no material
issue. Both checks are startup-only and the queue's canonical count is
verified against the owned PostgreSQL version, not every server version.

| Source-bound check at `616b763` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,600 pass; zero fail/error/skip | 1,600 pass on rerun; first run had one timeout | [Unit](../assurance/native-unit-616/README.md) |
| Selected PostgreSQL profile v9 | 485 pass; zero fail/error/skip | 485 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-616/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-616/README.md) |

The first Python 3.14 unit run timed out once in a test-only compiled SysV
guard process. The isolated test and one full source-bound rerun passed
without changing the test threshold. The failed receipt remains part of
the retained evidence; its cause is not proven. All three successful
packets verified and 12/12 altered-packet controls were rejected. The
first 74-case mutation campaign at `616b763` killed 73/74; the surviving
historical marker-row mutation used a malformed table rejected by the
new shape guard. At corrected clean pin `d409806015ecb7da7f2b18678528905c48c6a19f`,
tree `d16d4c306f83ce6582972e2400cec5378865eee1`, the owned PostgreSQL
campaign killed 74/74 planted faults with unchanged source and normal
server shutdown. Its [packet](../assurance/postgres-mutations-d40/README.md)
verified and rejected 3/3 altered packets. Same-team offline builder
evidence only; hosted CI, independent AEGIS Crew/Red Team dispatch,
protected holdout custody, authorized real data/provider execution and a
distinct signer remain HELD. Production is **NOT_CERTIFIED**. No GitHub
action occurred.

## Earlier local-only mission-ledger and admission-store checkpoint

At runtime source commit `4df18a7747d1474966502eec5daba62ec19d926f`,
tree `7f879ab4736eebfd968a76d6cf90c4db7b5f8bc3`, the mission ledger's
three relations reject partial, counterfeit or drifted installations under
the owned advisory lock. The durable admission store also bounds catalog
reads and checks grants, defaults and forced RLS before accepting an
existing relation. Focused owned PostgreSQL suites passed 69/69 for the
ledger and 35/35 for admission on each Python version. Separate same-team
read-only reviews found no material issue. These checks occur at startup;
a database owner can alter objects later.

| Source-bound check at `4df18a7` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile v8 | 1,598 pass; zero fail/error/skip | 1,598 pass; zero fail/error/skip | [Unit](../assurance/native-unit-4df/README.md) |
| Selected PostgreSQL profile v8 | 432 pass; zero fail/error/skip | 432 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-4df/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-4df/README.md) |

All three packet verifiers passed and 11/11 altered-packet controls were
rejected. A first 67-case mutation run at `4df18a7` killed 66 and left one
historical admission-index case INCONCLUSIVE because its calibration target
became stale after template hardening. At corrected clean pin
`71ff5b5fcc2c92cd59662f96c3d0d38ee1e6d072`, tree
`f0693354909271ac72dd7f1691beef00e6a2df10`, the owned PostgreSQL
campaign killed 67/67 planted faults with unchanged source and normal
server shutdown. Its [mutation packet](../assurance/postgres-mutations-71f/README.md)
verified and rejected 3/3 altered packets. These are same-team offline
builder results. Hosted CI, independent AEGIS Crew/Red Team dispatch,
protected holdout custody, authorized real data/provider execution and a
distinct signer remain HELD. Production is **NOT_CERTIFIED**. No GitHub
action occurred.

## Earlier local-only forecast mutation and verification checkpoint

The forecast-table mutation catalog was expanded at `1984a01` to 63
planted defects. The full owned PostgreSQL campaign killed 63/63 at that
clean pin, with unchanged source and normal server shutdown; its packet
verifier passed and rejected 3/3 altered packets. The corrected catalog
unit tests pin the prior 59-entry prefix and the four new forecast guards.

| Source-bound check at `6a7496d` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,597 pass; zero fail/error/skip | 1,597 pass; zero fail/error/skip | [Unit](../assurance/native-unit-6a7/README.md) |
| Selected PostgreSQL profile v7 | 356 pass; zero fail/error/skip | 356 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-6a7/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-6a7/README.md) |

All three packet verifiers passed and 11/11 altered-packet controls were
rejected. These are same-team offline builder observations, not independent
AEGIS assurance. Hosted CI, qualified Crew/Red Team dispatch, protected
holdout custody, authorized real data/provider work and a distinct signer
remain HELD. Production is **NOT_CERTIFIED**. No GitHub access occurred.

## Earlier local-only forecast-storage schema checkpoint

Runtime source commit `cbf0b44` makes the owned PostgreSQL `forecast_books`
relation fail closed on preexisting counterfeit or drifted schema. Under
its existing advisory lock, a bounded catalog snapshot is compared with
a canonical temporary table. Owner, persistence, RLS, rules, triggers,
table and column grants, inheritance, columns/defaults, checks, primary
key and index shape are covered without dropping or repairing stored rows.
The database owner can still alter the table after initialization. The
focused owned PostgreSQL suite passed 51/51 on both Python versions,
including row preservation and excessive metadata cases.

The first full unit run at `cbf0b44` had 1,591 passes and four failures:
existing mutation-catalog tests still expected 55 entries after the prior
four evidence guards brought the catalog to 59. The tests now pin the
59-entry roster and the four new detector names; 21 mutation-runner tests
passed on each interpreter. The failed report remains locally at
`artifacts/native-unit-cbf-312`.

| Source-bound check at corrected pin `1dcf11c` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,596 pass; zero fail/error/skip | 1,596 pass; zero fail/error/skip | [Unit](../assurance/native-unit-1dc/README.md) |
| Selected PostgreSQL profile v7 | 356 pass; zero fail/error/skip | 356 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-1dc/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-1dc/README.md) |

All three packet verifiers passed and 11/11 altered-packet controls were
rejected. At `610adc4`, tree
`72c90fe8e5f09ac5a52f2e2eeea04d96c7ad389c`, the queued public
synthetic command completed both controls on Python 3.12 and 3.14;
all four cross-interpreter audits returned `CONSISTENT`. The
[queued packet](../assurance/queued-source-cli-610/README.md) verified
both raw streams and rejected three rehashed queue faults plus changed
auditor, oversized receipt and import-shadow controls. The clean-pin
[PostgreSQL mutation packet](../assurance/postgres-mutations-198/README.md)
at `1984a01` caught 63/63 planted faults, including four new forecast
table guards; its verifier passed and 3/3 altered packets were rejected.
The source stayed unchanged and the owned server shut down normally.
These are same-team offline builder results. Hosted CI,
independent AEGIS Crew/Red Team dispatch, protected holdout custody,
authorized real data/provider work and a distinct signer remain HELD.
Production is **NOT_CERTIFIED**. No GitHub action occurred.

## Earlier local-only evidence-storage schema checkpoint

Runtime source commit `1f99cb83ccdeac150a2b430e6a9dae0ea0d5cc28`, tree
`9c126bf7e566c1f49f012a799c8cd0b62f3a5a55`, makes the owned
PostgreSQL evidence journal and heads reject preexisting counterfeit or
drifted relations at initialization. Under the existing advisory schema
lock, both tables are compared with bounded canonical temporary templates.
Owner, persistence, RLS, rules, triggers, table and column grants,
inheritance, columns, checks, primary keys and indexes are checked without
dropping or repairing data. A later change by the database owner remains
outside this initialization check. Focused evidence PostgreSQL tests passed
45/45 on both Python versions, including row preservation on rejection.

The first full unit run at this source found two clock-test stub failures:
1,593 pass, two fail, zero errors/skips. The unit-only clock fixture was
updated to model the new catalog response while retaining its clock
assertions; real schema checks remain covered by owned PostgreSQL tests.
The failed report remains at `artifacts/native-unit-1f99-312` locally.

| Source-bound check at corrected pin `1144498` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,595 pass; zero fail/error/skip | 1,595 pass; zero fail/error/skip | [Unit](../assurance/native-unit-114/README.md) |
| Selected PostgreSQL profile v7 | 339 pass; zero fail/error/skip | 339 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-114/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-114/README.md) |

The three packet verifiers passed and 11/11 altered-packet controls were
rejected. The clean-pin [owned PostgreSQL mutation packet](../assurance/postgres-mutations-a096/README.md)
at `a096338` caught 59/59 planted defects, including four new evidence
table validation faults. Its verifier passed and 3/3 altered packets were
rejected; the source remained unchanged and the owned server shut down
normally. After that campaign, the queued public synthetic command completed
both controls on Python 3.12 and 3.14 at `fca1aeb`, tree
`400b807c256993802c3918ec957f040fdca3b32e`; all four
producer/auditor interpreter pairings returned `CONSISTENT`. The
[queued command packet](../assurance/queued-source-cli-fca/README.md)
retains both streams and lifecycle receipts. Its verifier passed, and
three rehashed queue faults plus auditor-byte, oversized-receipt and
import-shadow controls were rejected. No GitHub access or push occurred. These are
same-team builder records. Independent AEGIS Crew/Red Team dispatch,
protected holdout custody, authorized real data/provider work, hosted CI
and an independent signer remain HELD. Production is **NOT_CERTIFIED**.

## Earlier local-only queued command checkpoint

Source commit `105f29a7d6dbce29517a82cc35056afb75e84229`, tree
`b723f1575946ac81fe530f6c457634e7980430c7`, adds an explicit
`--dispatch-mode queued` to the finite public synthetic source laboratory.
It composes the existing one-attempt preparation and completion dispatchers
with the owned PostgreSQL queue. The queue retains no outcome labels or
request-binding key. Its same-server readback acknowledgements are exported
and checked by the offline auditor against the durable seven-event mission
record. A reviewer found and the builder fixed a silent direct fallback for
an invalid internal mode. Cross-version auditing then exposed a local
runtime-identity digest error; the auditor now checks the recorded digest
against the producer source pin instead of recomputing it as the auditor.

Both Python 3.12 and 3.14 queued commands completed two synthetic controls,
and all four producer/auditor interpreter pairings returned `CONSISTENT`.
The direct-mode Python 3.12 command and audit also passed. The
[queued command packet](../assurance/queued-source-cli-105/README.md) retains
the canonical cycle streams, summaries, heartbeat metadata and owned-server
lifecycle receipts. Its verifier passed, and three rehashed queue-receipt
tamper controls were rejected at the semantic cycle check. The packet
verifier now binds all 53 local tool and runtime Python files to the
producer Git pin before running the auditor; an altered auditor file was
rejected. An extra import-shadow Python file was also rejected. Its manifest
and raw reads now enforce fixed size limits and
regular-file identity; an oversized receipt was rejected. These receipts
are unsigned same-team builder evidence; an opaque HMAC tag cannot be
independently authenticated without its intentionally unexported key.

| Source-bound check at `105f29a` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,595 pass; zero fail/error/skip | 1,595 pass; zero fail/error/skip | [Unit](../assurance/native-unit-105/README.md) |
| Selected PostgreSQL profile v7 | 316 pass; zero fail/error/skip | 316 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-105/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-105/README.md) |

The three source-bound packet verifiers passed and 11/11 altered-packet
controls were rejected. The most recent owned PostgreSQL mutation campaign
remains 55/55 at the earlier runtime source `e4dc3eb`; this command-only
change is not covered by that mutation catalog. No GitHub access or push
occurred. Hosted CI, independently controlled AEGIS Crew and Red Team
dispatch, protected holdouts, authorized real data/provider work, and an
independent certification signer remain HELD. Production is
**NOT_CERTIFIED**.

## Earlier local-only queue schema integrity checkpoint

Runtime source commit `e4dc3eba4bfe61e52b935a90ea78fc7cd9298514`,
tree `9049f3c9d90d1286ff77a123164bd68f71cc775a`, makes `JobQueue`
validate an existing owned `jobs` relation under its initialization lock.
It compares a bounded catalog snapshot with a canonical temporary table,
including columns, defaults, primary key, checks and indexes, and rejects
views, triggers, RLS and table or column grants. Counterfeit or drifted
relations fail closed without dropping or repairing data. The database owner
can still change the relation later; this is an initialization check in the
owned laboratory, not continuous database attestation. Focused queue
contract and PostgreSQL tests passed 49/49 on each Python version, including
many-column, many-check and column-grant cases.

The clean-pin [PostgreSQL mutation packet](../assurance/postgres-mutations-e4d/README.md)
at `e4dc3eb` caught 55/55 planted defects, with unchanged source and
normal owned-server shutdown. Its verifier passed and 3/3 altered-packet
controls were rejected. The catalog tests passed 20/20 on each Python
version. These mutations include reconciliation false-consistency faults;
they do not prove every possible queue schema attack is covered.

| Source-bound same-team check at evidence pin `06ccdbd` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,585 pass; zero fail/error/skip | 1,585 pass; zero fail/error/skip | [Unit](../assurance/native-unit-06cc/README.md) |
| Selected PostgreSQL profile v7 | 316 pass; zero fail/error/skip | 316 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-06cc/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-06cc/README.md) |

The three source-bound verifiers passed and 11/11 altered-packet controls
were rejected. All records are same-team offline builder evidence. No GitHub
access or push occurred. Hosted CI, independently controlled AEGIS Crew and
Red Team dispatch, protected holdouts, authorized real data/provider work,
and an independent certification signer remain HELD. Production is
**NOT_CERTIFIED**.

## Earlier local-only reconciliation checkpoint

Runtime source commit `7ea820798cb23de70c51c176ae59fe4cfc321366`,
tree `f63f021bf9efac2e14717a0d4480d03dd2ef5859`, adds closed,
read-only snapshots for ambiguous one-attempt preparation and completion.
The caller supplies the expected request, OBSERVE authority and, for
completion, the external HMAC key. The report compares a queue snapshot
with the original durable source record and returns no outcomes, key or
lease token. Missing or conflicting evidence requires an operator;
`OBSERVED_CONSISTENT` is two non-atomic observations and always retains
`certification: HELD`. It does not authorize retry, compensation or release.

The clean-pin [owned PostgreSQL mutation packet](../assurance/postgres-mutations-7ea/README.md)
at `7ea8207` caught 53/53 planted defects, including the two queue
inspection faults, with unchanged source and normal owned-server shutdown.
Its verifier passed and 3/3 altered-packet controls were rejected.

| Source-bound same-team check at evidence pin `3e19405` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,584 pass; zero fail/error/skip | 1,584 pass; zero fail/error/skip | [Unit](../assurance/native-unit-3e1/README.md) |
| Selected PostgreSQL profile v7 | 316 pass; zero fail/error/skip | 316 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-3e1/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-3e1/README.md) |

All three source-bound packet verifiers passed and 11/11 altered-packet
controls were rejected. This is same-team offline builder evidence. No
GitHub access or push occurred. Protected real-data holdout custody,
authorized live provider calls, hosted CI, qualified independent AEGIS Crew
and Red Team dispatch, and a distinct certification signer remain HELD.
Production is **NOT_CERTIFIED**.

## Earlier local-only queue inspection and composed workflow checkpoint

Runtime source commit `347a4d890b15e263df381642e7bda404dfb60fae`,
tree `c4bbd21268be77d0b585516c97b19c454a511f65`, adds a trusted
read-only `JobQueue.inspect()` snapshot and one real PostgreSQL test that
composes queued preparation with separately supplied synthetic outcomes and
queued completion. The snapshot masks oversized stored values before client
transfer and validates status and attempt invariants. It has no recovery,
retry or write effect; concurrent changes and cross-ledger consistency still
require operator review. `JobQueue` construction may initialize its table.
The composed test records three durable preparation events, seven terminal
events, two confirmed queue acknowledgements, and no outcome labels in the
completion queue payload. This is an offline fixture, not a real data run.

| Source-bound same-team check at `347a4d8` | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Full unit profile | 1,582 pass; zero fail/error/skip | 1,582 pass; zero fail/error/skip | [Unit](../assurance/native-unit-347/README.md) |
| Selected PostgreSQL profile v6 | 310 pass; zero fail/error/skip | 310 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-347/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-347/README.md) |

All three packet verifiers passed and 11/11 altered-packet controls were
rejected. The 51/51 owned PostgreSQL mutation campaign at the earlier
`b29cf0c` pin does not calibrate the new inspection API. These are same-team
builder records. No GitHub access or push occurred. Independent AEGIS and
Red Team dispatch, protected holdout custody, hosted CI, authorized live
provider and licensed data, and a distinct signer remain HELD. Production
is **NOT_CERTIFIED**.

## Earlier local-only completion dispatcher checkpoint

Runtime source commit `64cfcf621cd80a230c936bf526d9a370c1ed64dd`,
tree `622aed889e763f4380a2b923da60043416e65dd9`, adds a
one-attempt synthetic completion dispatcher. Its trusted caller retains the
outcomes and a secret request-binding key outside the queue. The dispatcher
checks four scoped grants and durable FROZEN preparation before claiming the
specific completion job. It compares the completed seven-event packet with
the reopened durable history before exact queue acknowledgement. An
independent same-team read-only review found that the earlier mission-wide
claim could charge an unrelated queued job. An atomic `job_id` filter now
protects both preparation and completion dispatch; the new PostgreSQL
regression test reproduces that case.

| Source-bound same-team check at `64cfcf6` | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full unit profile | 1,581 pass; zero fail/error/skip | 1,581 pass; zero fail/error/skip | [Unit](../assurance/native-unit-64c/README.md) |
| Selected PostgreSQL profile v5 | 308 pass; zero fail/error/skip | 308 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-64c/README.md) |
| Local workflow replay | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-64c/README.md) |

The packet verifiers accepted the raw receipts and rejected 11/11 altered
packet controls. A preceding unit run without the verified macOS 15.4 SDK
failed 31 native shared-memory cases while 1,550 cases passed; it remains
failed evidence in local artifacts. The corrected SDK run passed. The
[owned PostgreSQL mutation packet](../assurance/postgres-mutations-b29/README.md)
at clean commit `b29cf0c478fa8fa709fb421ebe4d88651aaaa000`, tree
`e56d185674bc0f9b4db1f23b8ddefab9dd18decc`, caught 51/51 planted
defects, including four new queue and completion dispatcher faults. Its
verifier accepted the raw receipts and rejected 3/3 altered controls. The
47/47 core mutation packet predates this dispatcher. Independent hostile
review remains open. Outcome
custody, real licensed data, provider authorization, hosted CI, qualified
AEGIS Crew and Red Team dispatch, independent signing, and certification
remain HELD. No GitHub access or push occurred. Production remains
**NOT_CERTIFIED**.

## Earlier local-only preparation dispatcher checkpoint

The runtime source commit `9baffe9a13826059300451c71044a18ef4f7061d`
(tree `153bae1d0aef05f13e1bc39530f5fd5b73e1ab79`) adds a bounded,
one-attempt PostgreSQL preparation dispatcher. It binds a trusted expected
request to a digest-only queue payload, checks authorization before claim,
checks the durable frozen preparation receipt, and requires an exact queue
acknowledgement. A failed or uncertain acknowledgement requires manual
reconciliation; it does not trigger an automatic retry. The earlier queue
change bounds payload traversal and encoding before PostgreSQL insertion.
These are offline laboratory components, not live provider execution.

| Local builder evidence | Python 3.12 | Python 3.14 | Packet |
| --- | --- | --- | --- |
| Source-bound full unit at `9baffe9` | 1,576 pass; zero fail/error/skip | 1,576 pass; zero fail/error/skip | [Unit](../assurance/native-unit-9ba/README.md) |
| Selected PostgreSQL profile v4 at `1d1b659` | 300 pass; zero fail/error/skip | 300 pass; zero fail/error/skip | [PostgreSQL](../assurance/selected-postgres-1d1/README.md) |
| Retained workflow replay at `35fa05a` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | 101/101 verifiers and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-35f/README.md) |
| Clean-pin core mutation at `d2f02f1` | 47/47 killed, original 13/13 | Not run | [Core mutations](../assurance/mutations-d2f/README.md) |
| Owned PostgreSQL mutation at `d086cb5` | 47/47 killed | Not run | [PostgreSQL mutations](../assurance/postgres-mutations-d086/README.md) |

The mutation packets bind the source trees, detector blobs, process receipts,
and raw artifact hashes. Their verifiers passed and six altered-packet
controls were rejected. An earlier PostgreSQL mutation attempt killed 46/47
and classified the preclaim authorization detector as **INCONCLUSIVE** because
its wrong-exception path escaped the test. The detector was corrected at
`d086cb5`, and only the later clean-pin 47/47 run is counted as a pass.
The failed attempt remains in local artifacts. All records are same-team
builder evidence. Hosted CI, independent AEGIS Crew and Red Team dispatch,
reviewer isolation and signing, licensed real-data holdouts, and live provider
authorization remain HELD. Production remains **NOT_CERTIFIED**. The founder's
GitHub pause remains in effect; no commit in this checkpoint was pushed.

**Builder verification advanced; Fortress MVP remains HELD / NOT_CERTIFIED.**

The implementation branch `codex/genesis-implementation` is pushed at
`253f3bf0dd6c821fe235f261e841aa12bdeb7fc4`, tree
`b968a174d50ee0e840b8fd74e30d94ebb0a36f4b`. The two newest source
commits fail closed for faulty clocks in policy, evaluation and queue code,
and repair historical source-audit and mutation checks that had failed at the
new source revision. The initial full unit run found those four failures; they
were fixed and rerun at the exact committed revision. No failing result is
counted as a pass.

| Builder check at `253f3bf` | Python 3.12 | Python 3.14 | Record |
| --- | --- | --- | --- |
| Full source-bound unit profile | 1,516 pass; 0 fail/error/skip | 1,516 pass; 0 fail/error/skip | [Retained packet](../assurance/native-unit-253/README.md) |
| Selected PostgreSQL profile | 288 pass; 0 fail/error/skip | 288 pass; 0 fail/error/skip | [Retained packet](../assurance/selected-postgres-253/README.md) |
| Local workflow replay | 101/101 verifiers plus synthetic negative | 101/101 verifiers plus synthetic negative | [Retained packet](../assurance/local-replay-253/README.md) |
| Clean-pin mutation run | 43/43 killed | Not run | [Retained packet](../assurance/mutations-253/README.md) |

At the later local evidence commit `efe7f05d2e2fd63f79cd30ff0e969db61ebcc823`
(tree `55ca8285618fe51cffcf9dd64c59eba56acd8c24`), the owned PostgreSQL
mutation lane returned `PASSED`: 44/44 mutants killed, clean baselines, source
unchanged and normal server shutdown. Its [retained packet](../assurance/current-postgres-mutations-efe7/README.md)
binds the report and process artifacts. This does not replace independent
hostile examination.

The unit, PostgreSQL and replay packets retain raw receipts, source and
installed-wheel identities, exact counts and SHA-256 inventories. The unit
and PostgreSQL packets each have three tamper controls; replay has five.
The PostgreSQL runs used a clean disposable clone of the same commit and tree
after the original checkout's installed-wheel preflight timed out. A first
clone run failed at setup because verified PostgreSQL binaries had not yet
been copied into it; that failure is retained in local artifacts and is not
test success. The successful clone runs each executed 288 tests. The replay
had to run in the original checkout because a retained historical reviewer
proof binds an absolute checkout path. Duplicate ` 2.py` files found in its
ignored virtual environments were removed before the passing replay runs.
The actor creating those duplicates remains unknown; installed-wheel identity
checks must stay enabled.

All runs and packets in this checkpoint are implementation-team evidence.
Hosted GitHub Actions execution, independently controlled reviewer isolation,
qualified AEGIS Crew and Red Team dispatch, a distinct signer, and licensed
real-data holdout evidence remain open. No paid provider call, main merge,
production deployment or certification occurred.

## Later local-only work

The founder paused all GitHub access until explicitly resumed. The following
commits and packets were created **locally only**:

- `0ad7d1ff3a7a18c44d1f9968eedbbce3c7b046d8`, tree
  `e126ed840992f11e39a47e645148cef01af30efe`: PostgreSQL root and alias
  owner markers now use checked, bounded file-descriptor reads. FIFO,
  oversized, hard-linked and wrongly permissioned marker tests were added.
  The exact-source [unit packet](../assurance/native-unit-0ad/README.md)
  records 1,523/1,523 passed on each of Python 3.12 and 3.14; the
  [PostgreSQL packet](../assurance/selected-postgres-0ad/README.md) records
  288/288 passed on each; the [replay packet](../assurance/local-replay-0ad/README.md)
  records 101/101 verifiers and a synthetic negative mission on each.
- The [bounded source soak](../assurance/source-soak-0ad-19/README.md) at that
  same source pin completed 19 alternating positive and negative cycles,
  456 resolved cases, with the source unchanged and server stopped. Its
  480-second ceiling ended before cycle 20. The first auditor attempt rejected
  the bundle because it required a stale 28-module count; it is not counted
  as an audit pass.
- `5d88b50a1a030e6a237a3a1652dcf1a260767c31`: source gate and importer
  clock denials no longer display caller-controlled exception text in standard
  tracebacks. The focused suite passed 70 tests; a read-only same-team review
  found no material regression.
- `9a75812f5082c22856ac5174c27528efac76bdc6`: the source auditor now
  derives the complete runtime inventory from pinned Git blobs and requires
  exact equality with the installed noneditable wheel. Its 44 focused tests
  passed, including historical and 29-module current cases. It subsequently
  reported the 19-cycle bundle `CONSISTENT`; this is offline consistency of
  unsigned records, not independent assurance.

No local-only commit in this section has been pushed. The independent gates
above remain held.

## Combined local revision verification

The later clean local revision `9e2b71acab440849ead42e49ec0856fce84c6b17`,
tree `695b84587715db8e89002a9fe001926a69724d85`, combines the marker,
clock and auditor repairs. Its source-bound, noneditable-wheel builder checks
completed as follows:

| Check | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full unit profile | 1,531 passed; 0 failures/errors/skips | 1,531 passed; 0 failures/errors/skips | [Unit](../assurance/native-unit-9e2/README.md) |
| Selected PostgreSQL profile | 288 passed; 0 failures/errors/skips | 288 passed; 0 failures/errors/skips | [PostgreSQL](../assurance/selected-postgres-9e2/README.md) |
| Local retained workflow replay | 101/101 verifiers and synthetic negative | 101/101 verifiers and synthetic negative | [Replay](../assurance/local-replay-9e2/README.md) |
| Core mutation calibration | 43/43 killed, including original 13/13 | Not run | [Core mutations](../assurance/mutations-9e2/README.md) |
| Owned PostgreSQL mutation calibration | 44/44 killed | Not run | [PostgreSQL mutations](../assurance/current-postgres-mutations-9e2/README.md) |

The packet verifiers and altered-packet controls passed locally. These are
same-team builder records. Hosted CI, qualified independent AEGIS and Red Team
dispatch, protected reviewer custody and signed certification remain held.
GitHub has not been accessed since the founder paused it.

## Bounded queue recovery, local only

The first recovery-snapshot change at `580d553` capped expired targets and
masked oversized payload and result text. A second review found that stored
job IDs and error codes could still be oversized and enter the temporary
snapshot. Commit `807e1f6` corrected that residual gap and added tests that
inspect the actual temporary snapshot and unchanged job state. Commit
`06c1a6ab8da45f8e6755e5c2cdebe15e858c623c`, tree
`17ac5d5a4de96ca2f738125d7379af9389526dcb`, documents the 128-target
laboratory cap. The final focused owned-PostgreSQL queue suite passed 15/15
on both Python versions. Larger backlogs fail closed and require operator
resolution; no partial recovery occurs.

The final source-bound builder records at `06c1a6a` are:

| Check | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full unit profile | 1,531 passed; 0 failures/errors/skips | 1,531 passed; 0 failures/errors/skips | [Unit](../assurance/native-unit-06c/README.md) |
| Selected PostgreSQL profile | 288 passed; 0 failures/errors/skips | 288 passed; 0 failures/errors/skips | [PostgreSQL](../assurance/selected-postgres-06c/README.md) |
| Local retained workflow replay | 101/101 verifiers and synthetic negative | 101/101 verifiers and synthetic negative | [Replay](../assurance/local-replay-06c/README.md) |
| Core mutation calibration | 43/43 killed | Not run | [Core mutations](../assurance/mutations-06c/README.md) |
| Owned PostgreSQL mutation calibration | 44/44 killed | Not run | [PostgreSQL mutations](../assurance/current-postgres-mutations-06c/README.md) |

The packets and their altered-packet controls passed locally. The selected
PostgreSQL profile does not include `test_queue.py`; the separate 15-test
owned-PostgreSQL run covers the new recovery behavior. The campaign still
does not establish database disk quota, independent hostile qualification,
hosted CI or production certification. The founder's GitHub pause remains in
force; all commits in this section are local only.

## Evidence and budget integrity follow-up, local only

The source revision `e8c238e3ad37c50a103fc78c2651df2187c1d64f`, tree
`c8d87024f4ac952d4aa7b872f0725ed45fb8db22`, adds two bounded repairs.
Evidence invalidation validates the complete descendant closure and planned
replacements before mutating records; a poisoned cross-tenant descendant now
leaves the ledger unchanged. The synthetic mission-budget SQLite laboratory
requires an owned, single-link regular file with mode `0600` and initializes
new files under a restrictive mask. These changes do not confer live-provider
authorization or close same-user path-swap threats.

| Source-bound builder check | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full native unit profile | 1,534 passed; 0 failures/errors/skips | 1,534 passed; 0 failures/errors/skips | [Unit](../assurance/native-unit-e8c/README.md) |
| Selected PostgreSQL profile | 288 passed; 0 failures/errors/skips | 288 passed; 0 failures/errors/skips | [PostgreSQL](../assurance/selected-postgres-e8c/README.md) |
| Local retained workflow replay | 101/101 verifiers and synthetic negative | 101/101 verifiers and synthetic negative | [Replay](../assurance/local-replay-e8c/README.md) |
| Core mutation calibration | 43/43 killed, including original 13/13 | Not run | [Core mutations](../assurance/mutations-e8c/README.md) |
| Owned PostgreSQL mutation calibration | 44/44 killed | Not run | [PostgreSQL mutations](../assurance/current-postgres-mutations-e8c/README.md) |

All five packet verifiers and their altered-packet controls passed locally.
These are same-team builder results. Hosted CI, independent AEGIS Crew and Red
Team dispatch, protected reviewer custody, real licensed data and signed
certification remain held. GitHub remains paused at the founder's direction.

## Private SQLite mission ledger, local only

Source commit `ef3c3d63405840eed41519bbb07622f156c15f5a`, tree
`5a9b0a302e3a5a49df2653bff3477a853404f1e0`, makes the synthetic
mission ledger create mode-`0600` files and refuse existing symlinked,
hard-linked, nonregular, foreign-owned or permissive files before SQLite
operations. Reopens recheck the path, and a relative path is pinned at
construction. Focused ledger, persistence and CLI tests passed 64/64. A
read-only same-team review found no remaining material issue in that scope.
Same-UID path substitution between check and open remains outside this claim.

The [source-bound native unit packet](../assurance/native-unit-ef3/README.md)
retains 1,540/1,540 passed on Python 3.12 and 1,540/1,540 on Python 3.14,
with zero failures, errors or skips. Its verifier and three altered-packet
controls passed locally. Earlier direct full-suite attempts failed under an
incompatible default macOS SDK and sandbox availability; an initial gated
attempt refused extra duplicate `.py` files in an ignored virtual environment.
Those attempts are not counted as passing. The passing runs used the explicit
compatible SDK, matching noneditable wheels and clean installed inventories.
This remains builder evidence; independent assurance and certification stay
held. GitHub was not accessed.

## Private mission lock boundary, local only

Source commit `6b59084bf46a167a8aef7d046b9d8649a774c24b`, tree
`38cbde65fc2c69741dbcca63e6260fa00a0a17e3`, validates the opened
lock directory's owner and exact mode `0700`, and the lock file's type,
owner, single-link identity and exact mode `0600` before acquiring the OS
lock. Nonblocking open prevents a planted FIFO from stalling the caller.
The FIFO negative runs in a timed subprocess. Focused ledger, persistence and
CLI tests passed 67/67; a read-only same-team review found no material defect
within this bounded change. Same-UID path replacement remains outside scope.

The [source-bound native unit packet](../assurance/native-unit-6b5/README.md)
retains 1,543/1,543 passed on Python 3.12 and 1,543/1,543 on Python 3.14,
with zero failures, errors or skips. Its verifier and three altered-packet
controls passed locally. This remains builder evidence; independent assurance,
real licensed data and certification are held. GitHub was not accessed.

## Private replay snapshot integration, local only

At source commit `c6792a7c9f350b14939c4c2d8f65061cbe14087f`, tree
`442a69efda00685101318076f9fec0afe9be8225`, the retained-workflow
replay initially completed 101 verifiers and its synthetic mission, then
failed while reopening a copied SQLite snapshot: the replay helper had
created that private temporary copy with the system's default file mode.
The helper now sets mode `0600` before the hardened ledger opens it; its
focused suite passed 10/10. The initial failed replay is retained in local
artifacts and is not counted as a pass.

The [replay packet](../assurance/local-replay-c679/README.md) records clean
reruns at that exact commit: Python 3.12 and 3.14 each passed 101/101 retained
verifiers plus one persisted synthetic `NO_DISCOVERY` mission. Its verifier
and five altered-packet controls passed locally. Extra duplicate `.py` files
in the ignored Python 3.14 environment caused an earlier stale-wheel refusal;
the clean rerun passed after those extra files were removed. This is builder
evidence, not independent assurance. GitHub remains paused.

## Next local Fortress task

At this checkpoint, `tools/verify_laboratory.py` redirected child stdout and
stderr directly into files without a live byte cap. The subsequent local
change at `26fe641` implements a 16 MiB aggregate pipe cap, failure receipt,
and process-group cleanup on excess. Focused verifier controls passed 45/45
on both Python versions; a same-team read-only review found no material
defect in the stdout/stderr boundary. Direct JUnit and other artifact writes
remain outside the live quota. The standalone evaluator change at `a12d408`
caps samples at 4,096 even when a custom sequence underreports its length;
focused tests passed 58/58 on both Python versions. These are builder checks
and do not change the HELD / NOT_CERTIFIED assurance state.
At combined source revision `00aee81e2be4b8062ccda58a6bdee2e6ce0deead`,
tree `d63e33dc4ed7b38c968a457a5845405e78cf0fda`, the source-bound
[native unit packet](../assurance/native-unit-00a/README.md) records 1,552
passed, zero failures/errors/skips on each of Python 3.12 and 3.14. Its
verifier and three altered-packet controls passed locally. The child output
receipt recorded 1,793 captured bytes, below the new 16 MiB cap, in each run.
This remains same-team builder evidence.
The later local source commit `81d33d39548d0506ac6a29ad42b8cffdc819cfa5`,
tree `dc7bd8155684ceb9996660cd569304ed6ff32519`, bounds the JUnit parser
and all retained artifact hashing reads. A missing, oversized, changed or
unsafe artifact now revokes PASS before the receipt is published. Its focused
verifier suite passed 49/49 on both Python versions, with a read-only
same-team review finding no material defect in that scope. Live disk use
from direct child-created files remains unbounded; this fix makes no quota
claim and does not change the assurance hold.
At combined source revision `d07b7b7881994ba565ae32feef04e32b6fd530a3`,
tree `57a3ef18d73c09032f2c3f96f58e1dd5f0fcf094`, the source-bound
[native unit packet](../assurance/native-unit-d07/README.md) records 1,556
passed, zero failures/errors/skips on each of Python 3.12 and 3.14. Its
verifier and three altered-packet controls passed locally. This is builder
evidence, not independent assurance or certification.
The later clean local revision `e726fb188fc612f72d117263addab48e9b8d4d46`,
tree `54a474a842a3ff1af3db849222fea700f16079d9`, passed the
[selected PostgreSQL profile](../assurance/selected-postgres-e726/README.md):
288/288 on Python 3.12 and 288/288 on Python 3.14, with no failures, errors
or skips. Its packet verifier and three altered-packet controls passed.
These are source-bound same-team builder checks, not certification.
At source revision `6c629d25cb73714e79cd56a10456f5713bdc4664`, tree
`5ad3190e1b352134a36d93b3a02eed2934ffbdbf`, the
[local replay](../assurance/local-replay-6c6/README.md) passed 101/101
retained verifiers and one persisted synthetic `NO_DISCOVERY` mission on
each of Python 3.12 and 3.14. Its packet verifier and five altered-packet
controls passed. The certification state remained `HELD`.

The later local source commit `95a98683d0e87484f652161b11c8205a55a84acf`,
tree `62083a391c4ac926a82621e55cb0dbf22ddb1ede`, adds a fixed
same-interpreter launch bootstrap that applies a 64 MiB OS file-size limit
before executing pytest. A native negative control wrote exactly to its
4 KiB test limit, failed on the next byte and reaped the child. Focused
verifier tests passed 54/54 on both Python versions. This bounds each
child-created file, not the aggregate number or total size of files. Full
unit and selected PostgreSQL compatibility checks are still required at
this checkpoint; no production or certification claim follows from the
focused test.

## Combined per-file-limit laboratory verification

Clean source revision `fcbd409fbf48489161d19ab8d46de5c55884d48d`, tree
`d64f47d8b952cae287fa541777f31da95198118d`, completed these local
builder checks with the 64 MiB per-file child limit active:

| Check | Python 3.12 | Python 3.14 | Retained packet |
| --- | --- | --- | --- |
| Full source-bound unit profile | 1,563 passed; 0 failures/errors/skips | 1,563 passed; 0 failures/errors/skips | [Unit](../assurance/native-unit-fcb/README.md) |
| Selected PostgreSQL profile | 288 passed; 0 failures/errors/skips | 288 passed; 0 failures/errors/skips | [PostgreSQL](../assurance/selected-postgres-fcb/README.md) |
| Local retained workflow replay | 101/101 verifiers and synthetic negative mission | 101/101 verifiers and synthetic negative mission | [Replay](../assurance/local-replay-fcb/README.md) |
| Core mutation calibration | 45/45 killed, including original 13/13 and both evaluator limit mutants | Not run | [Core mutations](../assurance/mutations-fcb/README.md) |
| Owned PostgreSQL mutation calibration | 44/44 killed | Not run | [PostgreSQL mutations](../assurance/current-postgres-mutations-fcb/README.md) |

All five packet verifiers and their altered-packet controls passed locally.
These results do not establish an aggregate disk quota or independent hostile
assurance. Hosted CI, qualified independent AEGIS Crew and Red Team dispatch,
protected reviewer custody, real licensed data and signed certification remain
held. GitHub was not accessed.

## Actual reviewer-scope process control, local only

Source commit `a40c9fc880a24934c96369703e4f18120d34f3b7`, tree
`4b8847b97d56e55af0664e19d45fcafc43e9dfe6`, adds a required
process-spawn denial check to the capsule's actual reviewer task scope.
The fixed scope probe attempts to spawn a harmless local interpreter and
reaps it if unexpectedly allowed; a missing or false result blocks task
dispatch. Native reviewer capsule and CLI tests passed 70/70 under the
macOS Seatbelt permission. An earlier restricted runner produced 18
environment permission failures; those are not counted as passing tests.
Read-only same-team review found no material defect in this bounded change.
Independent reviewer custody, protected-key isolation, qualified specialist
dispatch and a distinct signer remain HELD.

At source revision `30568d647a8dd5bb79eb6dab8026a1e76687f32a`, tree
`48d9ed5f452913b6054e23309224d6834d487915`, the full native unit
profile passed 1,565/1,565 on each of Python 3.12 and 3.14 with zero
failures, errors or skips. The [source-bound unit packet](../assurance/native-unit-305/README.md)
and its three altered-packet controls verified locally.

At revision `bdf264ece82956a7505455d831d76c313ee3e263`, tree
`687cbeb917c7f300353e72f829cc481996a22041`, fresh public AEGIS
transport canaries completed on both Python versions. Each recorded all
nine native startup checks and all sixteen actual-task-scope checks passing,
including process-spawn denial. The [retained transport packet](../assurance/reviewer-scope-bdf/README.md)
and its three altered-packet controls verified locally. Both attempts ran
one fixed synthetic task and zero model calls. Specialist activation remains
UNVERIFIED, reviewer qualification HELD and production NOT_CERTIFIED.

## Earlier local integration and calibration receipts

After the reviewer process control and public canaries, clean local commits
completed these builder checks. Each packet verifier and its altered-packet
controls passed locally.

| Source commit and tree | Check | Result | Packet |
| --- | --- | --- | --- |
| `c638f2b008b1b39f221b71bf831c0eb00d3518a3`, `2f9f7954f0a5cb67c25f69da24e2799f8f95b18c` | Selected PostgreSQL, Python 3.12 and 3.14 | 288/288 each; zero failures, errors or skips | [PostgreSQL](../assurance/selected-postgres-c638/README.md) |
| `f9b6c0704e404f86a7b124006f55ac76473b379c`, `8ceb3aa6adcaf4c637df841922d7a02f0f1924b0` | Local workflow replay, Python 3.12 and 3.14 | 101/101 verifiers each and persisted synthetic `NO_DISCOVERY` | [Replay](../assurance/local-replay-f9b/README.md) |
| `c661f3a`, `9bb84f5108c22ff6f877af7a450595f3a8891008` | Core planted-defect calibration | 45/45 killed, including original 13/13 | [Core mutations](../assurance/mutations-c661/README.md) |
| `7d1d44fd95dfc3124885a4323b85eeaaed4a90e9`, `76c8be87894a9ca8c83af5e15fdc59a7ea2e50c6` | Owned PostgreSQL planted-defect calibration | 44/44 killed; normal server shutdown | [PostgreSQL mutations](../assurance/current-postgres-mutations-7d1/README.md) |

These results bind multiple successive source pins. They are same-team
laboratory evidence, not external certification. No GitHub access occurred.

## Bounded source endurance at current local revisions

The [Python 3.12 packet](../assurance/source-soak-b29-7/README.md) binds source
`b29c26ea0e005b829aa91d54ef537da8716b8016`, tree
`0533a664b25b653e51fb6d9002af1cbf9e5a7c46`. The
[Python 3.14 packet](../assurance/source-soak-204-7/README.md) binds source
`2047daa74b7094ceafe03d6127909c3c0fda4393`, tree
`5c0db88e1a5744e407231e030d411c4838077cbf`. Each run completed seven
alternating public synthetic cycles and 168 resolved cases with exact replay
checks, normal server shutdown and unchanged source. Each offline auditor
reported `CONSISTENT`; each retained packet verifier and two altered-packet
controls passed. The requested eight-cycle ceiling was not reached because
the 240-second wall limit left insufficient time to admit cycle eight.
Neither run used a live provider or independently owned holdout.

## Installed-wheel preflight output bound

Source commit `901dad3df9023391caf6116c88c85839338c3d00`, tree
`b4fad484259125858cab05270321ecdbea77ea5f`, now caps the
installed-wheel identity probe's combined stdout and stderr at 128 KiB
while reading. It applies the deadline through pipe EOF and attempts to
kill the isolated process group and reap the immediate child on timeout,
excess output or read failure. This closes a preflight memory and stall gap
that the prior post-capture stdout check did not cover. The descendant-held
pipe control proves timely timeout; it does not prove that every descendant
was reaped. A separate read-only same-team review found no material defect
in the bounded patch.

The focused verifier suite passed 59/59 on both Python versions, including
oversized stdout, oversized stderr, aggregate overflow and descendant-held
pipe controls. The [source-bound full unit packet](../assurance/native-unit-901/README.md)
records 1,570/1,570 passed on each of Python 3.12 and 3.14, zero failures,
errors or skips. Its verifier and three altered-packet controls passed.
Independent assurance and production certification remain held.

At subsequent source revision `bc421c314e7dfc881c8c2e3a83d1ed099ef3293c`,
tree `81a6015501ef5724467037adea3605391d670534`, the
[selected PostgreSQL packet](../assurance/selected-postgres-bc4/README.md)
records 288/288 passed on each Python version with the bounded installed
probe active, zero failures, errors or skips. Its verifier and three
altered-packet controls passed. This is local builder evidence.

## Block 19–21 local checkpoint at `07dca91`

Source commit `07dca91618b4807d672d86edc1fed36b8f21948f`, tree
`04dfbc17408d5af57e3c317e09eb3567f10c4153`, adds explicit
controller-owned evidence expiry and `STALE` propagation, a fail-closed local
qualification-readiness inventory, and fifteen data-only proposed specialist
genome templates. The genome proposals are neither active agents nor
qualifications. This checkpoint was tested locally without GitHub access:

| Check | Python 3.12 | Python 3.14 |
| --- | --- | --- |
| [Full source-bound unit profile](../assurance/native-unit-07d/README.md) | 1,671 passed, zero failures/errors/skips | 1,671 passed, zero failures/errors/skips |
| [Selected source-bound PostgreSQL profile](../assurance/selected-postgres-07d/README.md) | 500 passed, zero failures/errors/skips | 500 passed, zero failures/errors/skips |
| [Local retained workflow replay](../assurance/local-replay-07d/README.md) | 117/117 verifiers, `HELD` certification | 117/117 verifiers, `HELD` certification |
| [General planted-defect calibration](../assurance/mutations-07d/README.md) | 57/57 killed, pinned clean source | Not separately run |
| [PostgreSQL planted-defect calibration](../assurance/postgres-mutations-07d/README.md) | 77/77 killed, pinned clean source | Not separately run |

The [retained local readiness report](../assurance/qualification-readiness-07d/README.md)
checked the exact Git
identity and all four native and two mutation receipts. Its result is
`LOCAL_BUILDER_EVIDENCE_CONSISTENT`; qualification remains `HELD` and
production remains `NOT_CERTIFIED`. The report is a local consistency check,
not a separate signer or independent reproduction. Actual AEGIS specialist
dispatch, protected holdout custody, licensed real data, authorized live
provider calls, hosted CI and independent signing remain outstanding.
All five retained packet verifiers passed locally; their altered-packet
controls rejected 21/21 tampered copies. This remains same-team evidence.
