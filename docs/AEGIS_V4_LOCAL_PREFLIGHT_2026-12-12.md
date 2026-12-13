# AEGIS v4 local preflight — December 12, 2026 (Pacific)

This is a same-team, read-only check of the canonical AEGIS source. It is not
an AEGIS Crew dispatch, an independent Red Team review or a certification.

## Source and manifest

- Local assurance repository: `../aegis-assurance-source`.
- Pinned commit: `7085b69661fb7e83557f74e0a75b74c7ca9e8e6a`.
- Pinned tree: `9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`.
- `shasum -a 256 -c MANIFEST.sha256`: exit 0; every listed path matched.
- Source roster: 22 Crew definition files, including 12 `rt-` Red Team files.
- Canonical repository remained clean after the tests.

## Self-test result

Command, using Python 3.14 on macOS with native sandbox permission:

```sh
PYTHONDONTWRITEBYTECODE=1 /opt/homebrew/bin/python3.14 -I -m unittest \
  discover -s tests -p 'test_*.py' -v
```

Two local executions each returned exit 0: **91 tests, one skip, zero
failures or errors**. The skipped test is
`test_findings.Replay.test_replay_refuses_unisolated_filesystem_by_default`.
It calls `skipTest("filesystem is isolated on this platform")` when AEGIS's
sandbox reports filesystem isolation. That test exercises a fallback for
systems without filesystem isolation; its branch is not applicable to this
macOS sandbox. The replay tests that require a working sandbox ran.

The pinned suite includes regression cases for the earlier A1 signoff defect,
the A2 unreplayed LLM FAIL allegation, and the A3 malformed expiry input.
These are source tests, not proof of independent reviewer identity or of a
production verdict. AEGIS's own documentation says its hook is not a complete
security boundary.

## Original planted-defect campaign

The unchanged pinned `tools/mutation_check.py` ran serially in disposable
copies with Python 3.14. It returned exit **1**: **66/68 planted defects
caught**. The two survivors were `fs-unisolated-allowed` and
`object-type-unchecked`. The 69-line raw log is
`assurance/block00/aegis-mutations-full-20261212.log`, SHA-256
`aebf51d5d098db41423d71d962aae410d686b5bd814ca1ae79afa6c999bce153`.
This separately repeats the earlier four-shard local result; it does not
raise that result to 68/68. The Zero-Day supplement and its narrow detector
limits are described in `docs/AEGIS_MUTATION_GAPS.md`.

## Outstanding at this checkpoint

Block 00's local source, manifest, self-test and mutation preflight has been
recorded. The two original mutation survivors remain open observations.
Qualified Crew and Red Team dispatch, reviewer custody isolated from hidden
answers, and independent signing remain unverified. The Zero-Day
implementation and production remain `NOT_CERTIFIED`.
