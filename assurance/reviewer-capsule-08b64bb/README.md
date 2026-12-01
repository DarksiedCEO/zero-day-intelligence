# Task 2 reviewer capsule evidence

Both full unit lanes passed 1,236 cases after the three lifecycle fixes. They ran in the working tree based on `fede3adf9954f1eb178ec2f342cf439d2c5c3585`, before commit `08b64bb59d581fc914eff908a872134122fd2acf`, tree `17e2effedec5152d94fd13669de4dc1ff3672ba5`. Both captures label their source binding `UNCHANGED_WORKING_TREE_NOT_PINNED`. The verifier compared all 118 before-and-after hashes with the later Git blobs. Every final hash matched. The earlier 1,233-case matrix matched 116 of 118. Its capsule implementation and test file had different hashes, both also recorded by the advisory reviewer. [Matrix comparison](comparison.json) · [Original child waits](raw/reviewer-transport-work/full-unit-capsule-fixed-working-tree/commands.json)

The capability exercised was deterministic transport of public canaries under the local macOS Seatbelt policy version 2. Native capsule tests used the real OS runner and replaced the Git reference-loading step with a binding to public fixtures. The successful tests asserted identical returned and stored receipts, one task call, zero model invocations, zero finder records, UNVERIFIED reviewer activation and HELD qualification. Startup and actual-scope checks concern the tested same-host configuration. Successful test directories were temporary. The retained evidence for success is the test, JUnit and stdout, alongside original failure receipts from the separate diagnostic probes. Earlier source binding evidence is in the [transport protocol packet](../reviewer-transport-fede3ad/README.md).

## Executions and failures

| Working-tree stage | Recorded result |
| --- | --- |
| Before the capsule module existed | 11 capsule tests failed. |
| First native attempt | Two public fixture cases failed receipt equality, nine passed. The returned startup checks were a tuple while the stored JSON decoded as a list. Parent observed session 29775, chunk 7a336e, exit 1. |
| Returned command evidence regression | The post-return input-change control failed because the task command was absent from the failure record. The available response is retained before follow-up integrity checks in the corrected code. |
| First protocol and capsule selections | 40 passed on each interpreter. |
| First full unit matrix | 1,233 passed each on Python 3.12 and 3.14, with zero failures, errors and skips. Parent observed session 46584, chunk 0abb6c, exit 0. |
| Three new lifecycle regression tests | All three failed on the earlier behavior. The first candidate fix passed 41 of 43 focused cases. Two public fixtures still failed receipt equality for the newly retained startup checks. |
| Final focused protocol and capsule selections | 43 passed on each interpreter. The coordinator observed both command exits 0. |
| Final full unit matrix | 1,236 passed per interpreter with zero failures, errors and skips. The original launcher recorded both child exits 0. The parent observed session 4476, chunk 2b8daa, exit 0. |

The raw directory preserves all nine focused JUnits, pytest output, both full matrices including their four JUnits, and the static-check attempts. Some earlier files with “green” in their names contain failures, including an intermediate Ruff line-length finding. The final scoped mypy log reports success in two files, and final Ruff output reports all checks passed. The full unit driver ran with warnings promoted to errors and the explicit MacOSX 15.4 SDK. No separate full PostgreSQL profile or real reviewer/model activation is attributed to these runs. [Raw executions](raw/reviewer-transport-work/) · [Attributed outer process observations](execution-receipts.json)

## Lifecycle corrections

1. The operator had received eight startup checks, including one named failure, but the failure record discarded the check and its diagnostic. The corrected implementation stores the returned typed checks before judging them. [Observed failure](raw/reviewer-capsule-lifecycle-attack/eight-check-observation.json)
2. An initial UTC read failure left an empty, exclusively created attempt directory. The corrected implementation persists and reads back the reservation before collecting the initial clock fields. The historical empty directory has no Git payload. Its observed contents are recorded directly in the probe result. [Recorded directory observation](raw/reviewer-capsule-lifecycle-attack/observations.json)
3. A mandatory pre-dispatch input read failed. The runner spy recorded zero task calls but the failure record declared one. The corrected count advances at the call to the runner, after preflight. The raw diagnostic used a synthetic runner and listener. [Observed discrepancy](raw/reviewer-capsule-lifecycle-attack/predispatch-observation.json)

These failures withheld completed receipts. They exposed defects in diagnostic retention and dispatch accounting. The original diagnostic records remain unchanged. Files named synthetic-answer-key and synthetic-credentials contain only the fixed public test marker. [Advisory report](raw/reviewer-capsule-lifecycle-attack/report.md) · [Raw three-test regression result](raw/reviewer-transport-work/capsule-lifecycle-red.xml)

## Rechecking this packet

Run `python3 -I -B assurance/reviewer-capsule-08b64bb/verify.py` from a checkout retaining the pinned Git objects. It checks exact inventory membership and all file lengths and hashes, original source mappings, nested inventory, focused and full JUnit counts, direct matrix exits, both source maps, assigned historical failure records and Git snapshots. It runs no capsule, database, model or test suite. The captured path set is the matrix driver's explicitly selected source/test/configuration set.

The eight files under pinned/ are exact Git blobs. The two files under pre-fix-reconstructed/ were reconstructed during curation from the reviewed text and those later blobs. Their bytes match both the original advisory hashes and the earlier full matrix hashes. The fixture inputs, operator failure JSON and diagnostic program outputs are copied from the original experiment. [Raw origin mapping](raw-origins.json) · [Complete inventory](inventory.json)
