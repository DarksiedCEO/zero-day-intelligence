# Read-only scoped IPC cleanup design assessment

Assessment: the proposed SDK-native exact-identity guard is a reasonable bounded
cleanup mechanism for these previously owned orphan resources on a trusted local
host, conditional on reviewing the actual helper and fresh per-candidate checks.
The saved 16-row inventory alone is not continuing removal authority. I have not
compiled, started a database, invoked any IPC removal or independently verified
current kernel identity.

Read: `artifacts/ipc-leak-investigation/design.md`, candidate-proof.json and the
installed SDK's sys/shm.h. The latter names shm_ctime as time of last shmctl
change, not authenticated creation time. Exact equality to the captured start
second is a conservative matching condition; a changed timestamp must deny.

## Conditions before any removal

- Revalidate unchanged bounded nofollow regular single-link marker/PIDfile and
  canonical owned data-path identity against the retained proof. PIDfile lines
  1/2/3/7 must bind the same recorded parent-owned, started, reaped child whose
  actual recorded return code is -9 and whose shutdown was forced. A current
  arbitrary PIDfile or matching UID/size alone is insufficient. For historical
  orphans, distinguish retained lifecycle/Popen evidence from a live Popen handle
  currently held by this process; do not describe serialized records as a newly
  observed reap.
- Parse bounded scalar inputs without truncation/sign ambiguity. Require positive
  key within the actual key_t/int range, PID >1, nonnegative exact shmid and
  positive representable time_t epoch. **Reject key 0 before any shmget call**:
  IPC_PRIVATE is special and can create even with flags 0. The helper must have
  no discovery mode, no IPC_CREAT and no IPC_PRIVATE lookup path.
- Lookup the exact positive key with shmget(key,56,0); require the exact supplied
  ID. IPC_STAT must show uid and cuid equal geteuid(), cpid equal the retained
  owned PID, ctime equal captured start epoch, size exactly56, nattch exactly0.
  Repeat lookup/stat immediately before exact IPC_RMID and deny any drift.
- Run only the reviewed, hash-bound local binary, fixed argv/no shell, bounded
  output and timeout. Remove one proven ID at a time; no substitute key/ID retry,
  UID-wide scan, bulk deletion or cleanup of unmatched/attached rows. Retain the
  pre/post receipts and all existing database/lifecycle evidence. Removal failure
  is a fault; successful cleanup never converts a forced run to a passing run.

## Material residual risks

SysV provides no atomic compare-and-remove syscall. Another process can attach
between the final nattch check and IPC_RMID; repeated checks narrow this window
without eliminating it. Reaping a postmaster alone does not prove all children
have exited or cannot attach later. Perform the manual pass while native workers
are quiescent and exclude any candidate showing attachment or identity change.
A same-UID adversary can alter records, IPC metadata or race those checks; this
proposal must not claim protection against one.

Key, ID, creator PID and ctime are identities with reuse/finite-resolution limits,
not cryptographic provenance. Checking every field plus unchanged historical
ownership evidence makes accidental foreign deletion substantially less likely;
it does not establish an absolute no-race/no-reuse guarantee. Missing/changed
proof or unsupported native types must deny, not widen matching. ctime's displayed
clock-of-day in ipcs is insufficient; compare native full epoch only.

A timeout after IPC_RMID may leave an unknown response although removal happened.
A subsequent exact IPC_STAT/key lookup should record absence or drift as observed;
it must never chase a replacement segment. No ambiguity should trigger a generic
ipcrm fallback. Absence of the original ID and absence/replacement of the key are
different observations and should not be conflated with deleting a replacement.

## Preferred alternative and disposition

Prefer the tiny SDK-native check-and-remove helper over a separated ipcs/ipcrm
shell chain: the latter adds process-launch/display-parsing gaps and cannot bind
full ctime robustly. Where any ownership or current identity check is uncertain,
the safe alternative is leave that segment untouched and hold further native
work, or use an explicitly owned fresh environment with available IPC capacity.
Do not tune global kernel limits or restart unrelated services to avoid a hold.

This is design advice only. Actual helper review and fresh candidate inspection
remain required before the parent decides whether to perform the already scoped
owned-resource cleanup. No independent assurance or authorization expansion is
claimed.
