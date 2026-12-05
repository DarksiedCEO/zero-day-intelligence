# Offline reviewer transport capsule

This sidecar transports three pinned public AEGIS files and one registered
synthetic fixture to a fixed digest reader. It runs no model and activates no
AEGIS specialist. All receipts retain `qualification: HELD`,
`reviewer_activation: UNVERIFIED` and zero model calls. They are builder evidence.
The independent reviewer isolation, qualification, hidden-holdout custody and
certification gates remain open.

## Operator invocation

Use a clean, committed checkout on `codex/genesis-implementation` with a regular
wheel installed into its owned `.venv` or `.venv314`. Run from that checkout root:

```sh
.venv/bin/python -I -B tools/run_reviewer_capsule.py \
  --aegis-source '/absolute/path/to/aegis-assurance-source' \
  --fixture public-a \
  --output '/absolute/path/to/zero-day-intelligence/artifacts/fresh-attempt'
```

The output parent must already exist, be canonical and have no symlink route.
The output must be a fresh absolute path below this checkout's `artifacts`.
`public-b` is the only other input choice. There is no arbitrary command,
prompt, provider, credential or hidden dataset argument. No paid call or spending
authority is provided. A missing native backend fails closed.

Before dispatch and again before operator publication, the operator verifies
the clean Git commit/tree, tracked Python/tools/test inputs, interpreter and
regular installed runtime bytes. Untracked Python tests are refused. The
installed-wheel inspection is a separate isolated Python process; the operator's
existing laboratory helpers import the pinned source tree. This is an explicit
builder operator on a trusted checkout, not a loader for hostile checkout code.

## What actually executes

The canonical source is read at commit
`7085b69661fb7e83557f74e0a75b74c7ca9e8e6a`, tree
`9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`. The complete 22-definition
roster's aggregate hash is checked. Only the public `completeness` definition,
finder contract, guardrails and one closed synthetic fixture are staged. The
canonical checkout is not modified and no calibration answer is staged or read.
The source directory must be an existing canonical absolute route with no
symlink component or `..` alias; aliases are refused before any Git read.

Each attempt reserves its own directory before clocks and records its state.
Seven fixed staged files are read-only in a fresh owned `/private/tmp`
directory, with separate private scratch and excluded synthetic
credential/answer canaries in the same ephemeral staging root. The durable
reservation and terminal records remain under the checkout's `artifacts`.
The staging root is removed after the attempt, including a held failure.
On a successful task, cleanup must complete and the staging root must be
absent before publishing the inner success receipt. Cleanup failure retains
a held diagnostic without a terminal success receipt.
Complete native startup controls,
including a readable-target process-spawn denial, must pass. A second probe uses
the actual task read/write scopes and proves one
authorized read plus denials for both excluded synthetic reads, a known public
checkout file and a known public file in the canonical AEGIS checkout outside
the staged scope, write-open attempts against both files without changing
their bytes, chmod, input modification, hardlink
creation, scratch symlink aliases to public checkout files, outside writes
and loopback networking. The alias checks require symlink creation to succeed
inside scratch, then require outside reads and write-opens through those
aliases to fail. Only then does one
fixed standard-library worker observe the four designated files.
Before those probes, the trusted parent confirms that ordinary host file
permissions allow nonmutating write-open on both files. A missing baseline
holds dispatch so a filesystem permission denial cannot masquerade as a
sandbox denial.

The parent verifies a bounded canonical ASCII reply, fresh attempt binding,
ordered observed byte counts and hashes, task hash and response hash. It checks
the exact staged file set and bytes around each command. No worker can assign a
trusted evidence label, emit an AEGIS finding or grant itself authority.

## Records and failure semantics

- `reservation.json`: the immutable initial attempt identity. Existing and
  incomplete attempts are never adopted or redispatched.
- `receipt.json`: the inner transport observation, complete controls, actual
  command results and local owner identities. Its existence alone does not prove
  that the outer pinned-source check completed.
- `operator.json`: authoritative completion of this operator's source-bound
  transport. It requires a complete held inner receipt, including confirmed
  cleanup, one task and scope probe, passing native/scope controls, zero model
  calls and pinned AEGIS source identity. The fixed receipt field set rejects
  extra authority claims or contradictory command results. It binds the
  inner receipt hash to the original reservation hash and matching pre/post
  Git and installed-runtime manifests.
- `failure.json` and `operator-failure.json`: best-effort diagnostics for the
  corresponding owner. Diagnostic persistence failure never becomes success.

Terminal success records are privately staged, fsynced, read back, then
exclusively published. Initial reservations and failure diagnostics are created
exclusively at their final names; interrupted writes can leave them incomplete.
The reserved directory is still never adopted or redispatched. A collision
preserves existing bytes and fails. Successful exclusive terminal publication
is the commit point. Optional console output cannot reverse a published success.
A postflight failure may leave an inner transport receipt,
but cannot publish `operator.json`. Refused preflight creates no attempt.
If the inner owner fails or loses a reservation race, the outer owner does not
append to a directory it has not acquired.
An input-directory mode failure records the observed octal mode in the held
failure diagnostic. A failed check prevents the reviewer task from launching.
On this managed workspace, a separate local probe observed an operator-owned
directory under the checkout revert from `0o500` to `0o700` within 0.2
seconds even without a second tool call. A matching `/private/tmp` probe held
`0o500`. The exact actor changing checkout permissions is unknown. Ephemeral
staging avoids that observed checkout behavior; the capsule still checks exact
input modes and identities around every sandbox call. Do not retry an existing
attempt or treat a passed canary as qualified reviewer isolation.

## Limits

The parent, host, kernel, interpreter installation and canonical public source
remain trusted. This is not an independent attestation or a boundary against
the same user's ability to modify the host. Memory and scratch controls are
sampled bounds, not hard aggregate quotas. The Python runtime has its existing
explicit read scope. The fixed reader does not model Claude/Opus execution,
reviewer Bash permissions, tool use or LLM behavior. Synthetic denied-read
canaries are not protected evaluation keys. The denied public AEGIS file is not
a calibration answer key; its denial does not prove protected-key custody in
an actual Claude specialist environment. No production or independent
assurance claim follows from a successful transport.

The discovery runtime's versioned source closure is unchanged. This component
lives under `tools` and is not an integrated production reviewer dispatcher.
Its tests and provenance must be assessed as a separate laboratory sidecar.
