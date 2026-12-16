# Week-one certification handoff

**Status: HELD. Production: NOT_CERTIFIED.** This is an assignment and evidence
index, not a verdict. Do not promote builder results to independent assurance.

## Current December 16 source-bound checkpoint

**Later December 16 update:** The branch has since been pushed through
`ca77d735c97b342841d248e8ace2ea2ce58a4565`. The first hosted run at
`cf17713` failed at a historical archive-path portability check; seven
verifiers were repaired without rewriting their archived evidence. The next
[hosted run at `032560e`](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/49849064713) passed 1,946 tests and killed 76/76 general mutants; its artifact ZIP and contained JUnit, negative-control and mutation records were inspected. The later
[run at `ca77d73`](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/49853219613) also passed 1,946 tests, the negative fixture and 76/76 general mutants; its [artifact hashes are indexed](../assurance/hosted-ci-ca77d73/README.md). The packaging leak found by an advisory AEGIS runtime
reviewer was repaired and independently rechecked at `032560e`. See the
[Crew advisory record](AEGIS_CREW_ADVISORY_2026-12-16.md). This paragraph
supersedes the earlier local-only GitHub statements below; certification
remains held.

At `874e58f68f3180dfb94a740958f05c052df040f3`, a new owned PostgreSQL
child-process test exercises the committed-resolution/pre-ledger-stage crash
boundary. The phased-controller file passed 74 tests on each of Python 3.12
and 3.14. The [source-bound recovery index](../assurance/phased-sigkill-874e58f/README.md)
records commands, JUnit hashes and the independent reproduction limit.

The latest tested implementation source is
`da9b63b96cd52e15776d237c4426f3d2ab15bc7c`, tree
`8f6994469c8d167f8d71e093f1d59129bca9e236`.
The local fixed profiles passed 1,945 unit and 610 selected PostgreSQL tests
on each of Python 3.12 and 3.14, with zero failures/errors/skips; 76/76
general and 104/104 PostgreSQL planted defects were caught. The separate
phased-controller and contract suites passed 106 tests on each interpreter.
Ruff and mypy passed. The exact [builder evidence index](../assurance/phased-isolated-scout-da9b63b/README.md)
records the artifact hashes and a verified local restore bundle. The
phased Scout and Synthesizer paths recheck cutoff before staging; phased Scout
now uses the bounded isolated metadata adapter. The data-only Scout
contract and static pinned AEGIS 22-role grant inventory do
not activate specialists. The installed hook observation does not prove
reviewer isolation. The [nine-row MVP matrix](MVP_ACCEPTANCE_MATRIX_2026-12-13.md)
still counts four builder demonstrations, two partial requirements and three
unmet requirements. Real licensed data, independent reviewer and holdout
custody, qualified full AEGIS Crew and Red Team dispatch, a distinct signer and
hosted CI at the newest revision remain open. The `da9b63b` checkpoint and
subsequent implementation commits were pushed to the authorized branch.

## Completed local engineering slice

The phased controller now routes Scout through the isolated metadata adapter.
The current worker digest is bound to the definition and replay contract.
Sandbox, worker, authority and cutoff failures are tested without a false
`SCOUTED` stage. The separate phased suites and two planted defects cover
these paths at `da9b63b`. This remains an unqualified local laboratory
dispatch. The changed definition digest is an intentional replay boundary;
previously recorded prefixes require explicit migration if cross-revision
replay becomes a product requirement. Version 2 public-synthetic input now
rejects out-of-range probabilities before mission registration; this is a
documented invalid-input tightening, not a claim of historical compatibility.

## Current December 13 local-only update

The current tested source is `d360cc69377368806e51d4827d1945bbffb30f09`,
tree `5a0381f28a383470839d31835180d87e106690ac`. Its retained builder
evidence records 1,746 unit and 503 selected PostgreSQL tests on each of
Python 3.12 and 3.14, 117 local replay verifiers per version, 69/69 general
and 77/77 PostgreSQL mutations caught. The held synthetic integration
packet is byte-identical across both Python versions. The latest local
readiness result remains `HELD`/`NOT_CERTIFIED`. See the
[acceptance matrix](MVP_ACCEPTANCE_MATRIX_2026-12-13.md) and
[source-bound status](FORTRESS_LAB_STATUS_2026-12-12.md). AEGIS's full
original local mutation campaign caught 66/68, with two survivors. Qualified
independent dispatch, protected holdout custody, a distinct signer, hosted
CI and real licensed/provider-backed execution are still open.

## Current local-only update

The latest source-bound builder checkpoint is `c1757dd`, tree
`a868e04d7f9aaee8493c7150a1fd56a6c006af7c`: 1,635 full unit tests,
497 selected PostgreSQL tests and 101 local workflow verifiers passed on
each Python version. The PostgreSQL mutation campaign caught 74/74 planted
faults and the general campaign caught 54/54, including a detector for
bypassing the transient evidence ledger's write lock. The lock prevents
concurrent callers to one process-local ledger from exceeding its retained
data limits. Exact receipts and limits are indexed at the top of the
[December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md). These
builder results do not lift independent assurance, protected holdout,
hosted CI or certification holds. No GitHub action occurred.

The local laboratory workflow now includes verification and altered-packet
checks for the latest five source-bound packets and the post-lock source
smoke packet. Its YAML passes local `actionlint`, and the source smoke
commands passed with `uv run --offline`. This is workflow preparation only;
no hosted runner executed these new steps.
The additional [20-cycle source endurance packet](../assurance/source-soak-820-endurance/README.md)
records 480 public synthetic cases on Python 3.12 and passed the offline
consistency audit and three altered-packet controls. It is now named in
the local workflow; that step has not run on GitHub.
The [matching Python 3.14 endurance packet](../assurance/source-soak-42d-endurance-314/README.md)
also records 20 cycles and 480 synthetic cases with a consistent offline
audit and 3/3 altered-packet rejections; its workflow step is likewise unrun.

[Block 19 evidence decay](BLOCK19_EVIDENCE_DECAY_HANDOFF.md) now has a local
controller-owned expiry operation and `STALE` propagation. Direct unqualified
`STALE` promotion remains denied. Its source-bound verification is indexed
separately from the historical checkpoint above. [Block 20 readiness](BLOCK20_QUALIFICATION_READINESS.md)
remains a builder consistency inventory; independent qualification is held.

## Earlier local-only update

The earlier source-bound builder checkpoint is `919ec39`, tree
`156ec9403fdf920b6e8bc7dbb2681d0fa0c430ca`: 1,634 full unit tests,
497 selected PostgreSQL tests and 101 local workflow verifiers passed on
each Python version. The PostgreSQL mutation campaign caught 74/74 planted
faults and the general campaign caught 53/53 with native permissions. The
transient evidence ledger now bounds retained records, distinct source
bytes and span quote bytes, including binding receipts; a same-team review
found no material bypass. Exact receipts and limits are indexed at the top
of the [December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md).
These builder results do not lift independent assurance, protected holdout,
hosted CI or certification holds. No GitHub action occurred.

## Earlier local-only update

The earlier source-bound builder checkpoint is `f4efc73`, tree
`c229de007f5350c8528e38bb53d10f570b55362e`: 1,611 full unit tests,
497 selected PostgreSQL tests and 101 local workflow verifiers passed on
each Python version. The PostgreSQL mutation campaign caught 74/74 planted
faults and the general campaign caught 49/49 with native process
permissions. The PostgreSQL evidence journal and forecast book now reject
oversized stored catalog expressions on reopen; their focused suites and
same-team read-only reviews found no material issue. Exact receipts and
limits are indexed at the top of the
[December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md).
These builder results do not lift the independent assurance, protected
holdout, hosted CI or certification holds. No GitHub action occurred.

## Earlier local-only update

The earlier source-bound builder checkpoint is `ab79762`, tree
`36df518fe0b9deefcee9481a83905ef214f7df04`: 1,611 full unit tests,
489 selected PostgreSQL tests and 101 local workflow verifiers passed on
each Python version. The PostgreSQL mutation packet caught 74/74 planted
faults and the general mutation packet caught 49/49 with native process
permissions. The first general mutation attempt left two process controls
inconclusive under the default sandbox; its report is retained. All five
packets verified and 17 altered-packet controls were rejected. Exact
receipts and limits are indexed at the top of the
[December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md).
Same-team evidence does not lift independent assurance, protected holdout,
hosted CI or certification holds. No GitHub action occurred.

## Previous SQLite ledger checkpoint

The previous source-bound builder checkpoint is `a82cc60`, tree
`13208afeabcf1bb51d1a9a1fef054196c9419ed3`: 1,609 full unit tests,
485 selected PostgreSQL tests and 101 local workflow verifiers passed
on each Python version. The offline SQLite mission ledger now validates
preexisting schema without repairing stored data; the focused suite
passed 64/64 per interpreter. Its same-team read-only review found no
material issue. The 74/74 PostgreSQL mutation packet at `d409806`
predates the SQLite guard and does not calibrate it. Exact receipts and
limits are indexed at the top of the
[December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md).
These same-team checks do not lift independent assurance, protected
holdout, hosted CI or certification holds. No GitHub action occurred.

## Previous marker and queue checkpoint

The previous source-bound builder checkpoint is `616b763`, tree
`5bd4d548acc002e90f8f6994b7453b107b2e4e53`: 1,600 full unit
tests, 485 selected PostgreSQL tests and 101 local workflow verifiers
passed on each Python version, with a persisted synthetic negative result.
Python 3.14's first full unit attempt had one native test-process timeout;
the isolated test and one complete rerun passed without relaxing the
threshold. The failed attempt is retained. The owned mutation campaign
at `d409806` killed 74/74 planted faults after retargeting one outdated
detector; the initial 73/74 run remains recorded. Exact receipts and
limits are indexed at the top of the
[December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md).
These same-team checks do not lift independent assurance, protected
holdout, hosted CI or certification holds. No GitHub action occurred.

## Previous builder checkpoint

The previous source-bound builder checkpoint is `4df18a7`, tree
`7f879ab4736eebfd968a76d6cf90c4db7b5f8bc3`: 1,598 full unit tests,
432 selected PostgreSQL tests and 101 local workflow verifiers passed on
each Python version. Its three retained packets verified and rejected
11 altered-packet controls. Its owned PostgreSQL mutation checkpoint
at `71ff5b5` killed 67/67 planted faults; its packet verified and rejected
three altered-packet controls. The first mutation attempt was inconclusive
for one stale calibration target and remains recorded as such. Exact
receipts and storage-scope limits are indexed at the top of the
[December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md).
This does not lift independent assurance, protected holdout, hosted CI or
certification holds. No GitHub action occurred.

## Earlier checkpoints

The earlier source-bound builder checkpoint is `6a7496d`, with 1,597 full
unit tests, 356 selected PostgreSQL tests and 101 workflow verifiers passed
per Python version. The 63/63 owned PostgreSQL mutation packet at `1984a01`
includes four forecast-table guards. Exact receipts are indexed at the top
of the [December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md).
This does not lift the independent assurance or certification hold.

An earlier runtime source is `cbf0b44` with fail-closed forecast-book table
validation. The corrected source-bound checks at `1dcf11c` are indexed
at the top of the [December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md).
An earlier unit run found four stale mutation-catalog assertions; the
corrected 1,596-test profiles passed on both Python versions. The local
63/63 owned PostgreSQL mutation campaign at `1984a01` includes four
forecast-table guards. These are
same-team checks and do not lift the HELD certification gate.

An earlier runtime source is `1f99cb83ccdeac150a2b430e6a9dae0ea0d5cc28`
with fail-closed evidence journal and heads schema validation. Its corrected
source-bound unit, selected PostgreSQL and replay receipts are indexed at
the top of the [December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md).
The first unit run exposed two fixture failures, which were corrected and
rerun. A local owned PostgreSQL campaign at `a096338` killed 59/59 planted
defects, including four evidence-table faults; neither result is independent
assurance. GitHub remains paused by
the founder and certification remains HELD.

An earlier source-bound producer commit is
`105f29a7d6dbce29517a82cc35056afb75e84229`, with an explicit queued
synthetic source laboratory command and cross-interpreter offline audit.
Its same-team receipts and remaining blockers are indexed at the top of the
[December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md). The run
composes existing dispatchers but does not demonstrate a live provider,
hidden evaluation or independent assurance. GitHub remains paused by the
founder, and certification remains HELD.

An earlier runtime source is `e4dc3eba4bfe61e52b935a90ea78fc7cd9298514`
with fail-closed queue schema validation. Its local mutation and
source-bound verification packets are indexed at the top of the
[December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md). That
same-team PostgreSQL campaign caught 55/55 planted defects. These results
do not lift independent assurance or certification gates. GitHub remains
paused by the founder.

An earlier runtime source is `7ea820798cb23de70c51c176ae59fe4cfc321366`
with read-only HELD reconciliation snapshots. The 53/53 local PostgreSQL
mutation packet and the source-bound unit, PostgreSQL and replay packets are
indexed at the top of the
[December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md).
These are same-team observations; the queue and source reads are not an
atomic exactly-once proof. GitHub remains paused by the founder.

An earlier runtime source is `347a4d890b15e263df381642e7bda404dfb60fae`
with a read-only queue inspection snapshot and one composed synthetic queued
preparation-to-completion integration test. Its source-bound checks and
remaining gates are indexed at the top of the
[December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md). Inspection
does not authorize a retry or settle an ambiguous cross-ledger outcome.
GitHub remains paused by the founder.

An earlier runtime source is `64cfcf621cd80a230c936bf526d9a370c1ed64dd`
with a bounded synthetic completion dispatcher and atomic job-ID filtering.
Its source-bound unit, PostgreSQL and replay packets are indexed at the top
of the [December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md).
These are same-team checks. The later owned PostgreSQL mutation packet at
`b29cf0c478fa8fa709fb421ebe4d88651aaaa000` caught 51/51 planted
defects, including four new queue and completion dispatcher faults. All
independent certification gates remain open. GitHub remains paused by
the founder.

The earlier local preparation dispatcher and mutation checkpoint is indexed
at the top of the [December 12 Fortress status](FORTRESS_LAB_STATUS_2026-12-12.md).
Its runtime source was `9baffe9a13826059300451c71044a18ef4f7061d`;
later verification and packet commits are same-team evidence. The selected
PostgreSQL profile at that earlier pin included preparation dispatch and passed 300 tests per Python
version; the core and owned PostgreSQL mutation campaigns at that time each caught
47/47 planted defects. These records do not lift any certification gate.
GitHub remains paused by the founder.

The producer pins below are the historical handoff baseline. The later
[December 12 Fortress checkpoint](FORTRESS_LAB_STATUS_2026-12-12.md) lists
the local-only source-bound unit and PostgreSQL packets, workflow
replay, mutation calibration, reviewer-scope canaries and bounded endurance
receipts. An earlier runtime code change was `901dad3df9023391caf6116c88c85839338c3d00`
(tree `b4fad484259125858cab05270321ecdbea77ea5f`); it passed 1,570
unit tests on each Python version. The later PostgreSQL profile at
`bc421c314e7dfc881c8c2e3a83d1ed099ef3293c` passed 288 on each.
These are same-team records. An independent operator must select and reproduce
the exact final review revision; neither these results nor the local branch
HEAD lifts the gate below. GitHub has not been contacted during this update.

## Exact material to review

Repository: `DarksiedCEO/zero-day-intelligence`, branch
`codex/genesis-implementation`. The tested runtime source producer is commit
`f079bc985a0a0b817d6aa811b1bd34fb1fa06dea`, tree
`07284d34f215c798fdecb28d79e2b8e89219f753`. Its source-bound unit,
PostgreSQL, and replay packets were retained at commit
`d722f1c555ba031ab68613c828a92e351ee72181`, tree
`8dc44b6eb55c153601027e1492b4f97d4ab887ab`. The mutation campaign
ran at that clean commit; its packet was retained at
`07d9435137f3ec2b3f2fd71fb9be0885fc1602d6`. Check the final branch
HEAD and diff from these pins before review; later documentation commits are
not evidence that the runtime was rerun.

Canonical AEGIS v4 reference: `DarksiedCEO/aegis-claude-code`, commit
`7085b69661fb7e83557f74e0a75b74c7ca9e8e6a`, tree
`9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`. The 22 Crew definitions,
including 12 Red Team definitions, are inventory only until actual qualified
dispatch is proved. Do not modify canonical AEGIS as part of this handoff.

## Founder or account administrator: restore hosted CI

The [latest observed workflow run](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/48931606708)
targeted `07d9435` and failed before any step, with no runner assigned.
GitHub's annotation says recent account payments failed **or** the spending
limit needs to be increased. The repository cannot distinguish which account
setting is responsible.

1. In the owning GitHub account's **Settings → Billing & licensing**, inspect
   payment information, any failed payment, Actions usage, and **Budgets and
   alerts**. Resolve the specific account issue; do not send payment details
   to the implementation team. GitHub's current [Actions billing guidance](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
   and [budget instructions](https://docs.github.com/en/billing/how-tos/set-up-budgets)
   explain these controls.
2. Once GitHub shows Actions available, rerun the failed workflow on the
   intended review commit or push an authorized documentation-only trigger.
   GitHub documents [rerunning workflows](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs).
3. Record the run URL, exact head SHA, runner identity, every step's result,
   test totals, failures and skips, and artifact hashes. A zero-step failure
   is still **CI_NOT_EXECUTED**.

Do not change a budget or incur charges without the account owner's explicit
spending decision. Making the repository public is not a substitute for
resolving a failed payment or account budget setting.

## Independent assurance operator: qualify and dispatch AEGIS

Assign a person or organization **outside the implementation team** to own
the reviewer runtime, its access policy, calibration answers, hidden holdouts,
and final signature. Grant only the access required to read the pinned source
and evidence. The implementation owner must not be able to change reviewer
policy, protected answers, evaluation thresholds, or the final verdict.

The operator must demonstrate, under the same identity and launch path used
for real reviewers:

1. Protected answers, holdouts, and production credentials are absent from
   reviewer-readable scope. Reads outside the staged public input fail.
2. Writes to the implementation branch, Git metadata, canonical AEGIS,
   evaluation policy, and other out-of-scope paths fail. Process and network
   permissions follow explicit grants, with executable negative controls.
3. Each actual Crew and Red Team dispatch records definition hash, task and
   input hash, model/provider identity, tool grants, runtime identity, target
   commit/tree, output hash, exit status, and budget. Installed agent files or
   a configured hook alone do not satisfy dispatch.
4. Independent reviewers reproduce the claimed behavior, test counterclaims,
   resolve material findings, and submit signed evidence to the deterministic
   AEGIS verdict engine. The builder cannot sign or certify its own work.

The detailed boundary is in [AEGIS reviewer dispatch gate](AEGIS_REVIEWER_DISPATCH_GATE.md).
If any proof is missing, retain **HELD / NOT_CERTIFIED**.

## Data and evaluation owner: run one real bounded mission

The proposed first domain is sports forecasting research without wagering.
The data owner must supply a licensed, timestamped source, source terms and
retention rules, resolved binary outcomes, and a separately controlled
chronological holdout. The evaluation owner must freeze predictions, cutoff
time market probabilities and statistical baselines before outcome access;
then independently recompute Brier score and logarithmic loss. Closing market
probabilities are retrospective comparators only. A negative-control mission
must be able to conclude that no meaningful discovery exists.

Record the data version and hashes, license and provenance, collection and
cutoff timestamps, provider/model identity, authorized spending ceiling,
frozen predictions and baselines, holdout custody, score code, uncertainty,
and complete run artifacts. No paid provider call or data license purchase is
authorized by this document. Offline synthetic fixtures establish mechanism
behavior only; they cannot demonstrate real predictive skill.

## Builder evidence ready for independent reproduction

At the exact producer pin, both Python 3.12 and 3.14 passed 1,495/1,495
source-bound native unit tests, 288/288 selected PostgreSQL tests, and
101/101 retained local workflow verifiers plus one fresh persisted synthetic
negative mission. The clean-pin mutation campaign at `d722f1c` killed
43/43 planted defects with 43 clean baselines and 13/13 original calibration
mutants. These are builder results. Reproduce and challenge the packets:

```sh
.venv/bin/python assurance/native-unit-f079/verify.py
.venv/bin/python assurance/native-unit-f079/negative.py
.venv/bin/python assurance/selected-postgres-f079/verify.py
.venv/bin/python assurance/selected-postgres-f079/negative.py
.venv/bin/python assurance/local-replay-f079/verify.py
.venv/bin/python assurance/local-replay-f079/negative.py
.venv/bin/python assurance/mutations-d722/verify.py
.venv/bin/python assurance/mutations-d722/negative.py
```

The [current engineering checkpoint](GENESIS_STATUS_2026-12-11.md) records
the source history, earlier failed preflight, and exact local test scope.

## Exit rule

Week one is complete only when hosted CI has actually run and passed at the
reviewed revision, the bounded real-data mission has independently owned
holdout evidence, qualified AEGIS Crew and Red Team review has reproduced the
revision and resolved material findings, and a distinct signer has issued
the deterministic verdict. Record the final commit/tree, all reviewer and
operator identities, raw artifacts and hashes, skipped tests, residual risks,
and the verdict. Any missing gate retains **HELD**; no automatic merge or
production deployment follows from this handoff.
