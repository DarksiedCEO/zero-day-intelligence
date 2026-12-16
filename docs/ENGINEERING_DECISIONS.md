# Engineering decision ledger

## 2026-11-28 — Offline laboratory authorization

The founder explicitly permits restricted offline laboratory implementation while independent assurance and certification remain held. Routine reversible decisions are delegated to Codex. Canonical AEGIS changes, paid provider calls, production deployment, main-branch modifications and merges remain prohibited. The next eight hours are an authorized work window, not a claim of eight hours of completed computation.

## D001 — Single local Python package

Use Python 3.12.14 and typed Pydantic v2 contracts for the first offline loop. Five primitives share an explicit controller; each has a singular output. An API and frontend are deferred because neither is needed to exercise the first measurable loop.

## D002 — Deterministic fixture adapters

No provider credentials or paid-call authorization were supplied. The first adapter is deterministic, local and explicitly synthetic. It must not claim to be an LLM, a live Scout or evidence of forecasting skill. Provider-backed execution remains unimplemented and held.

## D003 — Persistence scope

Implement a local transactional laboratory ledger with explicit backend identity. PostgreSQL remains the production persistence target; a local database is not a silent fallback and cannot establish PostgreSQL readiness. Recovery must validate transitions and history before advancing.

## D004 — Evaluation authority and isolation

Worker inputs exclude held-out outcomes. Separation by Python types or directories is insufficient to establish secrecy. Prove OS-level denial of protected paths, writes and network using a restricted runner before claiming isolation. Unsupported platforms fail closed. Test fixtures are public synthetic engineering data, never an independently owned hidden benchmark.

## D005 — Dependency selection

Verify and pin versions against primary package metadata and a reproducible lockfile. Use local virtual environments and a worktree-local cache. A successful installation proves compatibility in the tested interpreter, not the absence of vulnerabilities. Sources: https://pypi.org/project/pydantic/ ; https://pypi.org/project/pytest/ ; https://pypi.org/project/hypothesis/ ; https://pypi.org/project/mypy/ ; https://pypi.org/project/ruff/ .

## D006 — One-shot evaluation

The first laboratory controller uses one bounded candidate generation and one frozen evaluation pass. It does not feed outcome labels or evaluation feedback into another generation. Completed mission packets are recovered without another cognitive execution. Cross-process local execution uses an OS-managed mission lock; process death releases the lock without guessing at a lease expiry.

## D007 — Regular wheel installation

The host marks generated `.pth` files hidden, and Python skips them. An editable installation therefore installed metadata and a console script without making the package importable. Use `uv sync --frozen --no-editable` to install a regular wheel; do not change Python's path-file security checks. An installed-entrypoint regression exercises import with `-I`, independent of pytest's source path.

## D008 — Honest mutation accounting

Canonical AEGIS mutation verification recorded 66/68, with both survivors reproduced serially. A Zero-Day supplement tests the unisolated-filesystem admission guard and records retained wrong-type Git-object rejection as observed equivalent behavior. It does not rewrite the original count. Canonical AEGIS remains unchanged.

## D009 — Review fixes: reservations and startup gates

Fresh advisory review reproduced unlimited failed worker attempts because only successful stage events consumed budget. Reserve execution durably before startup probes or worker launch, finalize failures into the same reserved slot, and fail closed on abandoned reservations after interruption. A real SIGKILL regression checks persistence and OS lock release. Partial successful synthesis is recovered from its recorded output. Sandbox startup proof is now required by the controller, not merely exercised in tests; a failed report holds dispatch.

## D010 — Primitive definitions remain unqualified

The registry records exactly the five implemented deterministic components, their singular tasks, typed contracts, capabilities, versions and source artifact hashes. Its canonical digest is carried in each packet. These are consistency bindings, not proof of specialist competence. All qualification records remain UNQUALIFIED_LABORATORY; no code path promotes them to independently qualified status.

## D011 — Deferred database service

The installed libpq distribution supplies client/initdb utilities but no PostgreSQL server executable. No server was installed, started against an existing database, or replaced by an implicitly selected backend. PostgreSQL runtime verification and production queue integration remain deferred.

## D012 — Final advisory review remediation

Resolve CLI artifact paths before creating directories, reserve the SQLite database,
its journal/WAL/shared-memory companions and mission lock namespace, and reject
existing file aliases. Compare aware times as UTC instants, including repeated DST
hours; laboratory sessions last five elapsed minutes. Startup-proof failure returns
CLI exit 3. Ancestor invalidation preserves terminal REJECTED/RETRACTED descendants
while traversing their lineage. Capture interpreter runtime identity once and bind
it into the durable mission definition so runtime changes conflict before recovery.

The AEGIS supplement refuses output beneath its source or Git storage, including
resolved and existing ancestor aliases. The builder mutation harness captures
actual pytest exception classes with a generated plugin and binds that metadata,
plugin, raw logs and JUnit hashes into each record. Exception text alone cannot
establish a kill. This local harness does not defend against a malicious actor with
the same operating-system authority replacing its plugin or evidence. Canonical
AEGIS remains unchanged; these checks confer no independent certification.

## D013 — Explicit process-information denial

A final public-synthetic probe reproduced parent-environment exposure through both
macOS process-argument sysctl selectors. Explicitly deny process-info operations
and all sysctl reads; deny-default alone did not close this host behavior. Startup
proof queries only a separate trusted helper with a synthetic-only environment.
The probe's ctypes import metadata shim and uname restriction are documented in
ISOLATION.md; no cognitive worker receives that shim or a permission fallback.

## D014 — Worktree-local PostgreSQL laboratory

The continued unattended lane built PostgreSQL 18.7 from its official source,
verified SHA256 `441dfae4280cae3e0425e5f876f80559fb0731c140f1aae22b3e5a54d0411bfd`,
and installed entirely below ignored worktree artifacts. No global database
service or existing database was used. An existing compatible SDK resolved a
local compiler/SDK mismatch. Every executed helper binary is hashed in the build
manifest. All test instances use fresh owned directories, local-only trust inside
mode-0700 paths, rejected host authentication and `listen_addresses=''`.

The macOS socket path limit requires a fresh short private `/private/tmp` alias;
its target remains inside the worktree. Only that owned alias/marker/container is
removed after exact-directory shutdown; data and command logs are retained.
Production TLS, workload identity and independent database assurance are not
claimed by this Unix-only profile.

## D015 — Explicit connection settings and safe compatibility changes

Psycopg 3.3.9 is pinned with its matching binary package. Libpq rejects `service=''`;
the factory instead rejects ambient service selection before connecting and does
not alter process-global environment. It also rejects host-address redirection
and unexpected service/passfile settings. `/dev/null` generated a libpq warning,
so the harness creates a private, empty regular mode-0600 passfile. The factory
validates it without reading home credentials. Marker, data directory, Unix
transport and disabled TCP are verified before application DDL.

## D016 — One ledger state machine, two explicit transports

The PostgreSQL adapter reuses the canonical ledger validation, hash chain,
transitions and reservation logic through a narrow structural SQL interface.
Closed internal SQL statements get qualified identifiers and bound values;
transaction/row locks serialize updates, and scoped advisory execution locks
release when a client dies. Schema ownership/version checks precede DDL.
Packets and mission definitions record the actual chosen backend. There is no
automatic fallback between PostgreSQL and SQLite.

## D017 — Ambiguous queue work requires explicit retry

Queue claims consume a bounded attempt and return scoped random leases. Stale,
expired, wrong-worker or forged acknowledgements are rejected. Expired running
jobs become HELD; only a trusted controller may explicitly retry below the cap.
Queue delivery status is distinct from discovery disposition and certification.
Queue timestamps are supplied by trusted authority code, never cognitive output.

## D018 — Keep both test profiles collectible

Unit and PostgreSQL integration directories intentionally share descriptive file
names. Pytest importlib collection prevents module-name collisions when both
profiles run together. No test was dropped or skipped. The existing late-alias
test double was updated to supply the newly required backend identity while
preserving its original exit-code and ledger-content assertions.

## D019 — Residual data-loss and clock-boundary remediation

Normalize artifact namespace keys with NFC and case folding before creation, then
repeat existing-file identity checks after the database is created and immediately
before replacing the packet. This rejects Unicode-equivalent database and companion
names even before either exists, and detects aliases introduced during execution.
These checks do not establish protection against an arbitrary same-user process
racing the final check and rename.

Compare aware datetimes using exact integer microseconds minus their UTC offset,
without constructing UTC datetime objects or using floating point. This preserves
fold ordering across the entire valid datetime range. Laboratory grant minting
requires an aware clock before conversion and rejects UTC conversion or five-minute
expiry overflow with ValueError. The mutation supplement preserves separate counts
for the original 13 and adds explicit process-info denial and UTC-offset mutants.

## D020 — Reject libpq host lists and missing job identities

A fresh advisory review found that libpq splits comma-containing Unix paths into
multiple connection attempts. The connection factory now rejects commas in the
final host string before the driver runs, including otherwise-owned direct paths.
The regression confirms zero driver calls. Required job IDs also validate when
explicitly supplied as `None`; only genuinely omitted scope arguments are absent.
Neither change grants public queue access or independent assurance standing.

## D021 — Pin tested inputs and admit only explicit laboratory configuration

Both mutation entrypoints reject uncommitted executable/test inputs, compare their
hashes with HEAD blobs before running, and repeat the binding afterward. A clean
baseline and unchanged dirty files are insufficient for revision attribution.
The PostgreSQL integration fixture rejects ambient config selection, including
pytest addopts; mutation snapshots explicitly admit their current-run owned
instance through raw invocation arguments. These checks cannot defend against a
malicious same-user host owner replacing the harness or its evidence.

## D022 — Handle ordinary cancellation throughout owned server setup

The local harness restores caller signal handlers and unwinds handled SIGTERM
through exact-owned cleanup. Setup/start deferral arms cleanup before delivering
pending cancellation; startup deferral uses handlers so the detached server does
not inherit blocked termination signals. Cleanup defers repeat cancellation while
bounded shutdown finishes. SIGKILL and host loss cannot guarantee cleanup. Only
owned instances and precisely owned socket aliases are eligible for teardown.

## D023 — Durable evidence replays one transition owner

Persist a bounded, versioned tenant operation journal through the existing
EvidenceLedger rather than trusting stored record snapshots or introducing a
second promotion policy. A transactional head detects tail loss that could hide
a retraction. Opaque authority stays in process and must be supplied on reopen;
lineage and source support are durable data, never restored privilege. The
standalone PostgreSQL API does not silently change discovery classifications.
Semantic promotions, malicious-owner resistance and signed audit authority remain
held. Explicit count/byte bounds favor fail-closed capacity over automatic history
truncation or unbounded replay.

## D024 — Preserve configuration failures and exact capacity admission

A fresh advisory review reproduced scope errors being flattened into ordinary
evidence denial. Preserve PostgresScopeError explicitly so invalid laboratory
configuration remains distinguishable from rejected evidence operations. Span
preflight now counts only known lower-bound bytes; the transactional writer owns
the exact complete admission calculation. A real event 192 bytes below the cap
must succeed, while oversized collections still fail before database access.
The unknown-operation regression keeps encoded width unchanged and updates the
stored head/hash consistently, isolating decoder enforcement rather than relying
on an earlier stale-head rejection.

## D025 — Freeze predictions before admitting resolved outcomes

Use a standalone bounded PostgreSQL forecast book, with separate opaque submit,
resolve and score capabilities, immutable candidate/baseline bundles and exact
scope/digest/sample matching. Reuse the existing evaluator as the scoring owner.
Submission reads select forecast columns only; independent holdout ownership and
trusted timestamp provenance remain unestablished. Clock values come from trusted
controller code, never generating workers. No live data or provider authority is
inferred from this laboratory implementation.

## D026 — Canonicalize forecast instants before hashing

Fresh review reproduced a premature resolution caused by second-granularity UTC
offsets being truncated during JSON serialization. Normalize stored forecast,
cutoff and resolution instants to UTC before hashing/serialization. Exact UTC
conversion overflow is rejected. Format version 2 explicitly holds earlier
experimental version-1 records instead of silently reinterpreting their times.
Round-trip and actual PostgreSQL tests cover positive/negative second offsets,
instant-equivalent hashes, strict cutoff boundaries and old-format rejection.

## D027 — Confirm persisted writes rather than assuming acknowledgement

A valid PostgreSQL trigger returning NULL can suppress INSERT/UPDATE without a
driver exception. Require exactly one affected row, flush deferred constraint
triggers, and read back scoped canonical content/digests inside the transaction.
Submission also confirms resolution absence using a boolean without transferring
labels. Silent suppression, deletion, rewrite or inconsistent confirmation rolls
back. Mutants omit the whole confirmation phase; removing just rowcount checking
is redundant because independent readback also catches the suppressed write.

## D028 — Preserve legacy range without lossy timezone serialization

The forecast offset defect applies to other datetime JSON fields too. Legacy
mission, observation, principal and evaluation models reject non-minute offsets
rather than silently truncating them. Keep minute offsets unchanged so existing
full-aware-range and DST semantics remain supported; exact ordering stays integer
based. Forecast format2 uses UTC normalization with controlled overflow denial.
These are representation controls, not source timestamp authentication.

## D029 — Revalidate policy entry values and share isolated synthesis

Direct authorization revalidates actual declared model fields, closing unchecked
copy/construct contract bypasses without a lossy JSON round-trip. Controller
boundary validation remains in place. IsolatedSynthesizer now owns the existing
mandatory proof/staging/worker envelope/provenance checks; the legacy wrapper
retains diagnostics and its durable reservation owner. The original startup-proof
mutation follows that implementation to its new file, with its identity retained.

## D030 — Make saved-proof consistency reproducible without executing it

A bounded read-only audit compares committed inventories, Git subjects, source
manifests, interpreter records, JUnit identities and mutation assertion evidence.
Recorded command strings are inert. Obvious runner/profile/output/selector
contradictions reject. CONSISTENT means internal artifact consistency only; a
mutable host or untrusted producer can forge all inputs, so no independent
identity, execution truth, signing authority or certification is established.

## D031 — Check compound postconditions after the last write

Fresh review showed queue claim could validate recovered rowA, then a later claim
write's bookkeeping trigger changed A.error_code while returning a valid leaseB.
Keep the recovery snapshot through the whole transaction and recheck it after
claim's final DML/deferred flush/readback. The original observation was metadata
only; an additional synthetic status-rewrite control is recorded separately.
Both changes must roll back on mismatch, with no acknowledgement or auto-retry.

## D032 — Preserve defended mutation outcomes rather than forcing kill counts

At f50b48a, unchanged catalogs classify14/15core and14/16PostgreSQL casesKILLED.
Three older omissions encounter new independent postconditions. Separate baseline,
original-fault and deliberately weakened counterfactual copies discriminate their
fixture-specific effects. Keep INCONCLUSIVE/SURVIVED and nonzero original exits;
never weaken production confirmation or mislabel controls as mutation kills.
Same-family review of saved probes is not independent production assurance.

## D033 — Extend the authorized restricted window, preserving separate gates

The founder authorized November29 daytime work through6PM Pacific, with tested
implementation-branch commits and pushes. Paid providers, main merges, deployments
and self-certification remain outside authority. Continue permitted week-two
laboratory work while independent evaluator, Crew and signer gates remain held.
Requested duration is not evidence of elapsed execution or platform continuity.

## D034 — Install the exact CI interpreter through verified uv action identity

Observed GitHub setup-python failures could not supply3.12.14 on macOS15arm64.
Use already selected uv0.12.19 and the dereferenced official setup-uv v7 commit.
Remote interpreter setup,598 unit tests and the negative fixture then executed.
The16/17 core mutation gate remains nonzero. Retain raw artifacts even on failure;
do not weaken or suppress that gate to obtain a green workflow.

## D035 — Integrate phased preparation using the existing owners

Keep the ledger, book, isolated synthesis, evaluator and disposition primitives
as their sole capability owners. Add no global stage or duplicate SQL. The book
alone distinguishes absence and validates retained role identities. Legacy APIs
and persisted histories remain untouched; different phased definitions conflict
instead of silently migrating existing missions.

## D036 — Version the chronology and recovery remediation explicitly

Advisory native probes exposed forecasts preceding their evidence despite769
passing tests atbc3650b. Request/profilev2 normalizes timestamps, rejects unavailable
observations, validates saved forecast chronology and stored experiment bindings,
and rejectsv1 rather than reinterpreting it. Replays validate prior Scout metadata
without executing Scout. Late unsynthesized work is held before new stages;
pending attempts retain their charged failure priority. Refresh grants at actual
dispatch/scoring boundaries. Exact-original outcome recovery may restore a valid
forecast-only checkpoint only after surviving ledger bindings agree; a different
resolution cannot be committed. A malformed book is never treated as absence.

## D037 — State the phased demo deadline honestly

Use a small in-process caller of the phased API, with real per-instance clocks,
bounded requested work and explicit in-flight phase/shutdown/finalization grace.
Do not claim a hard120-second wall-time supervisor. Check deadline admission again
after database startup, and export the actual frozen envelope for independent
arithmetic reproduction. Native execution still requires its own clean source pin.

## D038 — Test review fixes without hiding older measurement limits

Preserve all old mutation descriptors/results and add targeted phase admission,
checkpoint and grant-window omissions. The new early-cache counterfactual returns
a complete legitimate cached packet so its changed-resolution failure measures
request admission, rather than missing packet fields. The earlier minimal-cache
case also changes returned fields; its kill alone cannot isolate that property.
No production defense is weakened to force kills. New catalog executions remain
source-bound measurements, not independent certification.

## D039 — Treat publication as part of the evidence boundary

Fault controls at1853fd8 showed a late fsync could leave a readable success despite
exit1. Stage, write, flush, fsync and close the summary and mandatory metadata
before one final macOS renamex_np(RENAME_EXCL). Refuse missing exclusive-rename
support and preserve any existing target, including a competing creator. Do not
claim parent-directory or power-loss durability. Summary timings explicitly stop
before publication; optional post-publication stdout and external supervisors can
measure later intervals. Filesystem operations have byte/entry caps, not an
enforced wall-time bound. Final source checks share one15-second allowance.

## D040 — Bind the reporting layer to canonical inputs

Prepared and completed definition hashes must each equal the canonical preparation
digest, not merely each other. Evaluation IDs, order and candidate counts must
match the actual exported frozen bundle. This was regraded Important because a
plausible but mislabeled result can otherwise survive the reporting boundary.
Defer stricter standalone lifecycle-JSON identity validation, startup receipt
discovery and a separate two-control demo database-size sampler: actual manager
closure remains mandatory, failure remains conservative, and no independent
attestation or database quota is claimed. Those limits must remain documented.


## D041 — Exact source admission and owner acknowledgments

The public-synthetic importer validates the exact Decimal probability domain
before conversion to the existing float contract, rejects nested containers
before recursive JSON decoding, and verifies each actual RAW/provenance/source-
reported acknowledgment before another mutation or receipt. The legacy import
remains three individually atomic calls; no rollback or retry success is inferred.
The source checkpoint is f8efb1666d4ebe355bb6949f90833dacb498e41a.

## D042 — Native test resource exhaustion remains a failure

The first f8efb16 native suites exited1: Python3.12 recorded977 passes/3 failures;
Python3.14 recorded789 passes/191 setup errors. A separate serial3.12 rerun also
exited1 with970 passes/10 failures. Logs and receipts are retained separately.
Native diagnostics found the macOS32-segment SysV limit exhausted, including
unattached56-byte segments traceable to retained forced-stop laboratory children.
Serializing starts alone did not repair the exhausted state. No kernel limit or
security setting is changed. Cleanup must target only freshly revalidated owned
resources and must preserve forced-stop failure status. No passing broad proof
for this revision is inferred from environment diagnosis or focused tests.

## D043 — Exact replay scope and measured timing boundaries

The phased soak requires a typed preparation receipt with the original tenant
and mission as well as matching hashes/history, then exact completion and frozen
forecast replays. Each replay test executes correctly in a fresh process. Cycle
latency is explicitly measured before event emission; directory inspection,
fsync and heartbeat emission are outside that sample. A cancellation after a
durable JSONL write may leave an event beyond the failed summary counter and
requires reconciliation. Neither exact replay nor a requested duration is a
provider-dispatch or uninterrupted-execution claim.


## D044 — Durable owner-side Observation correspondence

Opt-in bound imports register the three legacy evidence events and one distinct
Observation binding in a single tenant transaction. Replay derives the actual
Observation from registered bytes, its ID and the recorded trusted clock instant.
Historical reads survive retraction; current verification rejects stale or
modified receipts. The legacy three-commit import and v1 events stay unchanged.
A fresh advisory found typed acknowledgments with invalid Python timestamps could
serialize identically; strict actual-ACK revalidation now precedes receipt issuance.
This records local owner correspondence, not external authenticity or sealed time.

## D045 — Current pinned execution is scoped, not a full broad-suite pass

Atabb2f3c/tree0ef82c8, unit tests executed844 cases per Python3.12/3.14 with
zero failures/errors/skips. The focused native binding/import/evidence/ack suite
executed101 cases per interpreter with zero failures/errors/skips. Core mutations
measured21/22 and PostgreSQL35/37, both exit1; the original three non-kills remain.
The actual phased smoke resolved48 cases across two controls and one exact replay,
exited0 and was measured by its parent through child publication/exit. A separate
four-hour actual-phased run is in progress; its requested duration is not proof
of completion. Complete integration including forced-stop harness tests is held
by resource capacity, with earlier failed full attempts preserved.

## D046 — Kernel cleanup needs an explicit user scope exception

A reviewed native guard matched16 historical orphan candidates against retained
process/marker/PIDfile proof and fresh kernel identity checks. Its separate native
control created and removed one new synthetic segment after the retained creator
reaped, refusing attached or mismatched identities. Automatic approval review
rejected removal of the16 historical kernel resources because the standing user
restriction prohibits destructive operations outside the worktree. Zero historical
segments were removed. A specific user exception is pending; no alternative or
indirect cleanup is authorized while that request is unanswered. Unaffected
normal fresh-server tests continue serially within the remaining capacity.

## D047 — Explicit SDK compatibility, with failure evidence retained

The guard tests use xcrun's selected SDK by default and permit an explicit
GENESIS_TEST_SDK profile. This host selects SDK27.0 while its existing linker
cannot parse that SDK's arm64e.x1 library stub. The default failure is retained;
local verified tests explicitly select the existing SDK15.4 and record its
compiler/header/build hashes. There is no silent compiler fallback or global
SDK modification. C/header sources are included in environment, mutation, soak
and artifact-auditor source inventories.

## D048 — Guarded freeze remains a separate laboratory primitive

The first guarded-submission prototype shares one evidence-to-book transaction
and keeps worker execution outside it. It is not a source-gated phase-v3 engine
or an atomic mission-ledger/scoring/disposition operation. Fresh review identified
a64-byte schema-name alias against PostgreSQL's63-byte limit and an omitted
database component in reference scope. These are being remedied before native
verification. The final canonical write must enforce fresh-only admission; the
ordinary book retains its original idempotency contract. Historical prototype
commits remain evidence of the actual reviewed state, not certified releases.

## D049 — Scoped source identities and durable original admissions

The1dc1429 fix includes lab ID, database and schema in format-2 source scope and
enforces PostgreSQL's63-byte ASCII identifier limit before owner I/O. Thed70ce81
durable gate persists the original source receipt with the fresh forecast in one
transaction. Historical reads recover original identity and admission time;
current eligibility separately checks the original anchor and present bindings.
Existing ordinary book idempotency remains unchanged. Native shape controls deny
column-specific guard substitutions and extra indexes; capacity is reserved
before book mutation, and exact source bytes are checked after final writes.

## D050 — Guarded evaluation receipt persistence remains a separate boundary

Thefb81bb source evaluator resolves a fresh outcome and scores the actual stored
pair under one evidence/book/admission transaction. Strict exported receipts
require distinct candidates, a shared bounded sample and identical baseline
metrics. The guarded receipt itself is ephemeral. An uncertain reply can leave a
resolved book without recoverable original evaluation time or mission decision;
a later recomputed score cannot establish that guarded origin. No controller
completion or durable evaluation guarantee is inferred from this primitive.

## D051 — Source-sensitive controls use a declared numeric tolerance

Both final dispositions can pass with a source-independent fixed candidate set.
The real Seatbelt worker controls therefore also compare the ordered probability
vectors, including the negative source's deduplication. The initialfd43b3c exact
float assertion failed on the actual positive mean0.8000000000000002. Revision
7345d78 declares zero relative and1e-15 absolute tolerance, preserving exact
candidate count and order. Both native controls passed on each interpreter.
These public fixtures establish engineering behavior, not predictive skill.

## D052 — Vendor component advisories cannot be hidden by package feed silence

The locked Psycopg binary's OpenSSL3.5.9 falls in12 vendor Low advisory ranges.
Exact package-version public feeds returned no findings but missed a known
affected historical negative control, so their silence is not a clean result.
Saved PyPI/maintainer queries offered no published qualifying upgrade. Keep the
existing restricted laboratory profile, disclose uncertain local reachability,
make no exception and hold production. The local PostgreSQL18.7 server version
does not establish the binary wheel's libpq18.6 client version is18.7.

## D053 — Build preparation recovery before claiming resumable completion

The next opt-in v3 controller slice is preparation only: fresh forecast, source
admission and reservation-consuming mission checkpoint must commit together.
Standalone matching forecasts or admissions cannot be adopted as evidence of
that joint decision. Pending worker attempts must remain charged and cannot be
automatically redispatched after abandonment. Completion requires its own
durably recoverable evaluation and mission-disposition boundary. The existing
v2 controller and its ongoing soak retain their original, narrower semantics.

## D054 — Recover source completion from its original joint transaction

The v3 completion slice now commits source-bound outcome resolution, the full
original guarded evaluation receipt and the four terminal mission events in one
transaction. Reopening verifies the canonical seven-event packet and original
preparation/build identities. It cannot adopt a matching standalone resolution.
Historical recovery remains distinct from current source eligibility. This is
restricted laboratory durability, without independent custody or certification.
See the df8 completion and 91 CLI evidence packets.

## D055 — Strengthen early-boundary detectors without removing fallback guards

The three original mutation non-kills at fa3 are preserved. Later defenses
rejected both the ledger and queue mutations; the evidence test also accepted a
later denial. Their traces do not establish an unsafe committed production
state. Revision 8bf strengthens the existing tests at real write, transaction
state and new-operation admission boundaries. The original mutant tuples,
classifier and all runtime guards remain unchanged. The full core catalog now
records 32/32 killed at 8bf; the two PostgreSQL changes remain unexecuted until a
serial native lane is available. Do not retroactively relabel fa3 or infer a
native pass from a source review.

## D056 — Supply producer Git history to retained-evidence checks

The hosted 8bf job failed six source-auditor tests and thirteen fixture setups.
An exact depth-one clone reproduced those same cases; restoring history with
unchanged source, test and golden bytes passed all 39 focused cases. The auditor
needs original 91fd and 5e6 producer Git objects. Revision 057c918 changes only the
checkout history setting to fetch-depth 0; credentials remain unpersisted and the
auditor still fails closed without the caller-pinned objects. The subsequent
hosted run 46318284503 at 057c918 actually passed 1,193 tests and 32 core mutants;
that builder workflow is not independent assurance.

## D057 — Rebind the installed wheel before current-head CLI evidence

The first 2026-12-04 positive/negative CLI controls used an installed wheel with
13 of 28 runtime modules differing from current Git source. Their observed
dispositions were excluded from the current-head packet. An offline forced
project reinstall rebuilt the wheel; byte-for-byte SHA-256 comparison then
matched all 28 installed runtime files. Fresh native controls returned HELD and
NO_DISCOVERY with certification HELD, and their SQLite histories and source
identities are retained at `assurance/current-head-smoke-25615d5`. This corrects
the evidence binding, not the independently held assurance status.

## D058 — Admit the retained-evidence auditor to strict type checking

`tools/audit_laboratory_evidence.py` was excluded from the repository's mypy
file set and had20 strict type errors. Its validation now narrows parsed value
types explicitly, reads a registered selector's integer descriptor directly,
and separates the PostgreSQL lifecycle protocol version from unrelated string
state. The accepted/rejected audit contract was not relaxed. The focused
laboratory and source-evidence audit suites passed160 cases on each of Python
3.12 and3.14; Ruff and the expanded29-file mypy gate passed. This is builder
maintenance of a same-team auditor, not independent assurance.

## D059 — Type check the source laboratory control chain

The owned PostgreSQL harness, source soak controller, phased laboratory and
source-evidence auditor were outside the default strict mypy file set. The
controller now narrows optional subprocess pipes, registered selector file
descriptors, database rows and claimed job leases explicitly. This preserves
fail-closed behavior when a resource is absent. The phased runner checks for
a frozen forecast digest before constructing outcomes. All 33 configured files
pass strict mypy. The focused source/soak/phased suites passed 260 tests on each
of Python 3.12 and 3.14. At `df77a8e`, two real source-bound public synthetic
loops on separate owned PostgreSQL servers completed, and both offline audits
returned `CONSISTENT`; their retained bytes are in
`assurance/source-loop-df77a8e`. This remains builder evidence with held
certification.

## D060 — Include every first-party tool in the strict type gate

After the source laboratory chain entered mypy, a strict pass over all `tools`
found 20 remaining errors in three scripts. The AEGIS mutation probe now uses
the loaded module dictionary for its deliberate temporary backend replacement;
the PostgreSQL mutation runner types its variable-length catalog and report;
the phased soak narrows an optional database row and types its clock. The
default mypy scope is now `src` and all `tools`, totaling 48 checked Python
files. Ruff passes. The focused mutation, phased soak and reviewer capsule
suites passed 123 cases on Python 3.12 and, with native Seatbelt permission,
123 on Python 3.14. An initial unprivileged 3.14 attempt failed six capsule
tests at `sandbox-exec: sandbox_apply: Operation not permitted`; it was not
counted as a product pass. Neither run activates an AEGIS specialist.

## D061 — Keep the master-plan controls explicit during laboratory work

The existing `CONTROL_COVERAGE.md` already maps all 24 harness responsibilities,
16 security boundaries and 22 testing categories to source, tests and open
limits. A later, shorter matrix duplicated that authority and used less
conservative status labels, so it was withdrawn. The established matrix keeps
the full platform controls deferred despite bounded implemented laboratory
slices. Provider routing, workload identity, external secrets, protected
holdouts, qualified reviewer isolation, signed artifacts and independent
assurance remain open. This is a same-team engineering aid, not certification.

## D062 — Remove the expired historical source-soak cutoff

The source endurance driver still capped every run at November 30, 2026,
making a new source-bound run impossible on December 4. That date belonged to
one earlier campaign, not the enduring safety boundary. The driver now derives
an absolute UTC end from its bounded elapsed duration and takes the earlier
caller-supplied `--deadline-utc` when present. The offline auditor applies the
same rule. The maximum 13,200-second duration, 440-cycle cap, per-case cap,
two-control minimum and early refusal of an expired or insufficient deadline
remain enforced. Focused source-soak and evidence-audit suites passed 73 tests
per Python interpreter. Existing retained November campaign receipts carried
the explicit deadline, so their original scope remains identifiable.

## D063 — Retain the repaired endurance receipts at their producer pin

The repaired source soak was run on both supported Python interpreters at
`83d898c`, each against a separate fresh owned PostgreSQL server. Both returned
six alternating public synthetic controls, 144 resolved cases, normal server
reaping and a `CONSISTENT` offline source audit. The raw streams, lifecycle,
logs and audit outputs are retained under `assurance/source-endurance-83d898c`
with a 12-file hash manifest and same-team verifier. This does not change the
held live-data, reviewer or certification gates.

## D064 — Check retained source receipts in hosted CI

The branch-owned laboratory workflow now runs the two new source-loop and
source-endurance packet verifiers after its strict type gate. Their manifests
bind archive bytes, the original Git commit/tree and key public synthetic
control dispositions. Hosted success means those retained records remain
internally consistent with the repository objects; it is not independent
producer authentication, specialist review or certification.

## D065 — Negative-control the repaired UTC deadline rule

A copy of the Python 3.12 six-cycle source export had only its summary UTC
deadline moved one minute later. The stream and lifecycle stayed byte-identical;
the summary and heartbeat digests were recomputed to remain internally wrapped.
The offline source auditor exited 1 with `INCONSISTENT` at metadata validation.
The raw altered files, stderr, auditor output and exit code are bound in the
18-file `source-endurance-83d898c` packet. This proves that this specific
deadline tamper is detected, not general producer authentication.

## D066 — Retain a current-revision native unit receipt

The source-bound verification supervisor reran the full `unit` profile under
Python 3.14.4 at commit `a05c88b`, with the compatible installed macOS SDK
15.4. It observed child exit 0, 1,414 JUnit cases, no failures, errors or skips,
normal reaping, clean source before and after, and installed wheel byte
identity. Raw summary, JUnit, stdout and stderr are retained in
`assurance/native-unit-a05c88b`, with a four-file manifest and same-team
verifier. The branch workflow also checks this packet. This does not replace
PostgreSQL integration or independent assurance.

## D067 — Recheck selected PostgreSQL integration at a current pin

The version-3 source-bound `selected-postgres` profile ran serially under
Python 3.12.14 and 3.14.4 at commit `aa51591`. Each returned supervisor `PASS`,
child exit 0, **287 JUnit cases**, no failures, errors or skips, normal child
reaping, clean tracked source and installed runtime byte identity. The eight
raw summary/JUnit/log files are retained under
`assurance/current-postgres-profile-aa51591` with a same-team verifier now in
the hosted workflow. The earlier 44/44 PostgreSQL mutation packet remains at
its original pin; this profile does not silently rerun or replace it.

## D068 — Recheck the original PostgreSQL mutation catalog at a current pin

The unchanged 44-defect catalog ran after the tool typing work at commit
`3700a4a`, on one fresh owned PostgreSQL server. All 44 clean baselines passed;
all 44 planted defects were killed by the selected tests. The runner returned
`PASSED`, `PINNED_CLEAN`, unchanged source and normal server stop. Raw report,
process/JUnit receipts and lifecycle are retained in
`assurance/current-postgres-mutations-3700a4a`; its 444-file verifier is now
included in the branch workflow. This is builder mutation calibration only.

## D069 — Keep the private repository and use source-bound local checks

The GitHub repository remains private. GitHub Actions was observed failing
before job steps, with no job log exposed; the exact billing cause is not
proven by that observation. Making the repository public solely to seek free
hosted runner minutes would expose history and is not part of the authorized
engineering scope. The builder therefore uses the already available native
local verification profiles, retains exact-revision receipts and continues to
push only the implementation branch. Local results are not presented as hosted
CI or independent assurance.

## D070 — Require installed-wheel identity in the local replay

The first local replay command bound the workflow and verifier Git blobs but
could run its negative mission against a stale installed wheel. That could
produce a misleading green current-head result. The replay now calls the
existing source/wheel identity gate before any child verifier, records the
installed manifest, and fails closed when it differs. A focused stale-wheel
control confirms no verifier or mission starts on mismatch. At `0dcf15a`,
the two source-bound replays passed 85 retained verifiers and a fresh
`NO_DISCOVERY` mission each; the raw packet's rebound stale-wheel negative
control is detected. This closes one builder-proof gap, not reviewer custody.

## D071 — Recheck the complete native unit profile after the replay change

At `11a40fa`, the source-bound supervisor passed 1,474 unit tests on each of
Python 3.12 and 3.14 with no failures, errors or skips. Both installed wheels
matched all 29 runtime source files. Raw receipts and a same-team verifier
are retained in `assurance/native-unit-11a40fa`. No hosted CI or independent
AEGIS verdict is inferred from this result.

## D072 — Reopen the fresh negative mission ledger in local replay

The local replay previously accepted a correctly shaped `NO_DISCOVERY` JSON
without checking that the CLI persisted the mission. The supervisor now
reopens the fresh SQLite file, validates all seven hash-chained transitions,
compares their stages and terminal disposition with the packet, and records
the database digest. At `d8a1dc2`, both interpreters passed 89 retained
verifiers and one fresh negative mission. The retained packet includes both
SQLite files and a separate hash-chain verifier; four altered-packet controls
are rejected. This prevents one form of fake-green local evidence, while
independent execution and calibration remain held.

## D073 — Bind the negative packet to its exact persisted arbitration

The seven-stage ledger check did not yet compare the arbitration reason or
confirm that no work remained pending. The local replay now requires one
mission, zero pending rows, the exact `NO_DISCOVERY` arbitration content,
and a byte hash of the output packet. At `685e5a4`, both interpreters passed
91 retained verifiers and a fresh mission. The retained exact-pin verifier
checks both SQLite files and output packets; five altered-packet controls,
including a rebound different reason, are rejected. This is builder proof
only. It cannot replace independent review or protected holdout custody.

## D074 — Bind synthetic sports case hashes to exact supplied bytes

The first sports adapter accepted caller-provided source SHA fields. A closed,
size-bounded synthetic parser now computes each hash from the exact supplied
bytes before constructing the typed forecast sample. It rejects outcome
labels, duplicate keys, nonfinite values and malformed chronology. The
caller still controls those bytes; this is byte identity, not authenticated
producer provenance or license verification. At `c205f56`, focused tests
passed 21/21 per interpreter and the full native unit profile passed 1,484
cases per interpreter. The source-bound packet remains builder evidence.

## D075 — Exercise byte-bound sports intake through durable persistence

The earlier PostgreSQL sports control constructed typed cases with arbitrary
source hash claims. It now begins with two exact public synthetic source byte
documents, checks their computed hashes and follows the same freeze, owned
server restart, later resolution and named-baseline scoring path. At
`518adb0`, the focused native test passed and the selected source-bound
PostgreSQL profile passed 288 cases on each interpreter. The retained packet
is builder evidence only; source authenticity, licensing and independent
holdout ownership remain separate gates.

## D076 — Require a valid oversized document to detect the size-bound mutant

Five synthetic sports source mutants were added to the existing catalog. The
first full run at `8216127` killed 42/43; a mutant removing the per-source
size check survived because the oversized test input was also invalid JSON.
The detector now supplies an otherwise valid source document padded beyond
the 16 KiB limit. At `645e951`, all 43 clean baselines passed and all 43
mutants were killed. Both the failed first report and successful process
records are retained. The result calibrates builder tests; it does not
independently qualify the source importer or its producer.

## D077 — Rebuild a contaminated local Python 3.14 wheel environment

At `3e23676`, the first 3.14 local replay failed before any verifier when its
15-second installed-wheel probe timed out. Inspection found 29 unexpected
` 2.py` copies beside the expected 29 installed runtime modules. The owned,
ignored `.venv314` was recreated with Python 3.14.4 and the locked regular
wheel; its identity gate then returned 29 matching files. A fresh retry
passed 99 retained verifiers and a persisted negative mission, as did 3.12.
The failed preflight summary is retained in the packet. The duplicate-file
actor is unknown, so the gate must continue checking installed inventory
rather than treating a successful package-manager exit as sufficient proof.

## D078 — Expose the bounded source loop through one-attempt queue dispatch

The previous source command demonstrated direct preparation and completion,
while the durable queue composition existed only in an integration test. At
`105f29a`, the finite public synthetic command gained explicit `queued` mode
using the existing preparation and completion dispatchers, with one attempt
per job and no automatic retry. It keeps resolution labels and a fresh
per-mission HMAC key outside the queue. Two actual owned-PostgreSQL runs, one
per Python version, completed both positive and negative controls. The
offline auditor checks queue acknowledgements against the durable mission
packet and accepts both producer versions from either auditor interpreter.
The auditor uses the recorded producer runtime identity for the preparation
digest; recomputing with its own Python identity was a detected false
negative. The retained packet rejects rehashed queue tampering. These are
public same-team builder observations, not live discovery or certification.

## D079 — Pin the queued packet verifier to its producer source

The first queued packet verifier could run a later changed auditor. At
`9c0ec47`, it checks the exact 53 tool and runtime Python files in the
producer Git tree, rejects extra Python files in those import roots, and
bounds manifest/raw reads before running the offline auditor. Negative
controls detect modified auditor bytes, an import-shadow file and an
oversized receipt. The verifier still trusts the local Git binary, Python
interpreter, third-party libraries and host; it cannot sign or independently
certify the packet.

## D080 — Reject counterfeit evidence storage without repair

The evidence journal used `CREATE TABLE IF NOT EXISTS` and then trusted any
preexisting relations. At `1f99cb8`, both the journal and heads compare
bounded catalog snapshots with canonical temporary tables under the owned
schema lock. The check rejects changed columns, checks, indexes, access
grants, RLS, rules, triggers, inheritance, owner or relation type without
dropping or repairing existing data. The query limits catalog rows before
expanding expressions for comparison. Owned PostgreSQL tests passed 45/45
on each Python version, including preserved rows after rejection. A
database owner can still alter a relation after initialization; this is
fail-closed startup validation, not continuous attestation. The first full
unit run exposed two outdated clock-test storage stubs; the corrected
clock fixture and source-bound rerun at `1144498` passed 1,595 unit tests,
339 selected PostgreSQL tests and 101 workflow verifiers per interpreter.
The earlier failed receipt remains retained locally.

## D081 — Calibrate evidence table guards with owned PostgreSQL faults

Four new catalog mutations each remove one of the evidence table ACL,
column ACL, shape-comparison or trigger guards. Their matching owned
PostgreSQL tests killed all four in an isolated focused run. At clean pin
`a096338`, the full campaign killed 59/59 planted faults with unchanged
source and normal owned-server shutdown. The retained packet's verifier
passed and three altered-packet controls were rejected. This measures the
named builder-side detectors, not exhaustive attack resistance or
independent AEGIS qualification.

## D082 — Reject counterfeit forecast storage at startup

The forecast book previously accepted any preexisting `forecast_books`
relation after `CREATE TABLE IF NOT EXISTS`. At `cbf0b44`, its constructor
compares a bounded catalog snapshot with a canonical temporary table under
the existing schema lock and rejects changed type, owner, columns,
constraints, index, grants, RLS, rules, triggers or inheritance without
repair. Focused owned PostgreSQL tests passed 51/51 per interpreter,
including preserved stored rows. The first full unit run exposed four
stale mutation-catalog count assertions. At corrected pin `1dcf11c`,
both interpreters passed 1,596 unit tests, 356 selected PostgreSQL tests,
and 101 local replay verifiers. A malicious database owner can still
change the table after construction; forecast-specific mutation
calibration is pending.

## D083 — Calibrate forecast storage guards with owned PostgreSQL faults

Four forecast-book mutations each omit one table grant, column grant,
shape-comparison or trigger check. Matching owned PostgreSQL tests passed
as baselines and killed all four planted defects. At clean pin `1984a01`,
the full campaign killed 63/63 faults with unchanged source and normal
owned-server shutdown. The retained packet verifier passed and rejected
three altered packets. This calibrates named builder-side detectors only;
it does not establish independent review or production certification.

## D084 — Validate mission and admission storage on reopen

The mission ledger now compares its three owned persistent relations with
canonical temporary tables under the schema advisory lock. A partial
installation, counterfeit relation, changed grant, constraint, index or
foreign-key target fails closed without repairing existing rows. The
ledger's selected PostgreSQL tests passed 69/69 per interpreter. The
durable source-admission table now bounds catalog rows before expression
rendering, checks defaults, table and column grants and forced RLS, and
caps foreign-key and trigger reads. Its focused owned PostgreSQL tests
passed 35/35 per interpreter. Separate same-team read-only reviews found
no material defect in either patch. Both checks run at initialization;
a database owner can change a relation afterward.

## D085 — Keep mutation calibration aligned with the hardened template

Four ledger-table mutation cases were added. The first 67-case campaign
at `4df18a7` killed 66 cases and left the historical admission-index
case INCONCLUSIVE: its old mutation removed the entire index snapshot,
which the new canonical-template count rejected before the detector could
be measured. The calibration target was changed to skip only the index
comparison while retaining template validation. The clean-pin campaign
at `71ff5b5` killed 67/67 cases with unchanged source and normal owned
server shutdown. The retained packet verifier passed and rejected three
altered packets. This is builder-side detector calibration, not an
independent security verdict.

## D086 — Validate the shared schema marker before trusting storage owners

The shared laboratory schema previously accepted a `_genesis_owner` relation
that returned the expected row without checking actual schema ownership or
the marker's type and catalog shape. At `08343c2`, initialization now
checks schema owner and ACL, a persistent plain marker owned by the current
role, no RLS/rules/triggers/inheritance/indexes, bounded canonical column
and constraint shape, and exactly one expected row. The canonical temporary
marker comparison accounts for PostgreSQL's NOT NULL constraint entries.
The focused owned PostgreSQL ledger suite passed 85/85 on each Python
version, including counterfeit views, grants, owner changes, extra metadata
and row preservation after rejection. A separate same-team read-only review
found no material issue. This checks startup state; it does not prevent the
database owner from modifying objects afterward.

## D087 — Bound queue catalog work before comparing dispatch storage

The queue's prior catalog query rendered and sorted expressions before its
row limits, and the five-row constraint cap could hide relevant PostgreSQL
18 NOT NULL constraint entries. The queue now limits catalog rows in
materialized subqueries before expression rendering and sorting, bounds
returned expression text, asserts the owned server's canonical template
shape of 12 columns, 11 constraints and one index, then compares the full
observed shape. The focused owned PostgreSQL queue suite passed 37/37 on
both Python versions, including one extra CHECK, a large replacement CHECK
and preserved stored jobs after rejection. A same-team read-only review
found no material issue. This is startup validation and is bound to the
tested PostgreSQL catalog version; other major versions require compatibility
verification. The mutation catalog adds four marker and three queue
guards. The first full 74-case campaign at `616b763` killed 73/74: an
older marker-row detector used a malformed marker table, so the new shape
guard rejected the baseline before the row check could be measured. The
detector was retargeted to a canonical marker with a duplicate row.

## D088 — Retain failed native receipts and rerun exact source checks

At `616b763`, Python 3.12 passed the source-bound full 1,600-test unit
profile. The first Python 3.14 run failed one test because the test-only
SysV guard process timed out after two seconds. The single test passed in
isolation, then one full source-bound rerun passed 1,600/1,600 on Python
3.14. The first failure remains a nondeterminism signal and is retained
with the successful rerun; the test threshold was not relaxed. Both
selected PostgreSQL profile-v9 runs passed 485/485 and both local replay
lanes passed 101/101 verifiers with persisted synthetic `NO_DISCOVERY`.
At corrected mutation pin `d409806`, the full owned PostgreSQL campaign
killed 74/74 planted faults with normal server shutdown. These are
same-team builder checks, not independent assurance or certification.

## D089 — Reject counterfeit SQLite mission storage without repair

The offline mission ledger previously used `CREATE TABLE IF NOT EXISTS`
and then trusted any three preexisting same-name SQLite relations. At
`a82cc60`, initialization compares a bounded manifest of relevant
`sqlite_schema` objects, columns, indexes and foreign keys with a canonical
in-memory ledger within the same immediate transaction. It rejects partial
installation, counterfeit views, missing keys, added triggers/indexes or
changed columns without replacing stored rows. A brownfield regression
confirmed that prior valid DDL indentation remains accepted through
whitespace normalization; the canonical relation and PRAGMA checks still
apply. The focused ledger suite passed 64/64 on Python 3.12 and 3.14.
Separate same-team read-only reviews found no material issue. SQLite
parses schema before our bounded reads, and a same-user database owner can
change the file after startup; this is local startup validation, not
continuous attestation.

## D090 — Bound ledger catalog expression inputs before rendering

The PostgreSQL mission ledger already capped catalog row counts but could
call `pg_get_expr` on an oversized stored default, CHECK, index expression
or partial-index predicate before rejecting schema drift. At `ab79762`,
each path checks stored expression size before rendering and caps returned
text; CHECK ordering reuses the bounded selected expression. Four focused
owned PostgreSQL regressions demonstrate rejection and row preservation;
the ledger suite passed 89/89 per interpreter. A same-team read-only
review found no material correctness issue. `pg_column_size` bounds stored
bytes, not deparse CPU or expansion, so this is not a strict work bound.

Two planted SQLite ledger schema defects were added to the general mutation
catalog. The first default-sandbox campaign killed 47/49 and left two
native process controls INCONCLUSIVE. With native permissions, a clean-pin
run killed 49/49. The PostgreSQL catalog was retargeted for the ledger
column grant query and its clean-pin campaign killed 74/74. Both campaigns
are same-team calibration, not independent assurance.

## D091 — Bound evidence catalog expression inputs before rendering

At `ae899d0`, the PostgreSQL evidence journal and heads startup comparison
checks stored expression size before rendering defaults, CHECKs, index
expressions and predicates, and reuses the selected CHECK expression for
sorting. Four oversized-expression regressions assert guarded null output,
fail-closed reopen and preserved journal rows. The focused owned
PostgreSQL evidence suite passed 49/49 on each Python version. A same-team
read-only review found no material issue. Stored expression size does not
strictly bound deparse CPU or expansion; the database statement timeout
and returned-text cap remain relevant.

## D092 — Bound forecast catalog expression inputs before rendering

The PostgreSQL forecast book startup comparison checks stored expression
size before rendering defaults, CHECKs, index expressions and predicates.
Four oversized-expression regressions assert guarded null output,
fail-closed reopen and preservation of existing rows. Its focused
PostgreSQL suite passed 55/55 on Python 3.12 and 3.14. A same-team read-only
review found no material issue. This guard limits stored expression size,
not deparse CPU or output expansion for compact expressions.

## D093 — Bound retained payloads in the transient evidence ledger

The controller-owned in-memory evidence ledger now defaults to at most
4,096 records, 64 MiB of distinct tenant/source bytes and 64 MiB of retained
span quote bytes, including observation binding receipts. Callers can lower
these limits but cannot raise them beyond the hard ceilings. New records,
source bytes, transitions and bindings check their relevant budget before
storage changes. Repeated registrations of the same source within one tenant
reuse the stored bytes. Focused evidence and adjacent import/binding tests
passed 129/129 on each Python version; same-team read-only review found no
material bypass or partial insertion. Four new mutation controls target the
record, source and two quote guards. These limits bound retained payloads,
not exact Python process memory, temporary allocations or CPU time.

## D094 — Check JUnit case outcomes inside retained packets

A same-team packet review reproduced a false green in the 919 unit packet:
after inserting a failed testcase into JUnit and recomputing its outer
hashes, the verifier still accepted the unchanged zero-failure suite
counters. The current 919 unit, selected PostgreSQL and two mutation
packet verifiers now compare suite inventory and counters with actual
testcase outcomes. Each has a negative control that recomputes the packet
hashes around a contradictory JUnit file; the altered copy is rejected.
The earlier packets remain historical builder records with this known
self-check limitation. The corrected packet scripts do not add an
independent signer or lift the certification hold.

## D095 — Serialize in-memory evidence budget writes

The per-ledger retained-data caps require serialized writes. A same-team
adversarial review found that two concurrent callers could both pass the
pre-insert count or byte check before either updated it. A reentrant lock
now covers raw and derived insertion, observation binding, and transition
or invalidation writes. A two-thread regression holds a caller after its
pre-insert check and asserts only one write fits a one-record budget;
its scheduling deadline was widened after review to avoid a false green on
a busy host. Focused adjacent tests passed 130/130 on each Python version,
and owned PostgreSQL evidence integration passed 49/49 on each. This lock
protects one process-local ledger instance; it is not a distributed lock.

## D096 — Require an explicit controller decision for evidence expiry

The laboratory accepts a version-bound, aware expiry deadline only from the
controller capability and checks it against an injected trusted clock. At the
exact deadline, the source-backed root becomes `STALE` and transitive
dependents become `CONTESTED` under the ledger lock. Direct generic `STALE`
transitions and repeated expiry remain denied. PostgreSQL records the decision
time in a version 3 journal operation and replays it without consulting a new
clock; historical operations remain readable. This permits deterministic
controller-directed expiry, not automatic age or licensing policy. Focused
tests pass locally on Python 3.12 and 3.14; source-bound packet and independent
assurance results are tracked separately. Production is `NOT_CERTIFIED`.

## D097 — Treat local qualification readiness as receipt consistency only

The Block 20 tool compares four source-bound native profiles and both complete
mutation catalogs against one clean Git commit and tree. It recomputes child
JUnit outcomes and receipt hashes, rejects missing controls and skips, and
records the five runtime primitives as unqualified. A passing result is
`LOCAL_BUILDER_EVIDENCE_CONSISTENT`; independent reviewer, holdout, signer and
hosted CI gates remain `HELD`. A producer controlling the local host can forge
all these inputs, so this result cannot qualify a specialist or certify
production. The first exact-source run at `07dca91` checked 1,671 unit cases
and 500 selected PostgreSQL cases on each Python version, plus 57/57 and 77/77
mutation controls.

## D098 — Keep proposed specialist genomes separate from runtime authority

Block 21 records fifteen versioned behavioral templates and a strict,
immutable `DRAFT_UNQUALIFIED` specialist proposal contract. These are data,
not dispatchable agents. The module cannot mint `Principal` authority, and
the existing five-primitive runtime registry and digest remain unchanged.
Both version fields reject booleans and floats before Pydantic literal
coercion. Individual specialist implementation, qualification and hostile
regression are still required before any activation claim.

## D099 — Keep local claim overlap separate from novelty authority

The first Block 18/22 overlap slice indexes only explicit tenant-scoped
`SOURCE_REPORTED` spans and rereads matching current records before returning
an exact NFC-and-whitespace-normalized text overlap. References bind source
digest, record version and span. Stale, retracted and contested records cannot
support a match. A missing match returns `UNKNOWN`; all results keep novelty
`HELD`. This does not establish publication priority, semantic novelty or a
qualified prior-art search. The caller supplies a trusted reader and must
revalidate any returned reference in its own consequential transaction or
lock. The slice does not alter persisted challenge or completion contracts.

## D100 — Validate standalone Arbiter concerns against deterministic Adversary output

The standalone Arbiter previously accepted any nonempty `ChallengeResult`
with the same candidate count, even when its warnings came from a different
candidate set. It now accepts only the deterministic Adversary output for its
validated results with either synthetic setting. This preserves the existing
persisted challenge shape and valid source-completion replay. It blocks
arbitrary or contradictory warning text but does not cryptographically bind
the challenge to candidate identities when different sets produce identical
warning patterns. A versioned candidate digest and historical replay migration
would be required for that stronger guarantee.

## D101 — Cross-reference observations against current source digests

Block 22's bounded local cross-reference validates every supplied observation
against a source manifest and the current owner record, then compares its
statement with explicit same-tenant `SOURCE_REPORTED` spans. A match with the
observation's source digest is `SELF_ONLY`; an exact text match from a distinct
source digest is `OTHER_SOURCE_EXACT_TEXT_OVERLAP`; otherwise it is `UNKNOWN`.
The source refs are reread at evaluation time. Every receipt holds novelty.
The manifest's origin still requires gate authentication, and exact text
overlap is neither semantic corroboration nor a novelty finding.

## D102 — Bind synthetic sports history into the series receipt

Block 23's local synthetic comparator uses a fixed Laplace climatology made
only from rounds resolved before each later forecast. The first round builds
history and produces no score. Distinct cases, ordered cutoffs, complete prior
resolution and case-ID alignment are enforced. The receipt carries ordered
forecast and outcome hashes for every round, including history-only input;
this closes a same-team review gap where altered history identity could leave
the same baseline and scored-round receipt. All results remain unqualified
and held, with no predictive skill claim or live-data custody.
Receipt parsing also enforces round-count, score-count and input/score digest
consistency after a second read-only review found those fields could otherwise
be relabeled on a directly constructed receipt.
Three builder-side mutation controls exercise own-source revalidation, prior
resolution chronology and scored receipt inventory; they do not replace
independent examination.

## D103 — Score synthetic advertising responses without a lift claim

Block 24 adds a bounded, fully caller-supplied advertising calibration
fixture. Candidate response probabilities are frozen before claimed exposure
and compared with a named baseline only after later binary outcomes are
provided. A receipt carries the declared synthetic sample, frozen forecast
and outcomes, and rechecks their digests, chronology and score when parsed.
An equal-baseline negative control reports zero improvement. This is
descriptive laboratory scoring, not an estimate of causal advertising lift.
No platform data, randomized exposure, source custody or qualified specialist
is established. Results remain `UNQUALIFIED_LABORATORY` and `HELD`.

## D104 — Freeze a toy cross-domain offset before target labels

A provisional Block 25 laboratory experiment fits one offset from a fixed
three-value grid against resolved synthetic sports baseline cases, then
freezes adjusted synthetic advertising probabilities before target outcomes
are accepted. Source outcomes must precede the target forecast; case IDs are
disjoint, tenant scope matches, and plan parsing rederives the selected offset
and all source/target identities. Completion scores only the frozen target
and remains held. This tests the two-phase workflow and chronology; the toy
offset is not a claimed transferable mechanism or completion of Block 25.
Two planted-defect controls target chronology and offset relabeling.

## D105 — Recompute synthetic sports series scores on receipt parse

The Block 23 receipt previously validated round identities and score counts,
but a directly constructed receipt could change a reported climatology or
score while retaining those identities. At `d0cd403`, the bounded source
rounds are carried in the receipt and replayed on parse; both input identities
and calculated scores must match. A planted-defect check that omits score
replay is caught by the new regression. The change does not authenticate who
supplied the synthetic labels. Full unit profiles passed 1,725/1,725 on each
Python version, 68/68 general mutations were caught, 117/117 local workflow
verifiers passed, and selected PostgreSQL profile v10 passed 503/503 on each
Python version at this exact source pin. These remain builder results.

## D106 — Keep synthetic domain integration held and separately verifiable

The offline `integrated_lab` contract joins a prior-only sports series to a
toy cross-domain advertising freeze and completion. It retains the exact
source rounds, frozen plan, target receipt and their digests; direct parsing
replays their identities and scores. The fixed local demo publishes a
deterministic packet at a clean commit/tree with `NO_DISCOVERY` and `HELD`,
and a separate local verifier requires an out-of-band digest and replays the
packet against the same source. This is a mechanism test, not Block 26
completion. `observation_crossref` stays separate because these fixtures
have no authenticated source-manifest mapping.

The source formats are genuinely incompatible: sports case bytes and the
durable evidence owner's current `SyntheticSource` bytes have different
closed schemas, and their frozen sample/manifest digests differ. The next
durable domain step needs a versioned owner-issued sports binding with mixed
format replay and a domain-aware admission contract. Equal-looking caller
hashes do not establish that join. See `docs/DOMAIN_SOURCE_BINDING_PLAN.md`.

## D107 — Derive local domain checksums from exact bytes and bound replay time

The fixed integration demo previously carried arbitrary synthetic case hash
literals. It now constructs closed public sports and advertising case bytes,
parses each domain contract, and carries SHA-256 of the exact bytes. Changing
JSON whitespace changes the packet. This improves local fixture integrity but
does not issue an evidence-owner reference or establish source custody. The
replay runner's fresh negative mission timed out at a 30 second cap on Python
3.14; a direct isolated run completed in about 29 seconds. A tested 60 second
cap retains termination while allowing reasonable local startup variation.
The failed 30 second receipt is not passing evidence. At `9fb1667`, all five
source-bound local packet verifiers and 21 altered-packet controls passed;
qualification and certification remain held.

## D108 — Keep domain receipts separate from forecast authority

The in-memory evidence owner now issues held sports and advertising case
bindings only after reparsing its retained exact bytes under authority and
checking the complete source span. A sports domain manifest maps ordered
cases to current owner-issued bindings and keeps case, sample and manifest
digests distinct. Its checks are sequential and its mission label is still
caller supplied, so the manifest grants no forecast admission. The separate
PostgreSQL version 4 domain binding operation atomically journals raw source,
provenance, full-span reporting and binding, with mixed old/new replay and
exact owner receipt confirmation. Neither path changes the v1 Observation
format. A durable domain gate must bind mission authority and recheck all
sources during the eventual freeze transaction before Block 26 can advance.

## D109 — Preserve old mutation lineage while covering domain guards

The new domain importer and owner repeated three source snippets that older
mutation campaigns targeted by exact occurrence count. Those campaigns
reported inconclusive or failed before planting those defects; they did not
prove a survivor. The domain paths now express the equivalent checks with
distinct source anchors, preserving the original mutation catalog and its
lineage. Three appended detectors target domain duplicate issuance, importer
authority admission and committed receipt comparison. Catalog tests pass with
70 core and 79 PostgreSQL entries; full exact-revision mutation results must
be collected separately before readiness is claimed at the new head.

## D110 — Snapshot current domain cases under one owner transaction

The in-memory sports manifest checks each case separately, so a concurrent
retraction can invalidate its view between checks. A new PostgreSQL snapshot
uses one owner connection and `_load` replay under the tenant transaction lock,
then compares all ordered receipts against that replayed owner. It records the
evidence head, laboratory scope, and distinct sample and manifest digests.
The snapshot remains `HELD`: it is serializable, may become stale after the
transaction, and carries a caller-supplied mission label. The importer clock
is operator supplied. A later admission gate must repeat the owner check in
the same transaction as an independently authorized forecast freeze.

## D111 — Add a domain replay adjacency mutation detector

The version 4 domain binding replay enforces the same three-event adjacent
source prefix as the older Observation binding. An interleaved, self-consistent
journal negative test now exercises that rule, and an appended PostgreSQL
mutation removes only the domain adjacency check. It leaves the previous
mutation index lineage intact. A full 80-mutation campaign is required before
claiming this new detector is killed at an exact source revision.

## D112 — Keep domain forecast eligibility read-only until authority is durable

A controller-scoped sports planner can validate the current owner mapping,
chronology, unused forecast identity and frozen bundle under one PostgreSQL
transaction. Its typed output stays `HELD` and writes nothing. The current
mission and principal are controller-held assertions rather than independent
durable authorization, and the import clock is operator supplied. A future
admission gate must establish that authority, repeat all evidence checks and
freeze the forecast in one transaction, retain a bounded immutable admission
record, and confirm both records before returning success. A pre-admission
plan must never be reused as a capability or freshness grant.

## D113 — Issue held local mission grants in a separate owner ledger

The existing mission row stores a caller-supplied definition digest and cannot
prove issuer authorization. A separate owned PostgreSQL ledger now records a
bounded, immutable, typed mission/principal grant, with distinct retained
issue and revoke authorities. It checks table shape, owner, ACL and triggers
on construction/reopen; issue and revoke confirm exact results. Tenant and
mission transaction locks bound concurrent issuance and current use. A paired
revocation digest catches single-field corruption. Exact caller principal
validation blocks custom-equality impersonation before database use.

The issuer label, principal and clock are still local controller assertions.
The database owner could replace matching digests or clear both revocation
fields. A future domain forecast gate must require the exact same owned config
for grant, evidence and forecast, check the current grant under the same
transaction as source replay and freeze, and keep a fixed lock order. This
module alone grants no forecast admission or independent identity proof.

## D114 — Plant explicit domain authority defects

Six appended PostgreSQL mutations remove the held planner's `EXPERIMENT`
authorization, the durable snapshot's owner-authority precheck, the grant's
principal comparison, its revocation digest check, the full grant mission
comparison, and the grant issuance chronology check. Their negative tests
and mutation catalog collection pass locally. The full
86-mutation campaign must be run at a clean final source pin before claiming
these defects were caught in an executed campaign.

## D115 — Require the current local grant for held domain planning

The held domain planner now requires the exact same owned PostgreSQL config
object and schema for mission grants, evidence and forecast storage. On one
connection it checks the current grant first, then replays source evidence,
then inspects the unused forecast identity. It compares the complete grant
Mission and Principal to controller-held values, rejects a grant issued after
the proposed forecast time, and retains the grant body and digest as audit
identity. Concurrent revocation and retraction are blocked by their respective
transaction locks while the plan is assembled. The plan remains `HELD` and
writes no forecast or admission. Its serialized grant is not a capability.
External issuer authentication, actual source custody and the same-transaction
immutable admission write remain open.

## D116 — Repair mutation detectors that only tested redundant denial

The first 86-defect PostgreSQL run at `16ecd22` caught 83 and left three
survivors. The planner permission and grant chronology tests observed only a
final denial, which another guard supplied after the target check was removed.
The snapshot pre-I/O test's zero-argument monkeypatch caused a `TypeError`
that its subject caught as an expected denial. The tests now assert the
specific pre-I/O and pre-output boundaries with correctly bound test hooks.
The failed campaign remains inconclusive. A new clean-source mutation run is
required before claiming all six new domain authority defects are caught.
A simultaneous 3.14 unit run failed one deadline-sensitive test while four
heavy lanes overlapped; that run is not passing evidence and will be repeated
without competing lanes.

## D117 — Retain a restored, source-bound local checkpoint

At source `dcf49dbc`, the corrected 3.14 unit profile passed without competing
heavy lanes, and the repaired PostgreSQL mutation campaign killed 86/86
planted faults. The installed-wheel unit profile passed 1,816 tests and the
selected PostgreSQL profile passed 555 tests on each Python 3.12 and 3.14.
The 70/70 general mutation campaign and both 117/117 replay runs also passed.
Five retained packet verifiers accepted the exact packets and rejected 21
altered controls. The evidence-only commit `7d60a72` and its complete local
Git bundle were restored in a separate checkout, where the five packet
verifiers and their negative controls passed again. These checks establish
same-team local consistency, not independent execution, source custody,
specialist qualification or certification. The original AEGIS v4 66/68
mutation result and its two survivors remain separate outstanding evidence.

## D118 — Prepare domain admission storage without granting admission

A closed held record can retain the full local grant, distinct sample and
manifest digests, current owner mapping, evidence head and frozen forecast.
Its PostgreSQL scaffold validates the owned table shape and reads bounded,
canonical historical rows. It exposes no insert method. The table has no
database immutability guard, so this is preparatory storage rather than a
durable admission or trustworthy audit trail. The future guarded writer must
add that boundary and construct its record from fresh grant/evidence/forecast
checks in the same transaction. Two new planted defects target table shape
and body-bound enforcement; their execution result must be recorded at an
exact clean source revision before any mutation claim is made.

## D119 — Write held domain admission in one PostgreSQL transaction

The preparatory table is superseded by an additive version 2 table with an
exact forecast-book foreign key and an immutable update/delete/truncate
guard. The controller repeats current grant, ordered evidence, chronology,
forecast vacancy and authorization inside the same transaction that freezes
the forecast and writes the held admission receipt. It checks readback and
time again before commit. A lost commit acknowledgment is an unknown outcome
requiring exact historical reconciliation. No automatic retry or promotion
from `HELD` follows. The version 1 table remains untouched. This is a local
builder boundary, not independent source custody or certification.

## D120 — Allow only the expected foreign-key triggers on forecast reopen

The version 2 admission foreign key creates two PostgreSQL internal triggers
on the forecast parent. The forecast book's prior blanket no-trigger check
therefore rejected its own valid installation. Reopen now accepts precisely
the enabled internal row-level DELETE and UPDATE guards attached to the
verified admission foreign key, and still denies an extra user trigger. A
native PostgreSQL regression covers both the valid reopen and injected
trigger rejection. The planted trigger defect was retargeted to this check.

## D121 — Keep specialist preflight separate from activation

A local preflight binds each of the five primitive definitions, singular task,
one capability, principal scope and check time to the current registry. Its
only outcomes are `NOT_DISPATCHED`, `UNQUALIFIED_LABORATORY` and `HELD`.
It performs no worker dispatch or qualification. Full Crew and Red Team
activation, isolated answers and independent signer evidence remain open.

## D122 — Treat historical admission as audit-only

An immutable held admission can outlive its grant or source bindings.
`current_use` therefore requires the caller's exact expected receipt and
digest and rechecks the current grant, replayed evidence manifest, frozen
forecast and stored admission in one transaction. It takes locks in grant,
evidence, forecast, admission order. Native tests cover revocation, source
retraction and the competing retraction lock sequence. The returned HELD
receipt is a point-in-time local observation, never a transferable capability
or qualification. Historical reads alone cannot authorize current use.

## D123 — Repair the empty-body mutation detector's parent fixture

The first 90-defect PostgreSQL campaign at source `2118714` caught 89 and
classified the empty-body mutation as inconclusive. Its test expected a body
constraint failure, but the new admission foreign key rejected the same row
first because the forecast parent was absent. The detector now inserts a
parent forecast before probing the malformed admission row, so the body
constraint is the deciding control. The failed campaign remains recorded;
only a new exact-revision run can establish a caught mutation.

## D124 — Bind both historical sports admissions to one synthetic transfer

The version 1 deterministic integrated packet remains unchanged. A separate
version 2 local sidecar admits both public-synthetic sports rounds under their
own missions and pre-cutoff controller clocks, then requires their exact
ordered samples and frozen forecasts in the existing integrated plan. It
retains the two full HELD admission receipts and full integrated plan/result
under a 256 KiB cap. A separate verifier replays the typed bodies, fixed
fixture, order and digests with altered controls. The first admission is
historical by the time the second source is imported; neither admission is
claimed to remain current at advertising transfer time. The local synthetic
outcomes are not admitted source evidence, and the transfer remains a
`NO_DISCOVERY` mechanism check.

## D125 — Bind the database identity in the v2 structural verifier

Read-only hostile review found that the version 2 verifier compared each
admission's lab and schema to the packet but omitted the database name. A
forged second receipt with a different database and recomputed digest could
have passed structural replay. The producer now emits the owned database
identity; the verifier requires both receipts to match it. A negative control
changes the second receipt's database and recomputes its digest. The same
review found malformed internal identity arguments could raise raw `TypeError`
before I/O; both sidecar entry points now deny these with `DemoDenied`, and a
test proves they do not open a database connection.

## D126 — Give the owned restore test an explicit hosted job

The default hosted pytest command collects only `tests/`; the new
`integration/postgres/` restore test was therefore absent from its passing
denominator. A separate macOS job builds PostgreSQL 18.7 from a fixed official
source SHA-256, checks archive members before extraction, hashes the installed
server and restore utilities, and names the integration files explicitly.
The main laboratory timeout was raised from 15 to 30 minutes after a run
ended at its former limit without test logs. A successful restore job is
builder evidence for that exact commit, not a full workflow pass or release
authority.

## D127 — Record a laboratory schema baseline before migrations

The current runtime initializes 12 PostgreSQL tables across eight modules.
A version-1 laboratory fingerprint captures their catalog and detects a
deliberate column change. This gives schema drift a failing check while the
versioned migration lineage is designed. It does not perform an upgrade or
prove fresh-versus-upgraded convergence; production migration readiness
remains held.

## D128 — Keep Crew advisory findings below certification authority

The bounded data, supply-chain and test-verification roles used detached
clones and exact subject SHAs. Their clean clones lacked independently
controlled PostgreSQL binaries or a complete test environment, and their
roles were uncalibrated. Their static findings can drive fixes, including
the missing archive-utility hash check, but cannot certify this builder's
implementation. The pinned AEGIS repository and independent signer remain
outside this worktree's authority.

## D129 — Resume committed legacy Adversary stages without new worker execution

A bounded AEGIS reliability reproduction found that an interruption after
CHALLENGED or ARBITRATED committed caused the legacy Controller to append a
conflicting stage and fail. The Controller now reads the committed challenge,
validates its typed concerns and recomputes the deterministic trusted
arbitration before completing replay. It does not relaunch the isolated
Adversary for those stages. The builder's full 1,964-test Python 3.12 suite
passed at `168b116`; the advisory reliability role reproduced both repair
paths with builder-supplied dependencies. A true SIGKILL, protected-test
approval and independent custody remain open.

## D130 — Serialize hosted PostgreSQL integration after core checks

At `8816bf1`, the hosted core job passed 1,951 tests and 76/76 mutations,
but the PostgreSQL job was canceled while queued for 15 minutes. The workflow
at `1128a9b` schedules PostgreSQL after the core job with `needs` and uses
`!cancelled()` so a core failure still allows PostgreSQL diagnostics. This
scheduling change awaits a hosted run; the `8816bf1` overall workflow is not
a pass.

## D131 — Fingerprint schema-level access in the owned baseline

The bounded AEGIS data role found that the fresh-catalog fingerprint omitted
namespace ACLs, policies and default privileges while describing ACL coverage
broadly. The collector now includes schema owner/ACL, policies and schema
default privileges. An owned PostgreSQL negative control grants PUBLIC usage
on the schema after a separate column drift and requires a second digest
change. The observed fresh baseline digest is
`5d5ce4da8bfea0c5c0c7cb8d7a4ea17dcdc73e2c4035b5ec18dc915c6095fd18`.
The local test passed on Python 3.12 and 3.14. This remains a fresh-install
laboratory baseline; versioned migrations and upgrade convergence remain open.

## D132 — Probe Unix socket denial under the worker's allowed path

The existing Seatbelt profile denied network operations but startup proof only
exercised loopback TCP. At `900b18f`, self-test now binds a harmless Unix-domain
listener under the worker's allowed scratch directory, proves parent
reachability, then requires the sandboxed child connect to fail with
`PermissionError`. This tests the active policy rather than relying on an
excluded filesystem path. Local isolation tests passed 29/29 on Python 3.12
and 3.14; bounded AEGIS security and test-verification roles reproduced the
probe and killed a false-success mutation. Neither role was calibrated or held
independent dependency custody. This local control does not establish
independently owned hidden holdouts.

## D133 — Rehearse one pinned additive PostgreSQL upgrade

The owned historical test at `95997a7` exports source from commit
`2118714db631a3a8ebf912f8d45dc6600b44502f` and tree
`16d7257c208739516c8baaad1a1cb591d88bad49`, initializes its 11-table
schema in a separate process, retains one mission row, and runs the current
12-table initializers twice. It compares the complete catalog with a fresh
current installation and verifies the row survived. That rehearsal exposed
that the current forecast-book validator omitted the source-admission foreign
key triggers on complete-schema reopen. The validator now accounts for all
three admission relations and still rejects extra triggers. Focused forecast
and schema tests passed 60/60 on both local Python versions; the expanded
owned restore/lineage/upgrade selection passed 4/4 on each. The hosted
PostgreSQL job fetches full Git history for the pinned historical object and
collects the new case explicitly. General versioned migrations, rollback and
production upgrade compatibility remain open.

## D134 — Bind archived startup proof requirements to source ancestry

The new Unix socket canary caused the source evidence auditor to reject
retained packets produced before its introduction. The auditor now verifies
the packet's exact source commit and tree, then uses Git ancestry from
`900b18f8275a0143f53a89cbed88ed4404a68004` to require the Unix proof
for current and descendant producers. Historical producers retain their
original startup contract. The current producer and compact projection still
require the Unix check by default. All 117 archived verifier commands named
by the workflow passed after this change, and 79 focused source evidence and
CLI tests passed. This is compatibility for authenticated historical evidence,
not a waiver for new packets.

## D135 — Sanitize caller-controlled evaluation sequences

The local evaluator accepts a `Sequence` of typed cases. A caller-defined
sequence can raise from `__len__`, `__iter__`, or `__next__`; those ordinary
exceptions previously escaped with caller text. The evaluator now returns a
generic `EvaluationError` at those boundaries, leaves process interrupts
uncaught, and rejects a reported length that differs from the observed case
count. Focused hostile-sequence tests passed on Python 3.12 and 3.14. This
narrows local failure semantics; it does not provide an independently owned
sealed holdout.

## D136 — Retain separate hosted runners for core and PostgreSQL checks

Two dependent `postgres-restore` jobs were canceled after queuing without
executing tests, while their predecessor core jobs passed. The cancellation
cause is not established by the available run record. A one-runner workaround
was implemented locally and passed `actionlint`, but bounded AEGIS supply
review identified that PostgreSQL would inherit a mutable runner after core
tests. A second checkout does not restore toolchain or machine isolation.
The workaround was reversed before push. The hosted PostgreSQL gap remains
open until the separate clean job produces evidence; local PostgreSQL tests
are reported at their own exact source revision.

Hosted run `49895524943` at `f7fade3` subsequently completed both separate
jobs successfully. The core artifact reports 1,978 tests with no
failures/errors/skips and 76/76 planted mutations caught. The PostgreSQL
artifact reports four selected tests with no failures/errors/skips and retains
the pinned 18.7 source and six binary hashes. This closes the current hosted
builder CI gap at that revision; it does not close production migration or
independent assurance gates.

## D137 — Expand the pinned upgrade rehearsal's retained data

The first historical PostgreSQL rehearsal checked one `missions` row only.
The pinned old runtime now writes one `missions`, `events`, `pending`, and
`jobs` row, including the old foreign-key relationships. The owned test
checks exact counts and canonical full-row content SHA-256 digests before
and after two current initializer passes, then still compares upgraded and
fresh catalog fingerprints. Focused owned tests passed on Python 3.12 and
3.14. A second owned test changes one retained mission value and deletes the
retained job, requiring the digest and count detectors to react. Both focused
tests passed on each interpreter. This is one representative old revision and
four tables; a versioned production migration system, wider data retention
and rollback remain open.

## D138 — Test rerun after one interrupted laboratory initializer

The pinned old schema has eleven tables and the current initializer adds
`advertising_admissions_v1`. An owned PostgreSQL regression now injects an
explicit failure at that initializer, after earlier initializers have run.
It checks that the new table is still absent and all four retained row
digests are unchanged, then restores the initializer, reruns twice, and
compares the recovered catalog to a fresh current installation. The three
historical upgrade tests passed on local Python 3.12 and 3.14. This tests
one controlled failure boundary and rerun; it does not prove crash recovery
at every initializer, atomic upgrade, rollback, or versioned migrations.

## D139 — Preserve the source packet's Synthesizer capture contract

The source preparation path now dispatches isolated Scout and Synthesizer
workers on the same sandbox. The source laboratory's generic worker observer
recorded both, while its validator and archived packet auditor require exactly
one Synthesizer worker and its startup proof. A clean committed laboratory
run with a matching installed wheel stopped at that invariant after starting
and reaping its owned PostgreSQL server. The observer now delegates every
sandbox call but retains only the `synthesize` request and its immediately
preceding startup in the existing packet shape. A focused Scout-then-
Synthesizer negative control checks both calls execute, only synthesis is
recorded, and Scout exceptions propagate. This repair does not add a runtime
trace or qualification for Scout or the other primitives.

## D140 — Interpret only exact historical registry definitions in source audits

The source packet auditor initially rejected a completed packet at the
source-identity stage because it recognized only the original five-role
registry blob. The registry later changed twice: the Adversary artifact became
the isolated challenge worker, then its task description was narrowed. The
auditor now maps each of those three exact Git-verified registry blob hashes
to its own fixed definition tuple and reconstructs the digest using artifact
hashes from the same pinned tree. An unknown registry hash or missing artifact
still fails closed. The current two-cycle synthetic packet and one retained
older packet both passed the offline consistency audit. This checks unsigned
packet structure and source binding, not independent execution or certification.
