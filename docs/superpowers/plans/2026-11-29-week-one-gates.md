# Week-one gate closure and week-two preparation

Authority: founder requested the next three engineering steps, then authorized
continued restricted offline engineering until November 29, 2026, 6:00 PM Pacific
(`2026-11-30T02:00:00Z`). Existing branch, no-paid-calls, no-production and
independent-certification restrictions remain. Pushes to the implementation branch
are now authorized. Platform continuity is not guaranteed.

Spec: `docs/GENESIS_MISSION.md`, `docs/ARCHITECTURE_DECISIONS.md`.
Starting revision: `d9f95171ffc528ac08f29e0a60419f33776e034d`.

1. Native smoke, review and reliability remediation. Reproduce findings first;
   fix lifecycle cleanup and coherent result publication; add absolute wall cutoff.
2. Execute the six added mutation cases without weakening redundant controls or
   reclassifying the prior three non-kills.
3. Review pinned source and actual reviewer-isolation/activation evidence. Keep
   independent assurance held where ownership or enforcement is unavailable.
4. Map every week-one criterion to executable evidence and remaining gaps. Advance
   only compatible restricted offline week-two work: a versioned label-free phased
   mission API integrating existing durable forecast freezing and resolution.

Completion evidence: exact commits/trees, raw commands/statuses/JUnit, mutation
phases, smoke/extended-soak counters, explicit cleanup, acceptance map and residual
blockers. Save and push tested checkpoints. No claim of full week-one completion
without applicable independent, provider and evaluation-ownership evidence.

Pre-flight interfaces: lifecycle producer format 2 is consumed by static auditor;
the source version must bind the audit protocol. Soak consumes owned lifecycle and
book/ledger APIs; pin its source before execution. Forecast preparation/resolution
must use one existing storage owner, fresh authorization and immutable definitions.

Ruling: same-family review is advisory builder-side examination, not independent
certification. Ruling: old mutation non-kills remain visible because a redundant
guard can stop the planted defect without producing the runner's accepted kill.

Progress:
- d9f9517 native smoke: 2 cycles, 21.34 seconds, exit 0, child reaped normally.
- d9f9517 new mutations: all six killed; full core16/17, PostgreSQL18/20,
  both runners exit1 due the three retained historical non-kills.
- Fresh review: four findings; remediation in progress. False-success reporting
  and failed-spawn/marker cleanup reproduced before fixes. Initial deeply nested
  JSON alone did not reproduce decoder failure on this Python; the regression
  explicitly injects an inspection exception and preserves test-only containment.
- Full week-one acceptance map: incomplete; independently owned sealing, full
  qualified Crew activation and distinct validator/signer remain unavailable.
- Tool remediation: four review findings addressed; native 702 tests each on
  Python3.12/3.14 before final offset-parser tightening; final48 soak contracts
  pass after the added malformed-offset red controls. Pinned broad rerun follows.
