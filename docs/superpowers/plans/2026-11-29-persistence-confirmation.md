# Persistence Acknowledgement Confirmation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development. Existing unattended parallel authority applies.

**Goal:** Prevent all laboratory persistence APIs from acknowledging state that a silent/no-op/deferred database trigger did not retain, especially pre-execution budget reservations.

**Architecture:** Keep Ledger as the single SQLite/PostgreSQL state-transition owner. Add affected-row and same-transaction readback postconditions, with a PostgreSQL deferred-trigger flush hook and an explicit SQLite no-deferred-DML-trigger policy. Apply equivalent module-owned confirmation to standalone evidence and queue APIs, preserving their existing contracts/idempotence.

**Tech Stack:** Existing sqlite3/psycopg, no new dependencies.

**Spec:** docs/GENESIS_MISSION.md nofakegreen/durablebudget/recoveryrequirements; forecast review at2609ae8 demonstrated silent-trigger acknowledgement failure class.

## Ownership

- Regression engineer: new tests/test_persistence_ack.py and integration/postgres/test_persistence_ack.py only. First reproduce actualSQLite RAISE(IGNORE)/PgRETURNNULL/deferred suppression with synthetic/newowneddata; then verify fixes.
- Builder: src/zero_day/ledger.py,postgres.py,postgres_evidence.py,job_queue.py only. Do not change models/controller/audit tooling owned by others. Coordinate interface before changing SQL protocol.
- Root: mutation extensions, integration coordination, fresh pin/review/evidence.

## Required postconditions

- register: newheader retained exactly with no injectedhistory/pending. Existingidenticalregistration staysidempotent.
- reserve_execution: exactpending attempt durably present, priorhistory/budgetunchanged; no worker mayexecute after suppressed reservation.
- append/finalize: correctnewchain/headerretained andconsumedpendingabsent. Suppression/deletion/rewrite mustrollback, not return Event.
- PostgreSQL flush deferredconstrainttriggers beforeconfirmation. SQLite hasno deferredDMLtriggerqueue; transactionexitcommit remains required. Unknownbackendmustnot silentlyuseSQLiteconfirmation.
- Evidence: journal+headbothretained, boundedreplay agreeswithexactintendedsequence/hash/bytes/record. Atomicfailuresrollback; capability/semanticrulesunchanged.
- Queue: actualpersistedrowagreeswithenqueued/claimed/retried/acknowledgedstate andlease. RETURNING alone is insufficientagainstAFTER/deferredtriggers. RecoverymustnotreportsuccesswhentargetedexpiredRUNNING rowsremain. Existingemptyqueue/idempotentenqueue semanticsremain.
- Generic typeddenials/corruption/unavailableerrors; no raw sensitivepayloads. No automaticrepair/retry/privilegechanges.

## Review focus

- TriggerreturnNULL/RAISEIGNOREproducesnoprogrammingexception but no durablechange.
- AFTER/deferreddeletion orpayloadrewriteinvalidatesreturnedRETURNINGsnapshots.
- Reservationconfirmation occursbeforecognitiveexecution; failure rollsbackratherthan allowingretrybudgetescape.
- Existingidempotentbranchesdon'taccidentallyrequireoneaffectedrowwhennoDMLexpected.
- SamecanonicalownerforSQLiteandPg; originalmutantidentitiespreserved.

- [x] Red actualbackend regressions plus positivecontrolsaftertriggerremoval.
- [x] Implement boundedtransactionalpostconditions, no fallback.
- [x] Targetedbackend suites, concurrency/crash/regression controls.
- [ ] Extendcontrolledmutants for omittedconfirmation, pin/freshreview/remediate.
- [ ] FullbothPython verification andrawproofpreservation.
