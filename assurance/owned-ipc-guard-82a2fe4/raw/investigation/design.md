# Owned PostgreSQL SysV orphan cleanup — diagnosis/design only

## Observed mechanism

The saved native `/usr/bin/ipcs -m -a` inventory contains **31** rows. Sixteen
unattached 56-byte segments match complete owned forced-termination records.
One row (ID2490387, CPID61505) has NATTCH10 and is excluded. No segment was
removed, process signaled, database started or kernel setting changed.

`candidate-proof.json` binds each candidate to an intact owned marker/data path,
postmaster.pid lines1/2/3/7, a retained Popen parent_owned/started/reaped record
with returncode-9 and shutdown.forced=true, and the IPC ID/key/CPID/NATTCH0/size56.
All16 saved IPC CTIME clock strings match the retained postmaster start epoch's
Pacific clock, but the future native guard must verify full kernel ctime, not
this display-only comparison. Proof files are SHA-256 bound. Snapshot candidates
are not continuing removal authority; fresh kernel identity checks are required.

The current `tools/postgres_lab.py` stop function sends SIGINT, waits, then uses
SIGKILL after timeout. It reaps the child and records a failed forced shutdown,
but has no SysV IPC teardown path. SIGKILL bypasses PostgreSQL's on_shmem_exit
callbacks. Native PostgreSQL18.7 source at
`artifacts/postgres-lab/postgresql-18.7/src/backend/port/sysv_shmem.c` shows:

- lines156/252: shmget creates the segment, then registers IpcMemoryDelete;
- lines255–274: shmat attaches and writes key/ID into lockfile line7;
- lines298–302: normal delete callback performs shmctl(IPC_RMID);
- lines739–746: mmap mode still allocates a minimal SysV PGShmemHeader shim;
- lines710–714/843–850: header associates the data directory device/inode and
  creating process. The observed shim size is56 bytes.

`src/include/utils/pidfile.h` explicitly assigns shared-memory identity to line7.
A reaped postmaster does not imply this persistent kernel object is gone. Serial
execution alone cannot reclaim those slots. Many unmatched NATTCH0 rows have no
complete retained parent/PIDfile chain (including early setup failures); do not
remove them merely because UID, size or a PostgreSQL-looking key matches.

## Selected implementation approach

Prefer a small **native C guard compiled against the existing local macOS SDK**,
not guessed ctypes structures and not an ipcs/ipcrm check-then-remove shell chain.
No compilation or helper execution has been performed by this task.

A future parent supplies only an ownership token captured while its retained
Popen is ready: exact child PID, verified owned data path/marker identity,
postmaster start epoch and PIDfile line7 key/ID. Read the file nofollow, bounded
and regular/single-link, check line1 equals that retained child PID, line2 equals
that exact private data directory and marker, and capture it before SIGINT can
remove the PIDfile. A mutable PIDfile alone never grants cleanup authority.
After the **same retained child is reaped**, a fixed argv invokes the guard with
the captured scalar identity. No discovery/global-cleanup mode, arbitrary PID
search or kernel tuning is added.

The helper uses the SDK's actual `struct shmid_ds` ABI and strictly parses bounded
integer arguments. `shmget(expected_key,56,0)` is lookup-only: no IPC_CREAT flags.
Immediately before any IPC_RMID it verifies:

1. exact supplied ID is still the lookup result for the exact captured key;
2. IPC_STAT succeeds and owner UID/creator UID both equal real effective UID;
3. shm_cpid equals captured retained postmaster PID;
4. full shm_ctime equals the captured postmaster start epoch (strict mismatch
   denies rather than widening an ambiguous match);
5. size is exactly56 and shm_nattch is zero;
6. repeat identity lookup/IPC_STAT immediately before removal; any drift denies.

Then and only then call IPC_RMID on that exact ID. Capture before/after JSON,
return status and native errno; never retry against a new ID/key after drift.
An absent segment needs no removal. The parent invokes only a hash-checked local
helper, no shell, scrubbed environment, bounded output and a short process timeout
(e.g.2 seconds). The helper performs finite syscalls, no unbounded loops or server
startup. Cleanup failures remain faults and **cannot** turn a forced run green.
Retain data, PIDfile snapshot and IPC receipt even when cleanup succeeds.

This narrows the race and avoids unrelated identities under the trusted-host
threat model. SysV exposes no atomic compare-and-remove; a malicious same-UID
process racing between final IPC_STAT and IPC_RMID is outside the claim and must
be stated. Do not claim immunity to a hostile same-UID kernel-object owner.
NATTCH>0 always denies; do not mark a live segment for delayed deletion.

## Tests before integration

- Strict argument/type/range checks and no creation flag; native helper check-only
  mode permits safe actual identity inspection before separately authorized removal.
- Key/ID/PID/start/UID/size mismatches, attached segment and identity drift deny.
- Parent token capture binds retained Popen, intact marker/data identity and
  PIDfile; deleted/replaced PIDfile after capture cannot redirect the token.
- Normal shutdown already removing its segment is a no-op; unexpected or forced
  process exit remains failed even if scoped IPC cleanup succeeds.
- A fresh separately owned synthetic native segment can test guarded cleanup
  only after root explicitly authorizes the mutating test. No preexisting unrelated
  segment may be used as a negative-control victim.
- Root can manually clean the16 already evidenced owned orphans only after a
  reviewed helper freshly reconfirms each candidate. This task performed no removal.
