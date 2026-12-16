# AEGIS reviewer dispatch gate

**State: HELD.** This is an engineering handoff for qualified independent
review, not an AEGIS verdict or an authorization to run a paid model.

## Source and current observation

The canonical AEGIS source is pinned at commit
`7085b69661fb7e83557f74e0a75b74c7ca9e8e6a`, tree
`9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`. A read-only Git-object
inspection found 22 agent definitions, including 12 Red Team definitions.
Every definition has one `tools:` declaration that includes `Bash`.

The installed Claude settings were observed with `PreToolUse` matcher `*`,
`disableAllHooks: false`, and a command that references `aegis_protect.py`.
This checks configuration presence only. The pinned hook describes itself
as a write-protection layer and explicitly allows read-only Bash commands.
It does not enforce custody of calibration answers or hidden holdouts.
Role prose limiting Bash uses is not an operating-system read boundary.

At Zero-Day source commit `3db5d7c8ae0f41f21eafb7b7c45ed7b308885f23`
and tree `7e82f30c7c3fc51c272f86f6d787eb5b7b5676d3`, the local static
inventory `artifacts/aegis-role-inventory-3db5d7c.json` (SHA-256
`03da8a51a8df2723b4a9363e28a41b5e7c19d25b8f8c993123d9e9f9c3f196a2`)
read only pinned Git objects and a bounded, sanitized observation of installed
settings. It recorded 22 definitions, 12 Red Team, and Bash and Read in all
22 definitions. The installed settings showed a wildcard `PreToolUse` entry
referencing `aegis_protect.py`; this proves configuration presence only.
The inventory reported zero model invocations, `UNVERIFIED` reviewer
activation, `HELD` qualification and `NOT_CERTIFIED` certification. No
specialist was dispatched or protected answer opened.

The Zero-Day reviewer capsule has completed fixed public source-bound
transport canaries with nine native startup checks and twenty actual scope
checks. The later `900b18f` revision adds a Unix-domain socket denial canary
under the worker's allowed scratch path, making ten native startup checks for
current producer runs. The nine-check count above describes the earlier
source-bound transport observation only.

The trusted parent established nonmutating host write-open baselines;
these include synthetic answer and credential decoys under the excluded tree.
The sandboxed fixed reader was denied direct read and write-open access to
both decoys and read and write-open access through a scratch symlink to the
synthetic answer. The probe also denies reads and write-opens outside staged
inputs, including other scratch symlink aliases. The probe records UID, effective
UID, GID and effective GID; the parent rejects any mismatch in the scope
response or outer transport receipt. The actual task scope also denies a
fixed harmless interpreter process-spawn attempt and fails the gate if that
result is missing or false. The fixed reader's version 2 task reply now
records UID, effective UID, GID and effective GID under a distinct version 2
response-digest domain. The local capsule requires exact agreement with its
scope probe and trusted parent before publishing success; a digest-consistent
foreign-identity negative control is rejected. Existing retained version 1
packets remain bound to their pinned version 1 tools and verifiers; the
current version 2 producer rejects a missing identity or version 1 reply.
No model or AEGIS specialist was
dispatched. No protected answer was opened. These are builder controls, not
independent reviewer isolation.

## Evidence required to lift the hold

1. A distinct reviewer operator and signer own an isolated runtime and its
   permissions. The implementation owner cannot alter that runtime's policy,
   hidden answers or final attestation.
2. The runtime admits only the pinned target commit/tree, required public
   definitions and bounded reviewer input. Protected calibration answers,
   hidden holdouts and production credentials are absent from reviewer
   readable scope. The reviewer has no write route to the implementation
   branch, canonical AEGIS, Git metadata or evaluation policy.
3. Executable negative controls prove read, write, process and network
   boundaries under the **same effective identity and launch path** used by
   the reviewer. A denied read of a public file is useful but does not replace
   proof of protected-answer custody by the independent owner.
4. A real specialist dispatch records the exact agent definition hash,
   model/provider identity, tool grants, environment identity, target source
   identity, task input hash, output hash, exit state and budget. The full
   Crew and Red Team must be dispatchable as their assigned tasks require.
5. Calibration and hostile review use independently owned answers and
   reproduce the target revision. A distinct signer evaluates findings and
   the deterministic AEGIS verdict. Any missing or inconclusive requirement
   retains **HELD** or **NOT_CERTIFIED**.

Until this evidence exists, a configured hook, public canary, local test
suite or same-team evidence verifier cannot promote reviewer activation.
No canonical AEGIS modification, paid provider call, merge or deployment is
authorized by this handoff.
