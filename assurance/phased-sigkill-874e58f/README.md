# Owned PostgreSQL resolution recovery — local builder evidence

Tested source: `874e58f68f3180dfb94a740958f05c052df040f3`, tree
`970a010cf680ae299973f1b213a2a448837b6896`.

The new `test_sigkill_after_resolution_commit_recovers_without_skipping_stages`
uses a separate owned child process. It waits for the child's resolution
commit marker, kills only that child PID, confirms the database has the
resolution while the ledger still has three pre-experiment stages, then
reconstructs the controller and book. Exact replay reaches a seven-stage
`HELD` packet; changed outcomes are denied. This is a local recovery test,
not production crash qualification.

| Local run | Result | JUnit SHA-256 |
| --- | --- | --- |
| Python 3.12 focused child-process test | 1 passed, exit 0 | `94ec223aa4a9309d30f142e87b7638b015edcd2a1d3fc093dfa2123b4c8021ad` |
| Python 3.14 focused child-process test | 1 passed, exit 0 | `fd59d0c7bd983257f8206a8022db9c6e1b2395f168403ded95e1b412a57117a5` |
| Python 3.12 phased-controller PostgreSQL file | 74 passed, exit 0 | `3214f0de8f458e0ceefc87262ce8487cecebe1ac77f66bf5005a5b3c38aaee89` |
| Python 3.14 phased-controller PostgreSQL file | 74 passed, exit 0 | `2d3b073079643cd89ec04736d397183815de24339a591eb877a4ca8ae7170456` |

The commands used `.venv/bin/pytest` and `.venv314/bin/pytest` with
`GENESIS_TEST_SDK=/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk`.
The owned PostgreSQL fixture used the local verified binary manifest and a
temporary session. Ruff and `git diff --check` exited 0 before commit.

An advisory AEGIS reliability finder attempted the focused test from a clean
detached clone but stopped during fixture setup because the clone lacked the
verified PostgreSQL binary manifest. It ran **zero test bodies** and recorded
`INSUFFICIENT_EVIDENCE`. A later advisory rerun at `ca77d73` used a
builder-supplied offline PostgreSQL 18.7 archive (SHA-256
`727d75f0fbbd413d9f9a5b8ae67c5bb364d015eb548715e3d6fa0e665da1efbc`),
validated its digest and internal manifest, and passed the focused test twice
in a detached subject clone with fresh owned sessions. The reviewer recorded
2 executed, 2 passed, 0 failed/errors/skips and retained the gate as
`INSUFFICIENT_EVIDENCE`. Independent binary provenance and signer custody
remain open.
