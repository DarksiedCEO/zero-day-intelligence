# Versioned label-free phased controller — implementation design

Design source: `d9f95171ffc528ac08f29e0a60419f33776e034d`, tree
`e401ab0be218eee11c7fbc93c8ffd5144be47d30`. Restricted offline laboratory only.
Producer `/root/week_one_acceptance_map`; design advisory, not implementation,
execution evidence, independent assurance or certification.

## Scope and ownership

Add `src/zero_day/phased_controller.py` with `PhasedController`. Keep existing
`Controller.run`, legacy `IntelligencePacket` schema1, `Ledger.ORDER` and persisted
stage semantics unchanged. New API is PostgreSQL-only initially, because the
existing book is PostgreSQL-only. Require `PostgresLedger` and
`PostgresForecastBook` in the same exact `PostgresConfig` and schema; reject
configuration/schema mismatch before mission mutation. Do not add a SQLite book,
another table, FROZEN global stage, a parallel score implementation or a new
evidence promotion authority.

Canonical existing owners remain:

- `Ledger`/`PostgresLedger`: mission definition, lock, ordered stages, durable
  reservation and append/readback/rollback semantics.
- `PostgresForecastBook`: immutable freeze/resolution, role checks, scope,
  timestamps and durable confirmation.
- `IsolatedSynthesizer`: startup proof, sandbox staging, bounded closed worker
  envelope and provenance validation.
- `evaluation.evaluate` via `book.score`: all arithmetic.
- `primitives.adversary` and `primitives.arbitrate`: challenge/disposition.

The controller remains trusted and owns every role object. This change reduces
accidental early label access; it does not create an independent sealed holdout.

## Typed API

All new contracts use strict/frozen/extra-forbid and nested-instance revalidation,
with exact integer version checks. Revalidate inputs at each entry rather than
trusting unchecked model copies. Use UTC canonicalization for all newly persisted
timestamps, following forecast format2; reject nonrepresentable UTC instants.

```python
class PreparationRequest(StrictModel):
    format_version: Literal[2] = 2  # new phased request, not legacy packet/book
    mission: Mission
    observations: tuple[Observation, ...]  # 1..64, unique IDs
    dataset_sha256: Digest
    baseline_name: Identifier
    baseline: tuple[CaseProbability, ...]  # 1..4096, sorted unique IDs
    synthetic: Literal[True] = True

class CompletionRequest(StrictModel):
    format_version: Literal[2] = 2
    preparation: PreparationRequest
    outcomes: OutcomeBundle

class PreparationReceipt(StrictModel):
    schema_version: Literal[1] = 1
    status: Literal["FROZEN", "HELD", "FAILED"]
    reason: str
    tenant_id: Identifier
    mission_id: Identifier
    definition_sha256: Digest
    forecast_sha256: Digest | None
    stage_history: tuple[str, ...]
    ledger_head_sha256: Digest | None
    qualification: Literal["UNQUALIFIED_LABORATORY"]
    certification: Literal["HELD"]

class PhasedIntelligencePacket(StrictModel):
    schema_version: Literal[2] = 2
    # Same identity/runtime/source/stage reporting fields as legacy packet;
    # baseline_id is actual frozen baseline_name, not the legacy fixed literal.
    forecast_sha256: Digest | None
    outcomes_sha256: Digest | None
    # CandidateResult tuples and concerns from existing primitive owner.
    # qualification/certification/synthetic/adapter remain fixed laboratory labels.

class PhasedController:
    def __init__(self, ledger: PostgresLedger, book: PostgresForecastBook,
                 sandbox: SandboxRunner, *,
                 submission_authority: SubmissionAuthority,
                 resolution_authority: ResolutionAuthority,
                 scoring_authority: ScoringAuthority,
                 clock: Callable[[], datetime] = trusted_utc_now): ...
    def prepare(self, request: PreparationRequest, *,
                principals: Mapping[Capability, Principal]) -> PreparationReceipt: ...
    def complete(self, request: CompletionRequest, *,
                 principals: Mapping[Capability, Principal]) -> PhasedIntelligencePacket: ...
```

The constructor's authorities are explicit trusted injection, never read from
requests/workers. Book exact-instance checks remain decisive. Do not let this API
manufacture grants or fall back to a mock/unsandboxed synthesizer. The request
contains no `EvaluationCase`, outcome, resolution timestamp, score or evidence
classification. Extra labels anywhere in the defined envelope are rejected.

`dataset_sha256` is a trusted importer-supplied dataset identity, not proof of
source truth, license or independent ownership. Do not infer such proof from
its valid width or cross-check all observation source hashes against it: one
dataset can legitimately comprise multiple observation sources. A future
source-byte importer can verify provenance through the existing evidence owner.

Set an explicit serialized preparation bound (e.g.4MiB) plus existing shape
bounds; reject before constructing large derived candidate cross-products. The
full generated bundle remains subject to the book's 4MiB cap. Persist hypotheses
and metadata only in SYNTHESIZED so its1MiB event cap remains practical.

## Label-free mission identity

Compute SHA-256 of canonical JSON containing:

```text
profile = "zero-day-phased-public-synthetic-v2"
runtime_id
code_digest()              # existing full runtime owner
registry_digest()          # existing primitive inventory owner
persistence_backend = "postgresql-laboratory"
normalized PreparationRequest
```

This definition binds the mission, cutoff, observations, dataset identity,
baseline identity/cases/probabilities, budgets, code/runtime and profile version.
It excludes outcome content and all clock observations sampled during execution.
Changing any bound field conflicts via existing `ledger.register`.

Call `ledger.register(..., max_steps=request.mission.max_steps)` under the mission
lock in both methods. An unprepared completion may create only an empty bounded
registration; return HELD/not_prepared without executing work. This avoids a
second SQL owner just to inspect the private definition header. Repeated identical
registration is already validated/idempotent. No automatic prepare-on-complete.

Legacy and phased APIs use the same tenant/mission namespace. Different profile
digests intentionally conflict; caller must choose a fresh mission ID. No attempt
is made to reinterpret/migrate legacy label-containing definitions or experimental
forecast format1. This is an explicit compatibility hold, not lost history.

## Clock and authorization discipline

The controller clock defaults to actual UTC; injection exists for controlled
tests only and is not worker input. Each method samples fresh time, requires
aware representable UTC, and rejects backwards movement within that invocation.
Compare exact instants, not lexicographic strings.

- Prepare requires OBSERVE, SYNTHESIZE and EXPERIMENT at entry. Re-authorize
  immediately before observation stage, immediately before durable synth
  reservation/dispatch, and at fresh time immediately before book submission.
- Complete requires EXPERIMENT, CHALLENGE and ARBITRATE at entry. Re-authorize
  before resolve/score, challenge and arbitrate respectively. This also applies
  to replay: an expired caller cannot retrieve a cached result by bypassing
  current authorization.
- Do not reuse prepare's pre-cutoff `now` during completion or after synthesis.
  A capability that expires during synthesis cannot authorize freeze. Persisted
  ambiguous worker reservation is not permission for an automatic retry.

Do not append failure records on initial denied authorization; unauthenticated
requests must not terminate someone else's mission. Existing generated principals
remain local operator fixtures, not authenticated production identities.

## Prepare algorithm

Use `ledger.exclusive(tenant, mission)` around the entire method. Validate the
request and grants, compute definition, register, read validated history and
pending reservation. Parse payloads through typed contracts, checking that counts,
IDs and scope match the current definition. Do not assume a valid chain implies
valid application payload semantics.

1. Empty mission: if cutoff has already passed, return HELD/freeze_deadline_missed
   without dispatch. Otherwise append STARTED with profile/adapter/definition
   metadata and run Scout under its grant; append SCOUTED with actual count/source
   identities. On retry reuse validated saved stages rather than execute them.
2. Pending synth reservation: finalize it as FAILED/abandoned_execution using the
   already charged slot, return FAILED, never launch worker again. Terminal
   FAILED/UNKNOWN states replay their conservative recorded outcome/reason.
3. Missing SYNTHESIZED: capacity/reserve via canonical ledger, call mandatory
   `IsolatedSynthesizer.synthesize`, then immediately sample fresh clock. Append
   SYNTHESIZED with hypotheses and canonical `forecast_at` equal to this sample.
   This timestamp is the trusted time the candidate values became fixed, not the
   earlier method start. The worker cannot set it. Retain worker diagnostics only
   without outcomes/role objects. If worker failed/unavailable, preserve existing
   conservative failure semantics and no fallback.
4. Saved SYNTHESIZED: reconstruct candidate forecasts from saved hypotheses,
   saved forecast_at, definition-bound baseline/dataset/cutoff. No worker call.
   Each hypothesis produces scalar probability for every baseline case (exactly
   existing experiment semantics), preserving hypothesis IDs and ordering.
   If saved forecast_at itself exceeds cutoff, take the missed-deadline hold
   before constructing FrozenForecastBundle, whose contract correctly rejects
   that time ordering. Never convert this known hold into a generic uncaught
   model-validation exception.
5. Read book freeze **before attempting submission**. If present, require exact
   canonical bundle equality and digest to reconstructed expected bundle. An
   existing legitimate freeze remains valid after cutoff; return FROZEN without
   calling submit again. This check is necessary because book.submit deliberately
   rejects even identical requests after cutoff.
6. If truly absent, freshly authorize/sample time; submit only if
   `forecast_at <= now <= cutoff`. Outside that window, never backdate, mutate
   cutoff or resynthesize. Persist FAILED with reason freeze_deadline_missed if
   the current nonterminal chain has room, and return receipt HELD. If budget
   prevents terminal append, retain the actual tail and report the condition.
7. Submit using book's existing transaction, then read back/compare expected
   immutable freeze. Return FROZEN with actual digest/head/history, never claim
   unresolvedness: preparation may be called after a completed resolution, and
   the forecast-only read intentionally does not inspect labels.

No HELD ledger stage is appended merely while waiting for outcomes. That stage
is terminal and valid only after ARBITRATED. Existing global stage order stays
unchanged. For a missed freeze deadline, a FAILED stage with explicit conservative
HELD output reason follows existing sandbox-failure precedent; document this
mapping rather than weakening the ledger transition owner.

### One necessary book API refinement

Current `book.frozen()` catches absence and other validation failures as the same
`ForecastBookDenied`. Safe preparation cannot catch that base class and assume an
empty book: corruption would become repair/overwrite intent.

Add `ForecastBookMissing(ForecastBookDenied)` in `forecast_book.py`. Raise it only
when `_load(...,include_outcomes=False)` returns None in `frozen()`, preserve it
through the exception ladder, and leave all other denial/corruption behavior
unchanged. Existing callers catching the base remain compatible. Alternatively,
an explicit `find_frozen()->FrozenForecastBundle|None` implemented in the book
owner is equivalent; choose exactly one, not two APIs. New controller catches only
the missing sentinel. No direct book-table SQL in the controller.

## Complete algorithm

Require caller to supply the original typed PreparationRequest plus a complete
OutcomeBundle. There is no polling thread or automatic retry. Hold the same
mission exclusive lock and freshly authorize. Revalidate both contracts, bind
definition with register and read validated history.

An existing FAILED/UNKNOWN terminal or abandoned pending reservation is a
failure-replay path: return the conservative recorded failure without accepting
new outcomes into the book. The resolve-before-cache rule below applies to
successful HELD/NO_DISCOVERY replay and saved experimentation results; it is not
permission to resolve an already aborted mission.

1. Require saved SYNTHESIZED and an actual matching immutable book freeze.
   Reconstruct/compare the bundle exactly as preparation does. Missing/corrupt
   freeze is HELD/FAILED respectively; completion cannot freeze or dispatch.
2. Validate outcomes against expected tenant/mission/sample/forecast digest and
   current clock via existing book semantics. **Call `book.resolve(outcomes,
   authority=resolution, now=fresh_now)` before returning any cached terminal
   packet or trusting saved EXPERIMENTED.** This both validates chronology and
   compares a repeated resolution with already stored content. A changed outcome,
   timestamp, scope, extra/partial sample or forecast digest must conflict/deny
   instead of receiving a cached success.
3. Read `book.score` and bind receipt.forecast_sha256/outcomes_sha256/baseline_name
   to expected request and outcome_digest. For an existing EXPERIMENTED payload,
   also require exact saved result/digest equality to current receipt before
   resuming/replaying. Do not assume old packet lineage covers new supplied labels.
4. Convert receipt scores using the existing type:

   ```python
   results = tuple(CandidateResult(hypothesis_id=s.candidate_id,
                                   summary=s.summary)
                   for s in receipt.scores)
   ```

   No duplicated scoring formula. If EXPERIMENTED absent, append it with results,
   forecast_sha256/outcomes_sha256 and baseline_name. Exact book receipt identity
   is enough; don't store all outcomes again in ledger payload.
5. Under fresh CHALLENGE authorization run existing adversary(results,synthetic=True)
   and append CHALLENGED, or validate/reuse the saved result. Under fresh ARBITRATE
   authorization run existing arbitrate and append ARBITRATED, or validate/reuse
   it. Never append an earlier stage when later saved stages already exist.
6. Append actual HELD or NO_DISCOVERY terminal via existing stage owner. Build
   schema2 packet from validated saved history and current receipt. All outcomes
   retain certification HELD and UNQUALIFIED_LABORATORY.

Book resolution and stage append are separate transactions. Do not pretend they
are atomic or add distributed transaction state. On restart, the immutable book
and idempotent ledger provide convergence. If a completion crashes after resolve
but before EXPERIMENTED, rerun the same resolve (idempotent only exact content),
score deterministically and append missing stages. If it crashes after any later
stage, validate persisted payloads and append only the remaining suffix.

## Crash-window decision table

| Last durable state / interruption | Next prepare | Next complete |
| --- | --- | --- |
| No stages / before dispatch | Start bounded prepare if still timely | HELD/not_prepared; no worker/book write |
| STARTED only | Reuse start; Scout then reserve | HELD/not_prepared |
| SCOUTED, no pending | Reserve synth once if still timely | HELD/not_prepared |
| Pending SYNTHESIZED, no saved result | Finalize abandoned attempt FAILED, no relaunch | Same conservative pending failure, no resolve |
| SYNTHESIZED durable, book absent, before cutoff | Reconstruct saved predictions/time and submit once | HELD/freeze_missing; no submission |
| SYNTHESIZED durable, book absent, after cutoff | Permanent conservative hold, no backdating/relaunch | HELD/freeze_missing |
| Book committed, response/receipt lost, even after cutoff | Read exact freeze and return FROZEN without resubmit | Resolve matching request then continue |
| Resolution committed, EXPERIMENTED absent | Return FROZEN without outcome reads | Exact resolve replay, score, append suffix |
| EXPERIMENTED/CHALLENGED/ARBITRATED durable | Return matching freeze only | Validate book/request/saved data and append missing suffix |
| Final HELD/NO_DISCOVERY durable | Return freeze without reading labels | Check exact supplied outcome identity FIRST, then identical terminal replay |
| Corrupt history/forecast/receipt | Fail closed, no repair/relaunch | Fail closed, no cached success |

## Required tests, before implementation claims

### Contracts and isolation

- Preparation rejects labels (`outcome`, `outcomes`, `resolved_at`), extra grants,
  score/evidence state fields, empty/duplicate/unsorted baseline IDs, nonfinite
  numbers, unknown versions, bool versions and unchecked nested mutations.
- Recorded worker input contains only bounded mission-generation settings and
  observations, not baseline holdout outcomes, grants/book/config or receipt.
- The actual native worker still cannot read public synthetic evaluator canary
  outside its staged scratch; positive allowed execution also succeeds.
- Same config/schema requirement rejects mismatched owners before register;
  wrong object authorities fail before DB mutation; no SQLite fallback.

### Definition and temporal controls

- Original preparation repeats identically; changing each bound field conflicts.
  Completion outcome changes do not change preparation digest but must conflict
  with a previously resolved book.
- New phase profile against legacy mission ID conflicts without changing history;
  legacy Controller.run behavior/tests remain unchanged; forecast format1 remains
  rejected. New source/version/runtime change holds rather than silently resumes.
- Fresh clock sampled after worker; deliberately advance it past cutoff and
  verify no submission/backdating. Advance expiry during worker and deny freeze.
- Complete with expired/missing/wrong-tenant principal denies before score/replay;
  stale prepare grant/time cannot authorize a later phase. Naive/backwards clock
  rejects. Exact cutoff equality remains allowed for freeze, not resolution.

### Native end-to-end and negative controls

- Real newly owned PostgreSQL plus real Seatbelt positive24case workflow: prepare
  before future cutoff, assert SYNTHESIZED tail/no terminal, wait until actual
  cutoff, supply complete public outcomes, get HELD packet with all7stages.
- Same workflow negative control gets NO_DISCOVERY; zero cases never score.
- Named baseline survives receipt/packet and all candidate IDs/results match
  existing pure primitives/evaluator recomputation.
- Wrong/partial/extra/future/precutoff outcome requests reject without changing
  frozen forecast, resolution, existing stage suffix or prior terminal packet.
- Mismatching outcome content after final terminal rejects before cached replay.
  Identical request returns exact same packet and no extra worker call/event.

### Recovery and corruption controls

- Fault injection after each durable boundary in the crash table, including after
  book commit before method return and after resolution commit before ledger
  append. Resume must converge without duplicate cognitive execution/stages.
- Counter spy must observe exactly one synthesis for all safe replays; abandoned
  pending reservation never redispatches and stays charged even after restart.
- Saved SYNTHESIZED/bookabsent resumes before cutoff; same case after cutoff
  holds with no submit; existing matching freeze resumes after cutoff without
  calling book.submit. Corrupt denied read must never be treated as missing.
- SIGKILL only an explicitly owned helper at at least pending-reservation and
  bookcommit boundaries; restart controller using same actual owned DB and
  assert lock release, exact retained results and no skipped gates.
- Saved payload corruption with recomputed outer hash but mismatching typed
  hypotheses/results/digests still rejects; same-UID fully malicious owner remains
  outside this demonstrated trust boundary.
- Concurrent prepare calls have one synthesis winner via nonblocking mission lock;
  one result or explicit MissionBusy, never two workers. Concurrent completion is
  exact replay or explicit busy/conflict; conflicting outcomes cannot both commit.
- Existing trigger suppression/deferredrewrite/postcondition regressions continue
  to pass because all writes stay through canonical owners.

### Verification packet

Run existing full unit/native integration suite plus new tests on3.12 and3.14 when
available, lint/strictmypy, then add targeted mutation controls for missing
reservation, late submission bypass, hiddenlabels-in-worker and cached-terminal
outcome-check bypass. Preserve observed classifications, including inconclusive
or defended survivors. Bind source/runtime/interpreter/tool/artifact identities
and exact command exits; same-family review remains advisory.

## Implementation order and bounds

1. Add contracts/digest and absence sentinel tests first; no schema migration.
2. Implement prepare with durable timestamp/reconstruction and native positive
   freeze; add missingfreeze-aftercutoff/pendingno-redispatch controls.
3. Implement complete with resolve-before-cache, receipt-bound suffix resume and
   existing primitive conversion; add terminal mismatch/crash controls.
4. Add native actualclock control, relevant mutation checks and source-bound
   execution packet. Keep scope offline, one scalar candidate plan and one
   PostgreSQL book; do not add provider routing, semantic evidence promotion,
   daemon/service,26specialists or production credential infrastructure here.

The resulting milestone is an integrated phased offline loop, not completion of
independent sealed evaluation, actual provider discovery or full week-one
certification. Those remain separate gates with distinct owner/authority needs.

## Implementation rulings

- Root authorized a minimal public `PostgresForecastBook.validate_authorities`
  method delegating to the existing three exact-identity guards. The phased
  constructor calls it before ledger registration or worker dispatch. Type-only
  constructor checking is insufficient; no private-field introspection or new
  authority owner is introduced.
- Completion checks the canonical ledger capacity immediately before resolution/
  scoring, challenge and arbitration computation. Exhaustion returns an explicit
  FAILED/budget_exhausted packet with the actual retained tail; no stage budget
  is silently widened and no new resolution is accepted when experimentation
  itself has no remaining slot.

## Pinned bc3650b review remediation rulings

The earlier phased profile1 admitted equivalent instants with different request
digests. Both new request types now require exact integer format_version2 and
the definition/STARTED profile is public-synthetic-v2. Version1 requests reject;
existing profile1 mission histories are not silently migrated or reinterpreted.
Callers must retain their old evidence or use new mission IDs. Legacy Mission,
Observation, Controller and packet contracts remain unchanged; the forecast book
retains its independent format2 contract.

The new request boundary reads/revalidates actual legacy model fields, normalizes
admitted cutoff/observation timestamps to UTC in fresh nested objects and rejects
nonrepresentable UTC instants before authorization or mission mutation. It also
rejects observations later than the mission cutoff. The controller checks actual
observation availability against its freshly sampled trusted clock before any
new work; recovered synthesis must not predate any input observation.

Saved STARTED/SCOUTED prefix validation now checks definition, source identities
and counts without running Scout. Only prepare with an absent SCOUTED event can
invoke Scout, after budget admission and immediately fresh OBSERVE authorization.
Complete and all replays never invoke preparation's Scout. An empty late prepare
returns HELD/freeze_deadline_missed with no stage events or cognitive work, even
for a one-step budget; registration alone may exist. Legitimate existing freezes
remain readable after cutoff.

Before any resolution write, a surviving EXPERIMENTED event must decode as a
bounded typed payload and match the exact supplied forecast/outcome digests,
baseline identity, ordered candidate IDs and sample counts. A partially restored
forecast-only book may be repaired only with the exact previously bound original
outcome content. That deliberate repair still uses the canonical book's fresh
chronology/authority checks and exact immutable-resolution admission; scoring and
all saved stage payloads are rechecked before successful replay. Different or
malformed checkpoint intent cannot write a replacement resolution. This is local
recovery from an inconsistent restore, not proof against a malicious same-UID
owner forging all stores and hashes.

SYNTHESIZE is reauthorized after its durable reservation and immediately before
worker dispatch. A denial finalizes the already charged attempt as FAILED and
cannot redispatch with fresh grants. Initial denied requests still cause no
mission mutation. EXPERIMENT is reauthorized after resolution commits and before
scoring; a later denial preserves the exact resolution and uncompleted ledger
prefix, which may resume under fresh grants through the same immutable admission.

Late preparation admission also covers interrupted STARTED-only or SCOUTED
prefixes without a durable synthesis. Pending ambiguous attempts are finalized
first, and recorded failures replay before the deadline hold. Once cutoff passes
without saved SYNTHESIZED, no new Scout or reservation occurs; an existing prefix
may receive only its conservative failure tail if capacity permits. Empty late
requests still create no stage events. The fresh pre-Scout clock also detects a
cutoff crossed while STARTED commits, rather than doing newly impossible work.
Existing durable synthesis/freeze recovery remains eligible after cutoff.
