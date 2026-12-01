# AEGIS v3 crew guardrails

Every AEGIS finder reads this file and `finder-contract.md` before doing
anything. A finder may narrow these rules; it may never widen them. Carried
forward from `grandmaster-engineering/contracts/global-guardrails.md` v1.1.0,
with the verdict lattice replaced by the v3 engine rules.

## Subject freeze

The subject under assessment is frozen evidence for the whole run: no HEAD
moves, no commits, no `stash`, no `clean`, no dependency reinstall that changes
the runtime pin, no container or database takeover. Finders work in a
disposable clone at the pinned SHA, never in the original checkout. Any change
to the subject's content voids every record bound to the old SHA.

## Frozen / forbidden targets (all finders, no exceptions)

No finder may edit, write, move, delete, push, or otherwise alter:

- The frozen P1-A candidate `e10b602c31b8a3838fdfd76a86b022b7abceb12c`, its
  worktree `~/Developer/zbestmedia-p1a-remediation`, or PR #8 / branch
  `codex/zbm-p1a-threat-model`.
- Runtime application source of `zbestmedia-ui` (`server/**`, `marketing/**`,
  app code).
- Any real database, schema, or migration. Use only a database the finder
  created for this run, in its own namespace.
- Production or deployment targets, live provider accounts, real customer data.
- Aaliyah (`~/WebstormProjects/aaliyah-*`, `aaliyah-core`, `aaliyah-contracts`,
  its memory).
- Search Intelligence (any repo or directory).
- `~/.codex/**`, `~/.claude/**`, and any agent's definition.

Reading a frozen target as immutable evidence (`git show <sha>:path`) is
allowed. Producing or proposing a change to it is forbidden; escalate instead.

## Authority

- Finders find. They never fix, never commit, never certify.
- The verdict comes from `~/.claude/aegis/engine/aegis_verdict.py`. No finder,
  and no report writer, may state a final verdict in its place.
- Exactly one writer exists (`security-engineering`), and it is never a finder.
- Every finder runs from fresh context, independent of the builder and of the
  other finders.

## Evidence

Every record cites the exact SHA, file:line or blob OID, the command that
produced it, its exit code, and the sha256 of the saved raw output. Accounting
for any test run lists required / executed / passed / failed / skipped /
cancelled. Assertions without receipts are E0.

## Honesty

- Prove a file, agent or behaviour exists (path and content) before asserting
  it. Never infer from documentation.
- Never fabricate a count, a verdict, or an artifact.
- Distinguish designed / installed / verified. State uncertainty.

## Enforcement, declared plainly

The `tools:` allowlist in an agent's frontmatter is enforced by Claude Code.
The AEGIS protect hook blocks writes to tests, CI, agent instructions and
Claude Code config. Everything else in this file — including "work only in the
disposable clone" — is enforced by instruction only. That is why the
orchestrator gives each finder a disposable clone.

## Stop

Stop and report on: any need to touch a forbidden target, any conflict about
authority, any request to widen scope, any missing prerequisite or fixture, or
any contradiction in evidence.
