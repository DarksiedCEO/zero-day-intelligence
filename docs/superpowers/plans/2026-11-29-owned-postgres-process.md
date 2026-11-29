# Owned PostgreSQL Process Lifecycle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development. Founder-authorized restricted offline window applies.

**Goal:** Own the actual test postmaster as a direct child, so shutdown authority and proof do not depend on a mutable PID file.

**Architecture:** The verified postgres executable starts through Popen with fixed argv/environment and its own session. Bounded private-socket readiness probes and the existing config/data-directory checks establish startup. The same retained Popen object receives fast-shutdown SIGINT and is waited/reaped. PID-file absence is diagnostic only. Lifecycle format2 separately records synchronous commands, readiness probes and owned-child control events; no fabricated start/stop command exit is invented.

**Spec:** docs/GENESIS_MISSION.md nofakegreen/recovery/leastprivilege; actualsafeprobe artifacts/pid-file-liveness-probe proved notpid.exists could be true while SELECT42 succeeded. It did not observe full-context false-stop because exactPIDbyteswere restored before exit.

## Ownership

- Lifecycle engineer: tools/postgres_lab.py, tests/test_postgres_harness.py, integration/postgres/test_harness_cancellation.py and new integration/postgres/test_harness_process.py. Do not edit audit/soak/source runtime.
- Audit engineer: tools/audit_laboratory_evidence.py and tests/test_laboratory_evidence_audit.py, adding source-version-bound format2 while retaining historical format1.
- Root: artifact relocation metadata, actualsmoke, freshpinnedreview and longrunlaunch onlyafterconfirmedclosure.

## Required behavior

- Existing owned_postgres(config) API, private/newmode0700data/socket, verifiedbinaryhashes, noTCP, boundedcommands, empty0600passfile and precisealiascleanup remain.
- Never call pg_ctl stop/start against a possibly changedPIDfile. Initdb/psql remain verified synchronous commands. Spawn absolute verified postgres -D exactowneddata directly, scrubbedenv, closefds and start_new_session.
- Arm cleanup before spawning; defer handled cancellation until the Popen object is retained. Source setup/start cancellation tests remain applicable and should assert actualnewprotocol.
- Readiness: bounded20sdeadline; explicitprivatealias/user/postgresdb/SELECT1 throughverifiedpsql with1sconnectiontimeout and boundedsubprocess timeout. Recordeachprobeexit honestly; finalreadyprobe must0. Checkchildhasnotexited. ThencreateownedappDB anduseexistingPostgresConfig.verifysettings/identity beforeyield.
- Cleanup only the retained owned Popen child. SIGINT fastshutdown, wait<=20s. Ifitcannotstop, containment maykillthatstill-ownedchild/group andwait<=5s, butrecordforcedfailureandraise; nevermarkcleannormalcompletion. No arbitraryPIDorhostprocesssearch/signals. A childexitingunexpectedly is an error evenifalreadyreaped.
- Ownership-marker corruption mustnotredirectsignals. Stoptherealownedchild, recordthemarkerfaultandraise; filesystemaliascleanup stillrequiresprecisematchinglink/owner marker. Neverdeleteforeignpaths.
- stopped true onlyafteractualownedchildtermination/reaping is confirmed. Successfulcontextrequiresnormalreturncode0/unforcedshutdown andverifiedstartup. PIDfilepresence/absence cannotbyitself establish anything.

## Lifecycle format2 shared contract

Set LIFECYCLE_VERSION=2 literal inproducer andemit lifecycle_version:2.
- commands: exact synchronous initdb/create-database argv/exit records, no inventedpg_ctl start/stop commands.
- readiness_attempts: fixedverifiedpsql SELECT1 argv, realexitcodes/outputfiles; boundednonemptylist endingexit0 forsuccessfulcontext.
- server_process: argv fixedpostgres/-D/data, exactintpid>1, parent_owned:true, started:true, ready:true, reaped:true, returncode exactint0 fornormalcompletion.
- shutdown: method:'Popen.send_signal', signal exactintSIGINT(2), attempted:true, forced:false fornormalcompletion.
- server_started:true, stopped:true, plusownedlab/socketidentity fields asbefore. Failurepartialrecordsremainhonestandcannotcorroboratepassedbundle.

Auditor derives versionfrompinnedtools/postgres_lab.py literal (absence=>historical1); recordmustmatch, nodowngrade. Legacy4commandprofile remains; v2checksactualsynchronouscommands/readiness andownedprocess+shutdown fields separately. It doesnotclaimOSindependence/attestation frommutablemetadata.

## Tests

- Unit spawn/cancel/forced/unexpectedexit/mutablePIDbehavior with labeledfakes; no fictitiousnativeexecutionclaims.
- ActualfreshPg startup/query/stop and existingready/start/setupcancellation.
- ActualPIDfiledeletionduringcontext: serverstillanswers, contextstopsreapsactualownedPopen withoutrestoringfile, noorphan; shutdownnormal0.
- No wrong-processsignal ifPIDfilecontainsownseparatescrubbedhelperPID; helperremainsalive, stoppedserveridentitycamefromPopen. Onlyrunthisregressionwithnewimplementation; do notorphanoldserver.
- Freshpinnedadvisoryreview, shortactualsoak, thenremaining-windowrun. Allcustomerdata/providers/production/canonicalAEGISremainoutofscope.

- [ ] Implementred→greenownedprocess/lifecyclecontrols.
- [ ] Adaptread-onlyauditorv1/v2fixtures andactualhistoricalcheck.
- [ ] Actualnativeclosure/cancellation/soaksmoke,sourcepinandfreshreview.

## Final interface clarification for restart and records

Use a retained `OwnedPostgresSession` with `.config` and `.restart()` under `owned_postgres_session(...)`; retain `owned_postgres(...)` as a compatibility wrapper yielding onlyconfig. Add an explicit default-fixture owner handle for the existing same-invocation evidence restart test. Do not let that test use `pg_ctl restart`, which would replace the owned child with a detached process. Injected mutation-config profiles have no parent owner/restart capability and must not manufacture one.

Lifecycle v2 uses **processes:[...]** (not a duplicate server_process field). Each entry contains fixedargv/pid/parent_owned/started/ready/readiness_attempts/reaped/returncode and its own shutdown:{method,signal,attempted,forced}. All successful entries must be cleanly reaped. Normal mutation/demo sessions have oneentry; the owned restart fixture has two. Synchronous top-levelcommands stay initdb/create-database only. Actualreadiness attempts belong to their processentry and retain realcodes; successfulprofiles have a boundednonemptylist with only the finalattempt0. No fabricated start/stop commands are added.

Keep cancellation before setup/start and while running tested. The manager may stop its retained child even if a mutable marker changes, but must record the marker fault, avoid foreignfilesystemcleanup and raise instead of claiming a successfulcontext. PIDfile tampering neverredirects signal authority.
