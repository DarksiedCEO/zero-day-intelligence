# Bounded Laboratory Soak Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development. Founder explicitly requested nine hours of active restricted engineering; no recurring automation substitutes for execution.

**Goal:** Exercise newly changed durable reservations, queue concurrency, frozen evaluation and failure recovery over a bounded local run, stopping on the first invariant failure.

**Architecture:** A trusted driver runs from a pinned disposable clone against one newly owned private PostgreSQL cluster. It uses actual current UTC/monotonic clocks, actual OS-isolated synthesis, existing ledger/book/evidence/queue APIs and existing adversary/arbiter logic. Seeded public synthetic cases are engineering controls, not hidden answers or predictive evidence. No source command/provider/network tool is invoked.

**Tech Stack:** Existing Python/stdlib/Pg, no new packages. Own only tools/soak_laboratory.py and tests/test_laboratory_soak.py.

## Interface and bounds

CLI required --duration-seconds (0<value<=32400), --max-cycles (1..10000), --seed exactint, --output artifactDirectory, --pg-bin verifiedLocalPath. Optional --window-seconds (2..30,default10). Start/stop only through existing owned_postgres. Fixed interpretation of public fixture probabilities/outcomes; no arbitrary script input. Create one unique owned genesis_soak_<uuid> schema; no production/preexisting DB operations and no remote access. Retain data/logs; do not delete unrelated objects.

Run until earliest duration/cycle limit or failure. Never report success for zero completed cycles; expose COMPLETED/FAILED/INTERRUPTED, reason and actual elapsed/cycles separately from requested duration. max database size1GiB (sample every10cycles), max output/diagnostic bytes64MiB, source/runtime/binary fingerprints, exact argv, seed, per-cycle digest/counter/latency records. Requests must be finite/exacttyped, no bool-as-number. No automatic restart/retry after invariant failure.

## Each bounded cycle

- Create new scoped mission/public label-free observations/baseline with cutoff actualnow+window; sortedcaseIDs andboundedcases (24); no labels in synthesis input.
- Demonstrate duplicate concurrent queue enqueue and competing claims with exactlyone winner; longenough120slease, bounded4threads alljoined.
- Registermission, STARTED/SCOUTED, durablyreserveSYNTHESIZED, execute existing IsolatedSynthesizer once, appendtypedhypotheses. Freeze mappedscalarcandidate predictions in PostgresForecastBook beforecutoff usingfreshactualclock. Ifstartup/cutofffails, failclosedandstop; neverbackdate.
- Waitonlyuntilcutoff withshort<=0.1s increments andmonotonicdeadline; rejectclockreversal/timeoutratherthanwaitforever. Resolve publicsynthetic outcomes aftercutoff withfreshUTC; score viaexistingbook/evaluator, maptoCandidateResult, reuseadversary/arbitrate; persistremainingstages andHELD/NO_DISCOVERY terminal. Completequeueleaseonlyafterallretainedgates; rereadchainandfrozenreceipt; publicpositive/negativecontrols mustagree.
- Evidence source/derivedlineage/retraction roundtrip viaexistingdurablestore, nofactualpromotion.
- Periodic negativecontrol: exhaustedmissionbudget rejectsreservation beforecognitiveexecution; stale/expiredqueuelease rejects; explicitrecover/retrychargesboundedattempts. Atleastone actualownedclientSIGKILL durability/releasedlock control duringrun, usingonlyPopenpidcreatedbydriver andscrubbedenv (optional bounded --crash-every1..1000,default25; alsofirstcycle toensureran).

## Tests and review

- Unit tests validation/deadline/zero-work/failure-state/reportcaps; use injected clocks/helpers onlyinunitfixtures, neverclaimliveclockproofthere.
- Root launches short actualPg/native smoke beforelongrun, pins sourceclone/installedsources and obtains fresh advisory review. A longer run is justified by new concurrency/temporarytable/readback paths, not repetitive green-CI padding.
- Long run remains monitored in the current chat. It is neither a daemon/deployment nor paid provider execution. A separate independent validator/signer and real data remain unavailable; all discoveries/certification stayheld.

- [ ] Driverandcontracttests red→green.
- [ ] ShortrealownedPg/sandbox smoke, zero-case/cancellation/errorcontrols.
- [ ] Pinnedadvisoryreview/remediation.
- [ ] Launchboundedremaining-windowrun, monitoractualfailures/metrics, preserveshutdown/evidence.
