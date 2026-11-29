# Source completion advisory review

Reviewed commit `4fc2a1efc217bcefc24a503cbf855dfd2bc143e0`, tree `1220b1430da0c6c593238e8958df3621ac222da2`. Two findings concern the exported packet and the order of authorization on terminal reads.

## P2. The exported packet accepts an inconsistent terminal hash

At `src/zero_day/source_completion.py:87`, the packet validator recomputes the challenge and arbitration and checks manifest and stage consistency. It accepts a syntactically valid terminal hash without checking the chain segment the packet describes. The public positive fixture parses from JSON with an advertised hash of 64 threes. Starting with its checkpoint hash and applying the canonical ledger digest to the four original decision payloads yields `72fa896d9f546ba159694fca48cb15a64404949af2fe7c3a39bbad3cbc8505ab`. A positive packet using that derived value also parses. The inconsistency affects standalone packet readers. Both service paths obtain the emitted hash from the validated ledger.

Recompute the four-event suffix using the existing decision payloads and ledger digest. Compare the result with the supplied terminal hash. The packet supplies the required tenant, mission, definition, checkpoint, sequence, stage and payload inputs. This verifies internal consistency. Authenticating a packet’s origin still requires a trusted anchor or the owning service.

## P2. Terminal replay rechecks grants after performing the guarded work

At `src/zero_day/source_completion.py:283`, both terminal read paths verify the decision and rescore it before the final grant checks at line 289. The last preceding grant check is at entry, before acquiring the locks. The fresh-write path has a separate check before scoring. The documented post-lock check therefore misses terminal live replay. The historical path similarly defers its OBSERVE recheck.

A positive pure trace used valid principals throughout and advanced the fixture clock one second at the mission-state boundary. Both public read paths recorded grant checks on entry, then state readback, terminal-decision verification, a scoring-owner call and finally grant checks at the new time. If a grant expires while the operation waits, the current sequence can spend work reading and scoring after expiry before rejecting the result. The final checks continue to protect packet return. The trace used recording stand-ins for storage and scoring and exercised the actual service orchestration and authorization. It establishes call order. It did not measure SQL cost, a disclosure or a committed write.

Recheck the grants for the selected read mode after acquiring the mission/header locks, before protected terminal replay work. Keep the final freshness checks. A regression can assert denial before the scoring owner is called when a grant expires at the mission-state boundary.

## Transaction and recovery scope

The reviewed fresh path requires an unresolved book row and checks the full preceding ledger prefix before every append. It binds the receipt to the locked evidence head and decision time, flushes deferred effects, then verifies the terminal ledger, admitted pair, stored outcomes, canonical score and current evidence bytes. Historical verification checks both recorded anchors against the bounded byte chain and validates outcomes at the recorded evaluation time. Historical and live replay compare the incoming definition, checkpoint, admission and outcome identities. The source includes native cases for cross-owner deferred effects, late event insertion, retraction ordering and lost replies. Actual database execution and transaction visibility belong to the separate native run.

## Evidence

The command `.venv/bin/python -I -B artifacts/source-completion-4fc2a1e-review/probe.py` exited 0. The probe loaded the reviewed modules and the positive fixture from a temporary extraction of the 28-file runtime tree at the specified Git revision. The terminal-hash check used the actual packet parser, decision payload builder and ledger digest. The time-of-use trace marks recording substitutes explicitly. This was a same-team source and pure-code review. [Probe](probe.py) · [Raw results](results.json)
