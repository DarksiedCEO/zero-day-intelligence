# Phased offline discovery engine

`zero_day.phased_controller.PhasedController` separates label-free preparation
from later resolution. It is a restricted PostgreSQL laboratory API; all results
remain synthetic, UNQUALIFIED_LABORATORY and certification HELD.

Prepare receives a versioned PreparationRequest containing mission, observations,
dataset digest and named baseline probabilities. It scouts, reserves one durable
synthesis attempt, runs the actual isolated synthesizer, records a fresh forecast
time and submits an immutable forecast through the existing book. It returns a
FROZEN receipt without receiving outcomes or appending a terminal waiting stage.

Complete receives the original preparation plus an OutcomeBundle after cutoff.
Fresh phase grants, scope, frozen identity and exact resolution are checked before
scoring or terminal replay. The existing evaluator, adversary and arbiter own the
calculations and disposition. Budgets are admitted before each new pure stage.
Changed outcomes cannot borrow a cached successful disposition.

The existing ledger/book remain the only storage owners. No new global stage,
schema migration, SQL implementation, live provider or public network endpoint is introduced.
Legacy Controller.run and packet schema1 remain available; phased packets use
schema2. Legacy and phased definitions intentionally conflict at the same mission
identity; callers choose fresh IDs rather than reinterpret old records.

Recovery reads an existing matching freeze even after cutoff. A durable synthesis
without a freeze may submit only while timely; it never backdates or redispatches.
An ambiguous pending worker attempt is charged and failed without automatic retry.
Missing forecasts have a distinct error; corruption is never treated as absence.
The book validates retained role identities before mission I/O or worker dispatch.

## Evidence and limits

Before the final Scout admission control, builder verification executed765 tests
with no failures/errors/skips and strict typing over22 runtime files. After the
final controls, all65 new cases executed successfully on each Python3.12/3.14,
including actual native sandboxing, positive/negative future-UTC loops, concurrency
and owned-client SIGKILL at reservation and freeze boundaries. Other crash-window
tests deliberately inject interruptions; they are not process-death observations.

Six additional PostgreSQL mutation definitions target Scout and challenge budget
admission, synthesis reservation, fresh freeze authority, retained role binding
and unvalidated cached terminal replay. Definitions and patch fidelity checks
exist; execution of these new six remains pending at this checkpoint. Historical
non-kills retain their original classifications.

At pinnedbc3650b, the complete suites subsequently executed769 tests on each
Python version, and all six new phase mutations were KILLED. PostgreSQL measured
24/26 and exited1 because its two prior non-kills remained. Fresh review then
reproduced chronology, Scout replay, late admission and timestamp identity defects,
and identified a cross-store checkpoint binding defect. Passing those tests did
not establish the absence of these defects. Curated source-bound evidence is in
`assurance/laboratory-bc3650b`.

The remediation uses **request/profile version2**, explicitly rejects version1,
normalizes representable timestamps to UTC before hashing, and rejects future
observations before mission work. Saved forecasts must follow their observations.
Completion and replay validate stored prefixes without invoking Scout. Empty or
partially started unsynthesized missions stop after cutoff; a legitimate saved
freeze still recovers after cutoff. Authorization is refreshed after reservation
before dispatch and after resolution before scoring.

A surviving typed EXPERIMENTED payload binds forecast, outcome digest and baseline
before any restored-book write. A different resolution cannot poison a forecast-only
row restored from an earlier checkpoint. The exact original resolution may be
reapplied through the canonical book after those checks, with all receipt and
stage comparisons repeated. This is explicit exact-content recovery, not repair
of malformed forecasts or replacement with a different outcome.

Current focused remediation evidence executes88 phase cases together. A separate
equivalent-instant property test covers80 generated cases and reproduces the old
runtime defect with an explicit source-bound test overlay. These are builder
regressions; a final pinned broad run and the expanded mutation catalogs follow.
New mutation definitions target the review fixes; their results remain pending.
No independent certification is
claimed by these builder tests. The controller still owns every role and public
label; this is not an independently owned sealed evaluator or qualified domain
specialist. Dataset digests do not establish truth, licensing or predictive skill.

The implementation plan is in
`docs/superpowers/plans/2026-11-29-phased-controller.md`. Native usage and recovery
examples are in `integration/postgres/test_phased_controller.py`.

The two-control command-line entry is documented in
`docs/PHASED_LABORATORY_CLI.md`. It must execute against a pinned clean source before
its native demonstration is claimed; focused CLI tests alone are not that proof.
