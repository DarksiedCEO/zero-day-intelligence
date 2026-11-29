# Laboratory Evidence Audit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development or superpowers:executing-plans. Existing unattended parallel execution authority applies.

**Goal:** Deterministically check that a committed laboratory evidence bundle is internally consistent and bound to its stated Git subject, without executing the subject or granting certification.

**Architecture:** A read-only CLI validates tracked inventory paths/hashes, source manifests against Git blobs, command statuses and nonempty JUnit/mutation results. It returns CONSISTENT or INCONSISTENT with bounded diagnostics; those terms mean artifact consistency, not truthful execution, independent reproduction or certification.

**Tech Stack:** Python stdlib only; pytest adversarial fixtures in disposable Git repositories.

**Spec:** docs/GENESIS_MISSION.md reporting requirements; docs/ARCHITECTURE_DECISIONS.md evidence/zero-case requirements.

## Constraints and ownership

- Worker owns tools/audit_laboratory_evidence.py and tests/test_laboratory_evidence_audit.py only. Root handles actual committed-bundle execution, review and reports.
- No execution of commands from evidence. Fixed /usr/bin/git read operations only; argv, never shell. No database, network, credentials, model or protected answer access.
- CLI: --repository Path --bundle relativePath [--output Path]. Repository must be the current worktree; bundle must be a tracked directory under assurance/. Never follow symlinks or escape the root. JSON stdout by default; optional output only under current repository artifacts/.
- audit(repository:Path,bundle:Path)->dict with state,code_commit,code_tree,checks,limitations. Missing/malformed/empty input returns INCONSISTENT with generic errors and exit1, no traceback/source contents. CONSISTENT exit0 never means certified.

## Required checks

1. SHA256.json: 1..4096 entries; canonical safe relative paths, no abs/dot/parent/backslash/NUL, casefold/NFC aliases, duplicates, symlink/linked routes. Verify all listed files are tracked and hashes match; all tracked bundle files except inventory itself must be inventoried. Use bounded no-follow reads (8MiB per structured file,64MiB total). Reject oversized/ambiguous JSON including duplicate keys.
2. verification.json: exact commit/tree exist and match; code_commit/tree properhex; all recorded commands nonempty fixed strings, exit_code exactint0; Python test groups nonempty counts and zero failures/errors/skips. Recompute both python312.xml/python314.xml counts and case identities and compare to recorded metadata.
3. environment.json/environment314.json: commit/tree agree, version strings actually3.12/3.14 and executable fingerprints validhex; each source manifest path limited to src/,tests/,tools/,integration/ and its SHA agrees with git show COMMIT:path. Lock hash matches COMMIT:uv.lock. No attribution to current dirty source.
4. core-mutations/report.json and postgres-mutations/report.json: PINNED_CLEAN, source_unchanged true, nonempty results with exact totals, every stateKILLED, every baseline return0/classificationSURVIVED and every mutant return1/classificationKILLED. Recompute local sibling baseline/mutant JUnit and exceptionclasses (only builtins.AssertionError/pytest.fail), reject skips/errors/empty cases. Compare recorded junit/stdout/stderr/plugin/class hashes to bounded sibling files, not arbitrary absolute evidence paths. All declared source hashes agree with Git blobs and identities agree with verification subject. Detect wrong totals, unexecuted baseline or source drift.
5. Explicit limitations: mutable host ownership/untrusted producer can forge all inputs; no signature or independent identity verification; no production/AEGIS verdict; source consistency does not prove commands ran. Historical original AEGIS66/68 is not relabeled by this tool.

## Review focus

- Traversal/symlink/hardlink/alias inventory entry cannot read outside tracked assurance bundle.
- Duplicate JSON keys or bool exit codes cannot silently pass.
- XML DTD/entities/NUL/non-UTF8 reject before parsing; zero-case/skip/error/fakeclassifier rejects.
- Wrong Git tree/source manifest binds to wrong subject and fails, even if every file hash matches inventory.
- Runner data remains inert: hostile command strings are recorded/validated, never executed.

## Tasks

- [ ] Write failing bounded fixture tests for correct minimal bundle and each hostile class.
- [ ] Implement parser/path/Git/manifest/JUnit/mutation checks with generic diagnostics.
- [ ] Run fixture regressions and actual committed 2609ae8 bundle; preserve exit/rawJSON.
- [ ] Fresh pinned advisory review, remediation, full relevant verification and report.
