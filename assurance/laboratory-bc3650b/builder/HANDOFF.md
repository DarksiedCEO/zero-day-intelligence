# Phased offline controller — implementation handoff

Producer `/root/week_one_acceptance_map`, implementation owner for the six paths
listed in `handoff-inventory.json`. Implementation base58b972a; exact current
content hashes and HEAD at handoff are recorded there. No commits were made by
this agent. Source is handed back to root for review, pinned reproduction and
publication. This is builder evidence, not independent certification.

## Implemented

- Strict, bounded, versioned label-free PreparationRequest and later
  CompletionRequest; actual-field revalidation rejects unchecked nested copies.
- PostgreSQL-only phased controller using exact same config/schema and existing
  ledger, book, isolated synthesis, evaluator, adversary and arbiter owners.
- Separate schema2 packet, preserving legacy controller/schema1/global stages.
- Durable pre-execution charge; saved hypotheses plus trusted fresh UTC forecast
  time; read-before-resubmit freeze recovery even after cutoff, no backdating.
- Missing-vs-corrupt book distinction, plus public role validation delegating
  existing exact-instance guards before any mission mutation/worker dispatch.
- Request scope/forecast checks before resolution, exact resolution and receipt
  validation before terminal replay, and idempotent completion of stage suffixes.
- Budget checks precede Scout, resolution/scoring, challenge and arbitration.
  Exhaustion reports explicit failure with actual retained tail; no budget grows.
- Sandbox unavailable and startup proof failures are separately reported HELD,
  repeat identically, consume the pending slot and never retry the worker.

## Actual execution and limits

- Initial contract18 cases: all feature-absence assertion failures, then18green.
- Initial native20 cases: all missing-engine assertion failures, followed by a
  reservation-consumption correction and38 combined cases green.
- Deliberate red controls exposed and fixed foreign-mission resolution mutation,
  held-failure replay mismatch, int-as-True scope admission, completion-budget
  post-admission, role mismatch, pure-stage budgets, startup-proof diagnostics,
  malformed worker output and Scout pre-admission. Original raw failures remain.
- Full project before the final Scout guard: **765 passed**, no failures/errors/
  skips,155s; Ruff0 and strict mypy0. Before/after complete working-source manifest
  unchanged, exact commands in `working-source-verification.json`. This is not a
  clean committed-tree/pinned final-suite claim.
- After Scout guard: combined new lane **64 passed**, no failures/errors/skips,
  in33.74s, `phased-handoff.xml`. A subsequently added durable-charge invariant
  passed1 targeted case in1.09s, `charged-dispatch.xml`. The final65 current new
  cases were not rerun together by this agent; root owns final pinned broad run.
- Native controls used actual newly owned PostgreSQL and actual Seatbelt worker,
  including two future real-UTC positive/negative loops, concurrency one-worker/
  one-resolution controls, seven injected durable-boundary interruptions and
  actual SIGKILL of only owned client helpers at reservation and freeze commit.
- The remaining native recovery tests use explicitly injected BaseException
  interruptions; they must not be represented as process-kill observations.
- Final owned-file Ruff and project strict mypy passed; hashes in inventory.

## Review notes / remaining boundaries

All book roles and label ownership remain in one trusted controller. No live
provider, authenticated workload identity, independent sealed holdout, qualified
specialist activation, semantic evidence promotion or signer was added. Every
packet remains UNQUALIFIED_LABORATORY and certification HELD. Dataset digest is
an importer assertion, not source licensing/truth authentication.

PolicyDenied, PhaseDenied, book conflicts/denials and PostgreSQL scope/unavailable
exceptions remain explicit library errors; no fallback or error-to-success branch
is introduced. A budget failure may leave a valid nonterminal exhausted history,
matching the canonical ledger budget policy. Parent/host SIGKILL does not promise
cleanup of independently owned PostgreSQL harnesses.

Plain dictionaries hidden in unchecked CompletionRequest instances were tested
with unsafe Mission, Observation and ResolvedOutcome descendants. Current public
entry paths reject all three before any authorization or storage access; no
bypass was reproduced. The helper does not claim arbitrary graph deserialization.

Next steps: root review and any regression-first fixes, commit exact source,
extend phase mutation catalog with assertion-based oracles, reproduce full suite
against pinned source on supported interpreters, and curate exact evidence.
No claim full week one or production certification is made by this implementation.
