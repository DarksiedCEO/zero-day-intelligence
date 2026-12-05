# Operation Genesis engineering status — 2026-12-04

This is a same-team engineering checkpoint on `codex/genesis-implementation`.
The restricted offline laboratory is implemented and exercised. The complete
week-one mission remains **incomplete**, and production is **NOT_CERTIFIED**.
This record is not a claim that the requested 12-hour work window has elapsed.
The 24 harness responsibilities, 16 security boundaries and 22 testing
categories are mapped with open limits in the established
[`CONTROL_COVERAGE.md`](CONTROL_COVERAGE.md).

## Exact branch and execution scope

The branch began this work window at commit
`1ceabef4bd5072ae6fa1c3f36446590a540a570e`, tree
`fab246fa7b6e78255adf8ae715cb859920b060bb`. The source-matched CLI
smoke was run at commit `25615d51f877dd152fcfa25d583012fa28143e1a`,
tree `742c669712c6ee67f10e4ed34f41582299c03a69`. Its retained packet is
[`assurance/current-head-smoke-25615d5`](../assurance/current-head-smoke-25615d5/README.md).
Both public synthetic controls exited 0: positive `HELD`, negative
`NO_DISCOVERY`, certification `HELD` in both. Installed wheel bytes matched all
28 runtime source files before these reruns. Each SQLite history has seven
hash-linked events. The earlier same-named controls used a stale installed
wheel and are excluded from the pinned packet.

The 32-defect core mutation campaign ran against commit
`a3d830102fd50c687e2b912af17aae0a0e327c15`, tree
`a32d18e69502f8e3367ef6510ff757ead9a0a8b3`. It returned exit 0,
32/32 killed, 32 clean baselines and 13/13 original-subset kills. Raw process
receipts, source hashes and same-team verifier are retained in
[`assurance/core-mutations-a3d8301`](../assurance/core-mutations-a3d8301/README.md).
The two negative controls reject changed outer identity and raw bytes.

The full native unit matrix was repeated at `f0c537d` using real macOS
isolation. The first Python 3.12 run exited 1 with 1,383 passed and 31
test-owned SysV guard linker failures under this host's default SDK 27.0. That
failed JUnit is retained. Selecting the repository-documented installed SDK
15.4, without code or test changes, produced a manual 1,414-pass rerun. The
source-bound supervisor then independently executed the unit profile on Python
3.12.14 and 3.14.4: **1,414 passed per interpreter**, zero failures, errors or
skips, clean source and installed-wheel match. See
[`assurance/native-unit-matrix-f0c537d`](../assurance/native-unit-matrix-f0c537d/README.md).
GitHub Actions run
[`47393539467`](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/47393539467)
also completed successfully at `f0c537d`. These are builder-side results, not
independent assurance.

At the same pin, two public synthetic reviewer transport canaries completed
with actual scoped read/write/network denials and distinct task digests. Their
source-bound raw receipts are retained in
[`assurance/reviewer-canary-f0c537d`](../assurance/reviewer-canary-f0c537d/README.md).
Both explicitly recorded zero model calls, no specialist activation and held
qualification. They narrow the isolation engineering gap without closing the
independent reviewer dispatch gate.

Historical endurance, fuzz and mutation evidence was preserved under
`assurance/mission-budget-endurance-2cf726f`,
`assurance/sqlite314-runtime-fuzz-620dcd6`,
`assurance/mission-budget-audit-property-fuzz` and
`assurance/mission-budget-audit-mutations-4e936b`. The four-hour endurance
observed 117 paced batches, 936 public synthetic missions and 14,976 synthetic
requests, with no paid provider calls. Those historical runs bind their own
commits and cannot be substituted for current-head execution.

At `c529a84`, the v3 source-bound loop also completed on Python 3.12 and 3.14
against separately owned PostgreSQL servers. Each run performed two public
synthetic controls, resolved 48 cases, stopped normally and passed the existing
offline consistency auditor. Raw exports and lifecycle records are retained in
[`assurance/source-loop-c529a84`](../assurance/source-loop-c529a84/README.md).
This closes an exact-head laboratory execution gap, not the independent or live
data gates.

At `022278b`, the source-bound selected PostgreSQL integration profile passed
**287 tests per interpreter** with zero failures, errors or skips. The original
PostgreSQL mutation catalog then returned exit 0 with **44/44 killed**, 44
clean baselines and normal owned-server stop. Raw process/JUnit evidence is
retained in
[`assurance/postgres-calibration-022278b`](../assurance/postgres-calibration-022278b/README.md).
The selected profile excludes forced-stop/crash suites. This is builder-side
calibration, not AEGIS or production certification.

The retained-evidence auditor is now included in strict mypy rather than
remaining outside the checked source set. Its160 focused regression cases
passed on each interpreter before commit. This changes the local evidence
review tool, not the canonical AEGIS repository or its held gates.

The PostgreSQL harness and source laboratory control chain now also pass strict
mypy across 33 configured source files. The focused source, soak, phased and
evidence suites passed **260 tests per interpreter**. At `df77a8e`, a fresh
source-bound v3 run under each interpreter completed both public synthetic
controls on separate owned PostgreSQL servers, with **48 resolved cases** each;
the offline auditor returned `CONSISTENT` twice. The raw receipts are retained
in [`assurance/source-loop-df77a8e`](../assurance/source-loop-df77a8e/README.md).
This is current-source builder proof, not independent certification.

The strict mypy gate now includes every first-party script under `tools` as
well as `src`: **48 files pass**, with Ruff clean. The focused mutation, phased
soak and reviewer capsule suites passed **123 tests per interpreter** after a
native-permission rerun on Python 3.14. Its first unprivileged attempt had six
`sandbox-exec` startup failures; those are recorded as an observed host
permission failure, not relabeled as passing tests.

The source endurance runner had a stale fixed cutoff of November 30, 2026.
Its bounded duration and optional explicit UTC deadline now govern new runs;
the offline auditor matches that rule. The 73 focused source-soak and audit
tests passed on each Python interpreter. At repaired commit `83d898c`, fresh
source-bound endurance runs on Python 3.12 and 3.14 each completed six public
synthetic controls, 144 resolved cases, six historical packet replays and normal
owned-server shutdown within a 120-second work budget. Both offline audits
returned `CONSISTENT`. Raw receipts are retained in
[`assurance/source-endurance-83d898c`](../assurance/source-endurance-83d898c/README.md).
This is builder-side endurance evidence, not independent assurance or real-data
discovery.
The retained packet also includes a rewrapped one-minute deadline extension;
the auditor rejected it with exit 1 after the outer hashes were updated.

At `a05c88b`, the source-bound native Python 3.14 unit supervisor reported
**1,414 passed**, zero failures, errors or skips, with clean source and installed
wheel identity. Its JUnit, child logs and manifest are retained in
[`assurance/native-unit-a05c88b`](../assurance/native-unit-a05c88b/README.md).
Hosted CI at the same commit completed successfully. This is builder-side unit
evidence; the selected PostgreSQL and independent assurance gates remain
separate.

At `aa51591`, the source-bound selected PostgreSQL profile also reported
**287 passed** on each of Python 3.12 and 3.14, with zero failures, errors or
skips. Its raw supervisor and JUnit receipts are retained in
[`assurance/current-postgres-profile-aa51591`](../assurance/current-postgres-profile-aa51591/README.md).
Forced-stop suites and independent assurance remain separate held gates.

At `3700a4a`, the original PostgreSQL catalog again returned **44/44 killed**
with 44 clean baselines, clean pinned source and normal owned-server shutdown.
The 444 raw files and verifier are retained in
[`assurance/current-postgres-mutations-3700a4a`](../assurance/current-postgres-mutations-3700a4a/README.md).
This calibration does not replace independent hostile review.

At pushed commit `b47c38fd75a2ae4ed701831473b2120f1541d791`, tree
`4e297d1ca191fe41f9461b183de74bf2249f87f9`, the branch was clean and
GitHub Actions run
[`47408841410`](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/47408841410)
completed successfully. The retained PostgreSQL mutation verifier is part of
that workflow. A separate read-only security scan request failed during service
startup because its inventory encountered an ignored live PostgreSQL socket in
`artifacts/`; it produced no scan ID or finding and is not counted as review.

The macOS isolation startup proof now also tests process creation denial with
a readable `/usr/bin/true` target. The reviewer transport capsule requires this
ninth control before dispatch. A native focused run passed 22 tests; the related
discovery and source laboratory regressions passed 45 tests, with Ruff clean and
strict mypy clean across 48 source files. This is a local sandbox control check,
not qualified Crew or Red Team activation or independent assurance.

The first source-bound run after that change completed both public controls but
the existing offline auditor rejected its new eight-check startup record. Hosted
CI at `6631394` and `7dfc82d` failed on historical audit compatibility; those
failures remain visible. The auditor now derives the required startup proof from
the run's pinned Git ancestry, preserving seven-check historical packets and
requiring eight checks for runs after the process-spawn proof. It no longer
requires the auditor's current source digest to equal a historical packet's
digest; the packet still binds exact source blobs at its claimed Git pin and its
declared installed-wheel inventory. The corrected auditor accepted the new run
as `CONSISTENT` with 48 resolved synthetic cases. A rewrapped copy missing the
new spawn check was rejected as `INCONSISTENT`. The full native Python 3.12 unit
suite then passed **1,416 tests** with zero failures or skips. These are
same-team consistency checks, not independent attestations. GitHub Actions run
[`47476974084`](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/47476974084)
completed successfully at the corrected commit.

At corrected commit `f94573f`, the source-bound loop completed again on Python
3.12.14 and 3.14.4. Each interpreter used a separate fresh owned PostgreSQL
server, resolved 48 public synthetic cases and passed the offline auditor. A
rewrapped first-cycle startup record with the process-spawn proof removed was
rejected at cycle 1 even after its outer hashes were recomputed. The two runs
and negative control are retained with raw bytes, SHA-256 manifest and
executable verifier in
[`assurance/source-spawn-f945`](../assurance/source-spawn-f945/README.md).

At `85a8e8f`, a six-cycle bounded endurance campaign on each supported Python
version completed 144 public synthetic source-bound cases, normal owned-server
shutdown and a `CONSISTENT` offline audit. All twelve worker startup records
included the process-spawn proof. The raw ten-file packet and verifier are
retained in
[`assurance/source-spawn-endurance-85a`](../assurance/source-spawn-endurance-85a/README.md).

At `d98fbd4`, hosted CI
[`47477693612`](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/47477693612)
passed with both retained source packet verifiers. Public reviewer transport
canaries then completed on Python 3.12 and 3.14 with the new nine-check startup
proof and zero model calls. One earlier 3.14 attempt failed closed at the
input-directory read-only check before any worker command; its cause is
unresolved. Its failure record and the two successful transport receipts are
retained in
[`assurance/reviewer-spawn-d98`](../assurance/reviewer-spawn-d98/README.md).
This does not establish qualified specialist dispatch.
Hosted CI at `ec6230a` completed successfully in
[`47478288005`](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/47478288005),
including the retained reviewer packet verifier and the new fail-closed
input-directory mode regression. This remains builder-side evidence.

The core mutation catalog at `e67667b` added an inversion of the process-spawn
denial proof. The clean-pin native campaign returned exit 0 with **33/33 killed**
and 33 clean baselines; the original 13/13 subset remained killed. The raw
receipts and two rejected archive-tampering controls are retained in
[`assurance/core-mutations-e67667b`](../assurance/core-mutations-e67667b/README.md).
Hosted CI at `e67667b` failed five mutation-runner tests because inserting the
new mutant in the middle changed frozen historical catalog prefixes. The raw
33/33 campaign remains bound to its own exact source. The catalog now appends
the new mutant after the original 32; the historical prefix tests and a direct
new-mutant detector passed in the focused rerun. The native worker also denied
`os.fork()` without an exec on both Python 3.12 and 3.14; a regression test now
covers that distinct process-creation path.
Hosted CI for repaired commit `9be0412` completed successfully in
[`47479236279`](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/47479236279).
The prior two failed CI runs remain visible at their own revisions.

At `9be0412`, fresh source-bound public loops on Python 3.12 and 3.14 each
resolved 48 synthetic cases on a separate owned PostgreSQL server, stopped
normally and passed the offline consistency auditor. Their ten raw summary,
heartbeat, cycle stream, lifecycle and audit files are retained in
[`assurance/source-current-9be`](../assurance/source-current-9be/README.md).
A bounded series of ten
source-bound deterministic reviewer transport attempts at that same pin also
completed, five per interpreter. Each recorded nine startup and eight scoped
controls, one worker task, zero model calls and held qualification. The prior
input-directory mode drift did not recur; its cause remains unresolved. The
30 raw reservation, receipt and operator files are retained in
[`assurance/reviewer-repeats-9be`](../assurance/reviewer-repeats-9be/README.md).
Its verifier accepts a clean packet copy and rejects two tampered copies.
None of these same-team checks establish independent reviewer activation.
The held input-directory mode failure now records the observed octal mode in
its diagnostic. A focused native test confirmed that a synthetic change to
`0o700` still denies dispatch before either scoped worker command, and two
public transport fixture cases passed. This improves forensics; it does not
identify the cause of the earlier transient drift.
A bounded Hypothesis regression now mutates otherwise valid public source
documents by byte replacement, insertion and deletion. The source importer
either admits a bounded parsed document or raises its explicit deny error;
51 source-import tests passed on each of Python 3.12 and 3.14, including 500
generated examples per interpreter. This is parser robustness evidence, not a
continuous coverage-guided fuzz campaign or evidence of live data quality.
At `bc24560`, the complete local native Python 3.12 suite first failed with
31 SysV guard compilation cases and 1,389 passes because the host's default
SDK 27 linker rejected its target architecture. A second run setting `SDKROOT`
failed the same 31 cases because that variable is not the test harness's SDK
selector. Both failed JUnit records are retained in the pinned native packet
described below.
Using the documented `GENESIS_TEST_SDK` path to installed macOS SDK 15.4,
the unchanged suite passed **1,420 tests**, zero failures or skips. The hosted
CI run at that exact commit also passed in
[`47480038253`](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/47480038253).

The pinned AEGIS source transport now rejects leaf symlinks, symlinked
ancestors and `..` aliases before a Git read. Forty-eight focused transport
and capsule tests passed, with Ruff and strict mypy clean. Public source-bound
canaries were then attempted on both Python versions, as recorded below.

At `b8bf003`, the canonical AEGIS path succeeded in a Python 3.12 public
canary, while a Python 3.14 attempt failed closed when the input directory
changed to `0o700`. A serial two-attempt rerun reversed those outcomes:
Python 3.12 held after a successful scope-probe return but before task launch,
and Python 3.14 completed. No failed attempt launched the reviewer task or
published operator success. A same-process local probe observed a worktree
directory change from `0o500` to `0o700` within 0.2 seconds; a separate
`/private/tmp` comparison held `0o500` for two seconds. This suggests a
workspace-specific permission normalizer, but its actor is unproven. The four
raw attempts and exact-pin verifier are retained in
[`assurance/reviewer-mode-b8`](../assurance/reviewer-mode-b8/README.md).
The strict mode check remains in place. Reviewer activation stays **HELD**.

At `634aaf8`, the reviewer transport capsule moved only its ephemeral public
input, scratch and excluded-canary staging to an owned `/private/tmp` root.
Durable reservations and operator records remain under `artifacts`. A fresh
attempt at the previous revision failed closed on checkout mode drift before
the task. At the new exact source pin, both public fixtures completed under
Python 3.12 and 3.14: each recorded nine passing startup controls, eight
passing scope controls, one fixed task and zero model calls. Staging roots
were removed after the attempts. The raw four-run packet and prior failure
are retained in
[`assurance/reviewer-staging-634`](../assurance/reviewer-staging-634/README.md).
This clears the observed worktree permission drift for deterministic transport,
but does not activate or qualify AEGIS reviewers.
The full native Python 3.12 suite at `634aaf8` passed **1,423 tests**, zero
failures or skips. Its raw JUnit and exact-pin verifier are retained at
[`assurance/reviewer-unit-634`](../assurance/reviewer-unit-634/README.md).
The full native Python 3.14 suite at `e2ce66f` also passed **1,423 tests**,
zero failures or skips. Its raw JUnit and exact-pin verifier are retained at
[`assurance/reviewer-unit314-e2`](../assurance/reviewer-unit314-e2/README.md).
At `6a7df77`, four further source-bound public transport canaries passed
under both Python versions with a ninth actual-scope control: the sandboxed
worker could not read the known public mission document outside its staged
inputs. A falsified failed checkout-read control prevented task dispatch in a
native regression test. The raw packet is retained at
[`assurance/reviewer-checkout-6a7`](../assurance/reviewer-checkout-6a7/README.md).
This is a stronger local boundary observation, not proof of protected-answer
custody or qualified Claude reviewer isolation.

At `049f89e`, four source-bound public canaries passed with a tenth scope
control denying reads from a known public file in the pinned AEGIS checkout.
Their raw records and tamper controls are retained at
[`assurance/reviewer-aegis-boundary-049`](../assurance/reviewer-aegis-boundary-049/README.md).
At `ce7b50e`, four further canaries passed with two nonmutating controls
denying write-open authority to public files in both source checkouts. The
raw records and tamper controls are retained at
[`assurance/reviewer-write-ce7`](../assurance/reviewer-write-ce7/README.md).
The local native Python 3.12 regression suite after the first change passed
**1,425 tests**; focused reviewer tests after the second passed **20 tests**.
Neither canary opened protected calibration keys or activated a model.
At `8a5398c`, the operator additionally required a successful nonmutating
host write-open of each public probe file before testing its sandbox denial.
Four new source-bound canaries passed, retained at
[`assurance/reviewer-baseline-8a5`](../assurance/reviewer-baseline-8a5/README.md).
The focused reviewer suite passed **21 tests**. This still does not qualify
Claude reviewer isolation or independent assurance.
At `9b14a25`, the complete native Python 3.14 suite passed **1,428 tests**,
zero failures or skips. Its raw JUnit and exact-pin verifier are retained at
[`assurance/reviewer-unit314-9b14`](../assurance/reviewer-unit314-9b14/README.md).
At `646a30f`, the local workflow's 40 retained evidence verifiers passed,
the synthetic negative fixture returned `NO_DISCOVERY`, and core mutation
calibration killed **33/33** planted defects with 33 clean baselines.
The local verifier and negative-control records are retained at
[`assurance/local-workflow-646`](../assurance/local-workflow-646/README.md).
The exact-pin mutation records are retained at
[`assurance/core-mutations-646`](../assurance/core-mutations-646/README.md).
GitHub Actions remains blocked before job steps by the account limit, so
these results are local builder checks rather than hosted CI evidence.
At `6ef1fcf`, the complete native Python 3.12 suite passed **1,428 tests**,
zero failures or skips. Its raw JUnit and exact-pin verifier are retained at
[`assurance/reviewer-unit312-6ef`](../assurance/reviewer-unit312-6ef/README.md).
At `3cfc06f`, reviewer transport cleanup moved before success publication.
The focused native suite passed **23 tests**, including injected cleanup
failure and silent noncleanup. Four source-bound public canaries then passed
on both runtimes with staging cleanup confirmed in each receipt. Their
records and semantic tamper controls are retained at
[`assurance/reviewer-cleanup-3cf`](../assurance/reviewer-cleanup-3cf/README.md).
At `bffac14`, both complete native unit profiles passed **1,430 tests**
each with zero failures or skips. Their raw JUnit and exact-pin verifier are
retained at
[`assurance/reviewer-postfix-unit-bff`](../assurance/reviewer-postfix-unit-bff/README.md).
At `c82ed00`, the outer reviewer operator began checking the semantics of
the inner held receipt before publishing its own success. Fifty-three
focused native tests passed, including false-return injections. Four
source-bound public canaries then passed on both runtimes; their records
and semantic tamper controls are retained at
[`assurance/reviewer-outer-c82`](../assurance/reviewer-outer-c82/README.md).
At `14ee264`, the outer operator began binding its success record to the
original immutable reservation and checking that reservation again after
postflight. Focused native suites passed **55 tests per interpreter**, and
four public source-bound canaries passed. The exact-pin records and a
rebound-hash reservation negative are retained at
[`assurance/reviewer-reservation-14e`](../assurance/reviewer-reservation-14e/README.md).
At `84bde61`, the outer operator closed the inner success receipt to its
fixed field set and rejected contradictory source paths, command returns and
extra authority claims. Fifty-eight focused native tests passed, followed
by four source-bound public canaries. The exact-pin records and six packet
negative controls are retained at
[`assurance/reviewer-closed-84b`](../assurance/reviewer-closed-84b/README.md).
At `18bd1b8`, both complete native unit profiles passed **1,449 tests**
each with zero failures or skips. Their raw JUnit and exact-pin verifier are
retained at
[`assurance/reviewer-postfix-unit-18b`](../assurance/reviewer-postfix-unit-18b/README.md).
At `36d23e4`, a bounded twenty-attempt public reviewer transport soak
completed in 80.523 seconds with zero failed attempts, distinct identities,
confirmed staging cleanup and no model calls. Its exact-pin records and
verifier are retained at
[`assurance/reviewer-soak-36d`](../assurance/reviewer-soak-36d/README.md).

At `4ce6cc5`, the complete native PostgreSQL integration suite passed **376
tests**, zero failures, errors or skips, using a fresh owned server. The local
full-unit and PostgreSQL JUnit records, including both failed SDK selection
attempts, are retained in
[`assurance/native-current-bc-4ce`](../assurance/native-current-bc-4ce/README.md).
The packet verifier checks the source pins, bytes and counts. It does not turn
builder execution into independent certification.
At `e820bfa`, the complete native PostgreSQL integration profile also passed
**376 tests** on Python 3.14.4, zero failures, errors or skips. Its raw JUnit
and exact-pin verifier are retained in
[`assurance/postgres314-full-e820`](../assurance/postgres314-full-e820/README.md).
At `528b795`, the complete native Python 3.14.4 unit profile passed **1,423
tests**, zero failures, errors or skips. The raw JUnit and exact-pin verifier
are retained in
[`assurance/unit314-full-528`](../assurance/unit314-full-528/README.md).

At `a08a4f6`, the full Python 3.14 unit receipt was committed and pushed.
Hosted CI run [47482618211](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/47482618211)
failed before any job steps ran: GitHub reported that recent account payments
failed or the Actions spending limit needs to be increased. This is an external
account gate, not a test failure; no billing setting was changed. The preceding
run at `528b795` [passed](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/47482098717).
On the current checkout, Ruff, mypy and all 15 assurance verifiers selected by
the workflow completed with exit 0. This local result does not replace a hosted
CI run at `a08a4f6`.

At `cc4a46d`, the complete source-bound public synthetic loop was rerun on
Python 3.12.14 and 3.14.4 against separate fresh owned PostgreSQL servers.
Each run resolved 48 cases, completed positive `HELD` and negative
`NO_DISCOVERY` controls, shut down its server and returned `CONSISTENT` from
the offline auditor. The raw summaries, cycles, heartbeats, lifecycle records
and audits are retained at
[`assurance/source-current-cc4`](../assurance/source-current-cc4/README.md).
This is unsigned builder evidence; real data and independent assurance gates
remain held.

At `4024e9c`, the full core mutation catalog first returned **31/33 killed**
with two inconclusive clean baselines because this restricted shell denied
macOS `sandbox-exec`. The native-permission repeat on the unchanged source
returned **33/33 killed with 33 clean baselines**. Both actual attempts,
including raw failure outputs, are retained at
[`assurance/core-mutations-402`](../assurance/core-mutations-402/README.md).

At `e4b809b`, bounded source-bound endurance completed **20 cycles and 480
resolved synthetic cases on each Python version**. Both runs reached the cycle
limit, stopped their fresh owned PostgreSQL servers and returned `CONSISTENT`
offline audits. Positive controls stayed `HELD`; negative controls stayed
`NO_DISCOVERY`. The raw, exact-pin packet is
[`assurance/source-soak-e4`](../assurance/source-soak-e4/README.md).
The initial endurance tamper harness copied its verifier one directory too
deep, so an untouched copy failed for a path reason before tampering. That
made its original negative-control result inconclusive. The corrected harness
first requires an untouched copy to pass, then confirms that changed manifest
and archive bytes are rejected. The core mutation packet's negative control
also now requires an untouched copy to pass.
The same baseline-first tamper controls now cover the current source-loop and
full Python 3.14 JUnit packets. All four new packet controls are listed in the
hosted workflow and passed locally; GitHub's account gate still prevents the
workflow from starting.

At `6ae7340`, the complete current-revision PostgreSQL mutation campaign
returned **44/44 killed with 44 clean baselines**, unchanged source and normal
shutdown of its owned server. All 444 raw records, exact-pin verifier and
baseline-first tamper controls are retained at
[`assurance/current-postgres-mutations-6ae`](../assurance/current-postgres-mutations-6ae/README.md).

## Assurance gate disposition

The criterion-by-criterion decision is in
[`WEEK_ONE_EXIT_DECISION.md`](WEEK_ONE_EXIT_DECISION.md).

| Gate | Observed state |
| --- | --- |
| Five-primitive restricted offline loop | Implemented and executed on public synthetic controls, including current source-bound PostgreSQL runs at `cc4a46d` and 20-cycle endurance on both Python versions at `e4b809b`. |
| Source-matched local install and current-head controls | Verified by same-team hashes, retained source packets and SQLite histories at their stated pins. |
| Core mutation calibration | 33/33 killed with clean baselines at `4024e9c` under native Seatbelt permission. A prior restricted attempt at the same source had two inconclusive baselines and is retained. |
| Native tests and PostgreSQL integration | 1,420 unit tests passed on Python 3.12 at `bc24560` and 1,423 on Python 3.14 at `528b795`, with selected SDK 15.4; 376 full PostgreSQL integration tests passed on Python 3.12 at `4ce6cc5` and Python 3.14 at `e820bfa`. The earlier SDK failures remain retained. |
| PostgreSQL mutation calibration | 44/44 mutants killed with clean baselines at current-revision pin `6ae7340`; raw process records and native server lifecycle retained. |
| Canonical AEGIS v4 | Pinned, unchanged; original 91-test run had one skip and original mutation result was 66/68. |
| AEGIS Crew and Red Team | At the pinned AEGIS commit, all 22 definitions have one `tools:` declaration including Bash; 12 are Red Team. This is a static source check, not a runtime permission grant or isolation proof. Full qualified dispatch remains unproven. |
| Reviewer isolation and independent assurance | **HELD**. Source-bound public transport canaries now deny reads and write-open authority to known public checkout files, but installed reviewer Bash access is not isolated qualified specialist dispatch and no distinct signer is established. Protected-key custody remains unproven. See the [dispatch gate](AEGIS_REVIEWER_DISPATCH_GATE.md); prior mode-drift failures remain retained. |
| Hosted CI after evidence commit | **BLOCKED** before steps by GitHub account billing or Actions spending limit. The prior source head passed; current evidence receipt and 15 workflow verifiers passed locally. |
| Real sports forecasting proving ground | **HELD** pending licensed timestamped data, independently owned holdout and authorized provider/budget decisions. |
| Production certification | **NOT_CERTIFIED**. |

Block 00 details and A1/A2/A3 probe outcomes remain in
[`assurance/block00`](../assurance/block00/README.md). Canonical AEGIS was not
modified. The Zero-Day branch cannot claim those defects remediated in the
canonical verdict engine. The first week-one *engineering* milestone is a
working, bounded offline loop; the full acceptance and certification gates
remain open. Restricted week-two laboratory work can proceed without promoting
synthetic evidence to live discovery.

## Next authorized work

1. Continue protected reviewer transport and isolation work inside Zero-Day,
   proving denied access to calibration keys, hidden holdouts and writes before
   claiming independent dispatch.
2. Continue durable source-bound laboratory execution and recovery testing,
   with public negative controls and exact Git/artifact identities.
3. Obtain founder decisions for real data rights, provider credentials and spend
   cap, and an independent evaluator/signer before live or certified claims.

No paid calls, deployment, merge or canonical AEGIS edits occurred in this
checkpoint.
