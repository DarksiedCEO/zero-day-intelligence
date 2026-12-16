# AEGIS Crew advisory review — December 16, 2026

**Status: HELD / NOT_CERTIFIED.** These are bounded local reviews coordinated
by the implementation owner. Independent reviewer isolation, calibration,
protected-answer custody and a distinct signer remain unproven.

## Exact subjects and roster

The pinned AEGIS source was `7085b69661fb7e83557f74e0a75b74c7ca9e8e6a`
(tree `9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`). Preliminary reviews
used Zero-Day commits `2d44882c358b8cc98fb47f745a8dd8206b5ef56b` and
`da9b63b96cd52e15776d237c4426f3d2ab15bc7c`. The main advisory review
used `cf17713467b663a4dc6bdfe2b7070fcf6e6163fa`; package and test
rechecks used `032560ec7ddd8ac3f905c381f8956d9d0c1f3dca` (tree
`595219f59782be423d14b9902d96ee8de34b1e9b`). Every completed review
used a disposable detached subject clone. Canonical AEGIS was not modified.

The compact local evidence archive is
`../engineering-evidence/aegis-advisory-20261216.tar.gz` (318 files,
SHA-256 `241abd9802ab82f8320f21a807b973a2b8e33bc6329f384dfb557c57a6c2f9a6`).
It is outside Git; the archive hash and this summary do not authenticate an
independent reviewer or signer.

Nine finder roles provided advisory results: security, completeness, test
verification, data, runtime, source, reliability verification, trust boundary
and supply chain. The AEGIS reporter has not issued a final run record.
Eight native Red Team roles completed bounded checks: Gremlin, Counterfeit,
Blackout, Inquisitor, Puppeteer, Siphon, Splitsecond and Nemesis. Revenant
used its pinned contract through a generic agent because a native role type
was unavailable. Usurper, Mutagen and Labyrinth launches were blocked by the
platform cybersecurity filter and produced no review result. **The complete
22-role roster was not activated or qualified.**

## Material findings

| Review | Observation | Disposition |
| --- | --- | --- |
| Runtime at `cf17713` | An offline source archive included untracked local SQLite files and a harmless canary. Nothing was published. | At `032560e`, exact source and direct-wheel manifests excluded synthetic canaries while retaining 51 modules. A separate runtime recheck did not reproduce the leak. |
| Test verification at `032560e` | Removing one new archived-command path check left three old negative controls green. | Seven negative scripts were strengthened at `a8c2a7b`. An advisory test reviewer reran all 14 scoped commands twice (14/14 each pass), observed 44/44 negative controls rejected per pass, and killed the prior guard-removal mutant twice. Calibration and signer custody remain unproven. |
| Pinned AEGIS engine trust boundary | A self-authored gate record labeled `deterministic` yielded an effective gate PASS, and a hashed absolute evidence path outside the assigned directory was accepted. The unsigned overall result stayed conditional; no certification bypass was shown. | Keep certification held pending independently authenticated producer identity, evidence-root custody and signer checks. |
| Data persistence | No versioned production migration or restore path was found in the laboratory storage scope. | Hold production storage promotion until owned migration and restore tests. |
| Supply chain | The project declares no license. | Decide license and source rights before distribution. |

Other bounded probes held at their tested surfaces, including malformed
worker input, sandbox unavailability, evaluator validation, resource caps,
SQLite duplicate append and replay, and synthetic instruction text. These
results do not establish absence of defects elsewhere. The local AEGIS test
integrity tool requested named human approval of changed test surfaces; no
such approval is claimed.

At `ca77d73`, a focused AEGIS reliability reviewer reran the new
post-resolution SIGKILL case twice in detached subject source. Both owned
PostgreSQL runs passed. The PostgreSQL binary archive and interpreter were
builder supplied, so the review remains advisory and does not establish
independent binary custody or signer authority.

A bounded reporter prerequisite check found that the required local AEGIS
opening binder (`~/.Codex/aegis/engine/aegis_bind.py`), opening binder JSON,
validated finder records, required gate set and independent signer were not
available to this run. The reporter therefore did not execute the verdict
engine or issue a verdict. Its contract was inspected, but this was not a
complete AEGIS run.

The [MVP matrix](MVP_ACCEPTANCE_MATRIX_2026-12-13.md) remains four locally
demonstrated, two partial and three unmet requirements. Licensed real data,
independently owned holdouts, qualified dispatch and independent verdict
authority remain open.
