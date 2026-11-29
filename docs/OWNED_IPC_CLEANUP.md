# Exact owned SysV PostgreSQL shim guard

`tools/owned_sysv_shm.c` is a finite native guard for a precisely identified
unattached 56-byte PostgreSQL SysV shim. It is not a global IPC cleaner, process
manager, authorization service or server launcher. It performs no IPC discovery,
creation, attachment, process signal or kernel-setting change.

## Caller authority and build

The parent must capture an immutable token while its own retained PostgreSQL
Popen is ready: actual child PID; intact private owned marker and exact data path;
postmaster.pid line1 matching that retained child, line2 matching the data path,
line3 start epoch and line7 key/ID. Validate bounded regular nofollow/single-link
files before capture. A mutable PIDfile, agent text or observed UID alone never
grants removal authority. After the same child is reaped, the parent may invoke
this guard using that token. Deleted or replaced PIDfiles cannot redirect an
already captured token. Lifecycle integration is a separate implementation step.

Compile against the existing local macOS SDK using a fixed trusted compiler;
record source, compiler, SDK, argv and executable hashes. The parent must verify
the resulting executable hash before invocation, use fixed argv without a shell,
scrub its environment, bound output and apply a short timeout. The guard uses the
SDK's native `struct shmid_ds` rather than guessing a ctypes ABI. It refuses
set-ID execution. This stage does not provide a compiler installer or a runtime
fallback to an unverified binary.

## Closed interface

Arguments are exactly `--check` or `--remove`, then decimal ID, key, retained PID
and start epoch. ID is 0..INT_MAX; key is **1..INT_MAX**; PID is 2..INT_MAX; epoch
is 1..INT64_MAX and must fit native time_t. No signs, whitespace, prefixes,
floats, leading zeros or extra arguments are accepted.

**IPC_PRIVATE (key0) is rejected before any IPC syscall.** A SysV
`shmget(IPC_PRIVATE,56,0)` creates a segment even without IPC_CREAT, so omitting
creation flags alone would be insufficient. Lookup here uses only a validated
non-private key and flags0.

The guard performs two finite exact-key lookups and typed IPC_STAT checks. Each
lookup must return the supplied exact ID. Both snapshots must have owner UID and
creator UID equal to effective UID, creator PID equal to the retained PID,
shm_ctime equal to the retained start epoch, size56 and zero attachments. ctime
means the kernel's **last shmctl change time**, not authenticated creation time;
strict equality is a conservative association check. Any mismatch denies.

`--check` stops without mutation. `--remove` alone may then issue IPC_RMID on that
exact ID. It verifies the ID is absent afterward and never retries removal
against another ID or key. A missing lookup key alone is insufficient to report
absence: exact-ID IPC_STAT must also report EINVAL. EIDRM can indicate pending
deletion with live attachments, so it is conservatively uncertain, not confirmed
absence. Lookup EINVAL may mean an existing undersized foreign segment and is
also an error, not absence.

The JSON result is bounded, contains only constant labels and validated/native
numeric values, and is emitted once. Exit codes:

| Exit | Meaning |
| --- | --- |
| 0 | CHECKED, or REMOVED with exact-ID absence confirmed |
| 64 | INVALID_ARGUMENT; no IPC syscall |
| 65 | DENIED identity, attachment, key/ID association or set-ID execution |
| 66 | ABSENT exact ID confirmed; no removal performed |
| 70 | ERROR or uncertain kernel/removal result |
| 74 | Output failure; caller must not infer a successful receipt |

No result turns a forced PostgreSQL shutdown into a successful run. Parent
cleanup failure must remain a lifecycle fault; retain the original records and
IPC receipt. Normal process exit and IPC cleanup are separate facts.

## Race and evidence limits

SysV has no atomic compare-and-remove operation. Rechecking narrows the interval;
it does not prevent a malicious same-UID process from racing between final
IPC_STAT and IPC_RMID. That hostile-host race is outside this guard's claim.
NATTCH above zero always denies; no live segment is deliberately marked for later
deletion. Never use same UID, size56 or a PostgreSQL-looking key alone to remove
preexisting objects.

`tests/test_owned_sysv_shm.py` compiles the actual C source against the SDK with a
test-only fake kernel. It checks strict parsing, no-private-key/no-syscall behavior,
identity drift, attachments, exact action selection and uncertain removal states.
The test SDK defaults to `xcrun --sdk macosx --show-sdk-path`; a deliberately
declared `GENESIS_TEST_SDK` may select a compatible installed local SDK. The exact
resolved SDK path, selection source, compiler argv and source/shim/binary hashes
are retained in each test's `build-manifest.json`. Missing or incompatible SDKs
fail the check; there is no silent skip or fallback. The shim verifies the exact
lookup key42, size56, flags0 and exact IPC_STAT counts for normal check/removal.
On the current local host, the default SDK resolves to MacOSX27.0 but the existing
linker rejects its `arm64e.x1` libSystem metadata. That default-profile failure is
retained. The explicitly selected installed MacOSX15.4 SDK passes the guard tests:

```sh
GENESIS_TEST_SDK=/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk \
  .venv/bin/python -m pytest tests/test_owned_sysv_shm.py -q
```

This is a declared compatibility profile, not an automatic fallback or evidence
that the incompatible default SDK passed.

Mocked IPC_RMID calls are not actual native cleanup proof. No real segment is
created by that pytest file. Separately authorized native control evidence is
retained under `artifacts/ipc-guard-stage1/native-control`: one fresh positive-key
IPC_EXCL0600 segment was created by a specific retained fixture Popen. Actual
attached check/removal attempts were denied; wrong ID/key/PID/start checks were
denied; the detached object passed check. After the creator was reaped, only that
exact synthetic segment was removed and its exact ID confirmed absent. Compiler,
SDK, helper/fixture hashes and command/exit/raw-output receipts are retained.
This is same-host helper calibration, not PostgreSQL lifecycle integration or
independent assurance. It removed no preexisting segment. Historical orphan
cleanup remains a separate root action after fresh proof/guard checks; unrelated
or attached segments must remain untouched.
