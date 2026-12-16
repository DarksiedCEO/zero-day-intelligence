# Offline reviewer process isolation

`zero_day.isolation.SandboxRunner` executes one authorized offline command inside
macOS Seatbelt (`/usr/bin/sandbox-exec`). Unsupported platforms, unavailable
Seatbelt, and unavailable resident-memory measurement fail closed. There is no
unsandboxed fallback and no shell command parsing.

## Contract

`run(argv, *, read_roots, write_root, timeout_seconds=5,
max_output_bytes=65536)` returns `SandboxResult(returncode, stdout, stderr)`.
Executables must be absolute and resolve to executable regular files. Scope paths
must already exist. User-provided scope symlinks are rejected; `/tmp`, `/var` and
`/etc` are recognized system aliases and canonicalized. Seatbelt resolves targets
of symlinks created inside readable directories, so a link cannot grant access to
an outside answer key. Callers must create a private write directory for each run
and must not grant directories containing evaluator answers or credentials.

The profile denies operations by default. It grants read access only to explicitly
provided roots, the working directory, Python's base runtime, the target
executable directory, and listed macOS runtime assets. Home is never implicitly
readable. Broad root/home scopes are rejected. Runtime assets are trusted input;
reviewers must not own or modify the Python runtime. File metadata queries and
root-directory enumeration are allowed for macOS dyld initialization, but this
does not grant file contents under `/`. There is no sysctl-write grant.

Only process execution is permitted: process creation and signaling other
processes are denied. Every process starts in a new process group. Timeout and
output-limit termination kill that group. The child receives a minimal environment
without inherited provider tokens, SSH variables, Python paths or other secrets;
stdin is closed. The bootstrap lowers hard CPU, descriptor (64), and core (0)
and per-file size (8 MiB) limits before replacing itself with the requested executable. Network operations,
including loopback and Unix-domain socket connections, are denied by the tested local policy.

The parent measures resident memory through macOS `proc_pid_rusage` every polling
iteration (10ms selector polling plus bounded scans and host scheduling), stopping workers
above 256 MiB. This is a sampled bound, **not an instantaneous memory quota**;
macOS rejected DATA/AS/RSS setrlimit attempts on the tested host. A fast allocation
may temporarily exceed that level. This backend is suitable for the restricted
single-process offline laboratory, not arbitrary hostile native code or a
production multitenant sandbox.

The child has a hard `RLIMIT_FSIZE` of 8 MiB per regular file. The parent also
samples the complete private scratch tree before launch, while the process is
running (including after its output pipes close), and after exit. It stops a
worker above 16 MiB aggregate logical file bytes or 128 filesystem entries. A
scan examines at most 129 entries before rejecting and has a 50ms elapsed-time
budget. Descriptor-relative directory opens use `O_NOFOLLOW`; metadata is read
without following links, so scratch symlinks cannot lead the inspector into an
outside directory. Unsafe/racing directory inspections fail closed. Hidden
entries and nested directories count toward the entry budget.

Aggregate byte and entry controls are sampled kill thresholds, **not strict
filesystem quotas**. A fast writer can temporarily exceed them between scans;
the hard per-file limit alone does not bound aggregate growth. Logical sizes
include sparse files conservatively; deleting data before a scan is not counted
as persistent usage. Callers must use private scratch directories on a volume
with suitable remaining space and keep restricted lab assignments short.

## Startup proof

`self_test(protected_paths)` returns an `IsolationReport` with named checks and a
`passed` property. It requires supplied canaries to exist, creates synthetic
credential/answer canaries outside the write root, proves an authorized Python
command actually executes, tests denied reads and outside writes, and tests
connection denial against real harmless loopback and Unix-domain listeners.
The Unix socket is inside the child's authorized scratch path, and the parent
confirms it is reachable before requiring the child to be denied. Negative checks require a
`PermissionError`, not merely a nonzero exit. Backend failure raises rather than
being misreported as a successful denial. Callers must require `report.passed`
before dispatch. The report does not certify the system.

## Reproduction

On supported macOS, run `.venv/bin/python -m pytest tests/test_isolation.py -q`.
A host sandbox that prohibits nested Seatbelt or listener binding must not be
counted as isolation verification; execute the same tests in an authorized local
context. Unsupported platforms alone are explicitly skipped. Tests exercise real
positive execution, read/write/network denials, scope symlinks, environment
scrubbing, unavailable backend behavior, timeout, bounded output, process creation,
parent signaling, a live oversized allocation, actual oversized file writers,
aggregate scratch growth and non-following scratch-scan symlinks. Additional process groups are
prevented by the no-fork profile rather than relying only on cleanup.

## Process environment denial

Policy version 2 explicitly denies `process-info*` and `sysctl-read`. On this
macOS host, `deny default` alone did not block `KERN_PROCARGS2` (1,49,pid) or
`KERN_PROCARGS` (1,38,pid); both exposed a separate test helper's synthetic
parent environment. The explicit process-info denial blocks both native calls
with `EPERM`. No general sysctl read or write capability is granted.

Startup proof now launches a separate trusted helper with only PATH and a fake
`GENESIS_SYNTHETIC_PARENT_CANARY` environment variable. Its isolated child probes
only that helper's PID, never the caller's environment, and requires both actual
libc calls to return -1/EPERM with no canary bytes. Authorized Python execution
is independently required. Broad sysctl denial also denies `os.uname()`, including
the legacy uname call made during ctypes import. Only this synthetic proof probe
temporarily supplies fixed OS-release metadata while importing ctypes and then
restores the real uname function before issuing real libc sysctl calls. Cognitive
workers receive no shim. A worker requiring denied OS metadata fails under the
same policy; the controller holds failed startup proof rather than weakening it.
