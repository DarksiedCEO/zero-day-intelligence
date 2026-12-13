# Local source-bound unit builder packet

Source commit `616b763d9eb33fc025e90aa73debd0e3dc54d762`, tree
`5bd4d548acc002e90f8f6994b7453b107b2e4e53`. Python 3.12 passed
1,600/1,600 unit tests. The first Python 3.14 full run failed 1/1,600 tests
when a test-only compiled SysV guard process exceeded its two-second launch
timeout (`tests.test_owned_sysv_shm::test_private_key_is_rejected_before_any_ipc_syscall`).
The failed raw receipt is retained in this packet under `failed-314/`. The focused
case then passed in isolation (its output is not retained here), and an exact-pin full rerun at
`artifacts/native-unit-616-314-r2` passed 1,600/1,600 with zero failures,
errors or skips. This packet retains both full runs with separate outcomes.

Raw JUnit, stdout, stderr and supervisor receipts are retained with SHA-256
inventory. Run `verify.py` for source/tree, installed-wheel and result binding;
run `negative.py` for four altered-packet controls, including a rehashed
attempt to relabel the failed first run as passing. Same-team builder evidence
only. The timeout is a local nondeterminism risk. Independent assurance and
certification remain HELD; no GitHub CI result is included.
