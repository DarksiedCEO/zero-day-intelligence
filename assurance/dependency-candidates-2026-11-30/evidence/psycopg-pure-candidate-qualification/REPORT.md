# Pure candidate import qualification attempt — HELD

Actual candidate-only execution on both CPython3.12.14 and3.14.4 through the existing unchanged SandboxRunner policy2. No database, IPC, provider, network, build backend, environment installation or project/default profile modification occurred. No OS metadata shim was supplied, and no denied operation was retried with weaker policy.

## Actual outcomes

| Fixed probe |3.12 child exit|3.14 child exit|Observed result|
|---|---:|---:|---|
| Positive import |1|1|BLOCKED: real stdlib ctypes import calls os.uname and receives EPERM before Psycopg import|
| Missing library |20|20|Expected pre-import missing-file guard denial|
| Wrong expected SHA |20|20|Expected pre-import SHA guard denial|
| Wrong-path mode |20|20|Expected explicit path-denial branch; this mode forces denial rather than loading/staging an alternate library, so it is not proof of alternate-path substitution resistance|
| Invalid implementation mode |1|1|BLOCKED by earlier real ctypes import; implementation-mode negative target NOT REACHED|
| Forbidden dlopen |1|1|BLOCKED by earlier real ctypes import; audit-hook negative target NOT REACHED|

Both positive traces end in ctypes/__init__.py at int(_os.uname().release.split('.')[0]) with PermissionError:[Errno1]Operation not permitted. This is a genuine incompatibility with current sandbox policy, not a candidate import success. The existing synthetic parent-environment shim was not reused. Discovery match, actual Psycopg implementation, libpq180007, loaded symbol dladdr identity and dlopen guard enforcement were NOT OBSERVED. Their code paths in the fixed probe remain unqualified. No native libpq was loaded by the target positive path before this failure; that conclusion is limited to the inspected straight-line probe and its trace, not an independent complete OS image audit.

The parent run.py exits0 after collecting receipts and confirming input bytes unchanged. That is collection completion only, NEVER a qualification PASS. Candidate remains HELD because required positive and several negative probes could not run. No default dependency/security gate is cleared.

## Inputs and execution boundary

stage.py verified actual official universal wheel SHA256 values before staging: psycopg3.3.9 d2d7d04a1ce6dab4f5b27316bea3b52585cafa2f2d631e5b09dd69823f5c26f6 and typing-extensions4.16.0 481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8. Closed archive staging rejected duplicate/case-normalized paths, traversal/absolute paths, links/special ZIP modes, encryption, .pth and data routes; bounded entries/expanded bytes and exclusive regular-file writes were used. No archive hooks or package imports ran during staging. It copied only the existing regular18.7 libpq bytes SHA256a10fc91da3319ed3c1411ec78834594bc16074c35389e6011d5190f035e2f19c into inputs/lib/libpq.dylib. Ninety-six staged wheel/library files plus probe.py were made read-only; scratch directories are separate. Full before/after hashes are retained in input-unchanged.json. Read-only modes are same-UID laboratory consistency controls, not immutable-host attestation.

Each target argv is the pinned resolved ABI executable with -I -S -B and the fixed probe/mode. Its sys.path is reduced to the ABI stdlib, lib-dynload and private staged site. Canonical SandboxRunner supplies its fixed allowlisted environment; the trusted probe sets only requested implementation and single private discovery path inside Python, after launch. Raw selected target argv/read/write roots, UTC start/end, monotonic elapsed, actual child returncode and stdout/stderr DECODED TEXT are in results.json. These are SandboxResult decoded strings, not original pipe-byte captures. Do not claim their encoded lengths/hashes represent raw bytes.

Limits per call:10seconds wall/CPU-derived timeout admission,65,536combined pipe-byte limit enforced internally by owner; canonical owner also enforces256MiB resident,8MiB/file,16MiB/128entry scratch and64FD/core0 restrictions. No fork capability was added. Parent timing covers each canonical runner call through its wait/cleanup return. No independent process-reaping receipt beyond canonical owner execution is fabricated. Source identity file explicitly samples source bytes after execution; this is not a clean pinned-source full-suite attestation. Only owned artifact code/data was authored; no canonical policy or runtime source was edited.

## Next decision

Do not set a ctypes uname shim, permit metadata access, disable SIP or relax the current sandbox to make this lane green. Root should retain this concrete blocker and independently determine whether a reviewed authority-plane runtime arrangement or separately enforceable isolation backend is appropriate. Any different execution boundary requires a new bounded design/review/negative-control assignment. Candidate remains HELD; no native database lane is warranted from this failed import attempt.
