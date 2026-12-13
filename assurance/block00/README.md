# Block 00 evidence — AEGIS readiness remains incomplete

Subject repository: `https://github.com/DarksiedCEO/aegis-claude-code.git`

Pinned commit: `7085b69661fb7e83557f74e0a75b74c7ca9e8e6a`

Pinned tree: `9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`

Observed 2026-11-28. These are local execution artifacts collected by the Codex implementation session. They are not a signed attestation, an independent assurance run, or production certification. The subject source was not modified.

| Check | Observed result | Artifact |
| --- | --- | --- |
| Live subject binding | `bound: true`, local matches remote, clean | `aegis-binding-network.json` |
| Package manifest | command exit 0 | `aegis-manifest.log` |
| Verbose original suite | exit 0, 91 tests, one skip | `aegis-tests-verbose.log` |
| A1 CLI probe | unsigned asserted PASS returns CONDITIONAL/10 | `A1-unsigned-asserted-pass.stdout.json` |
| A2 CLI probe | unreproduced LLM FAIL returns INSUFFICIENT_EVIDENCE/30 | `A2-unreproduced-llm-fail.stdout.json` |
| A3 CLI probes | malformed string/number/list/dict/bool expiry returns INSUFFICIENT_EVIDENCE/30 without traceback | `A3-expiry-*.stdout.json` |
| Original 68 mutations, four shards | 66 caught; shard exits 0, 0, 1, 1 | `aegis-mutations-shard-*.log` |
| Original survivors rerun serially | 0/2 caught, exit 1 | `aegis-survivors-serial.log` |
| Full original mutation campaign repeated 2026-12-12 | 66/68 caught, exit 1; same two survivors | `aegis-mutations-full-20261212.log` |
| Installed Crew definitions | all 22 byte-identical to pin | `activation-inventory.json` |
| Installed shared controls | hook/core/policy match; finder contract has optional-field drift | `shared-control-inventory.json` |
| Installed hook decision probes | ordinary-read input exits 0; protected-write input exits 2; proposed actions never executed | `installed-hook-probes.json` |

Original commands, from the pinned AEGIS checkout:

```sh
python3 -I engine/aegis_bind.py . --remote --require engine/aegis_verdict.py crew/CREW.md tools/mutation_check.py
shasum -a 256 -c MANIFEST.sha256
python3 -I -m unittest discover -v -s tests -p 'test_*.py'
python3 -u -I tools/mutation_check.py
```

The final mutation run split the unchanged original `MUTANTS` list into four disjoint index shards, each using the original `main()` and full suite for each mutation. The log header records the original tool digest and selected names. Both survivors were then rerun without concurrency. Earlier restricted runs lacked localhost socket permission and were not used as passing evidence.

On 2026-12-12 a second local run executed the complete unchanged pinned
mutation script serially under Python 3.14. Its 69-line raw log has SHA-256
`aebf51d5d098db41423d71d962aae410d686b5bd814ca1ae79afa6c999bce153`.
It returned exit 1 with 66/68 caught and the same two survivors. This is
same-team builder evidence, not independent assurance.

## Interpretation and limitations

The one skipped test is `test_replay_refuses_unisolated_filesystem_by_default`: macOS supplies filesystem isolation, so its Linux/unisolated branch does not execute. The related `fs-unisolated-allowed` mutant survived. A Zero-Day supplement forces the unisolated-backend condition and distinguishes the missing admission guard without running an unsafe repro. That supplemental detector does not prove Linux runtime isolation.

The other survivor, `object-type-unchecked`, retains a later content-hash defense. Both original and mutated code reject a real wrong-type Git object. The supplement records observed equivalent behavior, rather than inventing a vulnerability or changing the original 66/68 count. See `docs/AEGIS_MUTATION_GAPS.md` and run the supplement against a pristine pin.

The verbose suite deliberately corrupts calibration inputs as negative controls. Its printed `FAIL`/`21/22 seeds proven` messages in those test cases are expected failure demonstrations; the unittest summary is 91 executed, zero failures/errors, one skip. Presence of the corpus and a working harness does not establish any Crew member's calibration score.

No paid provider calls were made. Installed Claude definitions, settings and authentication availability do not establish actual specialist dispatch, protected answer-key isolation, calibration or independent reproduction. Codex's advisory engineering reviewers are not substitutes for an activated, qualified, independent AEGIS Crew. The Claude hook does not automatically enforce Codex tool behavior.

`SHA256.json` records copied artifact digests, excluding itself and this explanatory file. Absolute paths in raw records describe the original execution environment; no credential profile or secret was copied. The ledger and these artifacts are not cryptographically signed.
