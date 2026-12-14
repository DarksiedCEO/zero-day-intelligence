# SourceController Scout metadata path: local builder evidence

Tested source commit `826abdf21273d66ca50b54bde46d8b7a159d0f19`, tree
`549d7d3e850e63d7409bd6459dd8f97a2328c81b`, branch
`codex/genesis-implementation`. The data-only Scout metadata sandbox path
and initial controls were committed in `90cd33c`; pinned historical audit
compatibility and a corrected postrun tamper detector were committed in
`826abdf`.

| Local run | Exit/result | Summary SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile | 0; 1,908 tests, 0 failures/errors/skips | `dbc3af63c6c5f6ad544bdb3558091ea2980c2be418301584bb4779937de5408d` |
| Python 3.14 installed-wheel unit profile | 0; 1,908 tests, 0 failures/errors/skips | `25fe93ed4af4db478b5d2fb351f7f79924a3cd23904f1891983cba4df1f9ee02` |
| Python 3.12 selected PostgreSQL profile | 0; 609 tests, 0 failures/errors/skips | `73b988d1cdecb00e91901a1febfaa218caa73239f57a10f573c9a5dc230d859e` |
| Python 3.14 selected PostgreSQL profile | 0; 609 tests, 0 failures/errors/skips | `a9c1de906be68edd192a0bb174b82f70df25766699688d952fd9c3660e30516a` |
| General planted defects | 0; 76/76 caught | `cfc08e64f876e87333a7c5952c16f44b5bf72474e37c20aba90de0bf83a473ff` |
| Owned PostgreSQL planted defects | 0; 99/99 caught | `0868ac91f97a7b19952d7959d3d39f1d54e03bbb0af8e4f4dfe57742b6d48b0a` |
| Local readiness checker | 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` | `a46cdba89d075de794e52777a958c04a6d6b34e82f8f9b0d55a9c9e78286b1c7` |

The `SourceController` now launches a copied, SHA-bound, stdlib-only Scout
worker under the native sandbox for one reduced metadata path. The worker
receives observation IDs, source hashes, timestamps and cutoff only. The
trusted controller retains source bytes, full typed observations, authority
and stage writes. It checks exact ordered output, the copied worker, current
source, `OBSERVE` grant and cutoff before the `SCOUTED` stage. Negative tests
cover changed worker bytes, forged/reordered/omitted output, sandbox failure,
oversized response, deadline crossing and source retraction. Other Scout
paths remain in-process; this is not full specialist activation.

An independent read-only reviewer within the builder team found no material
false success in this bounded path. The review noted that final current-source
inspection and stage append occur in separate transactions; later forecast
admission rechecks source, so this stage alone grants no forecast or
certification authority. This is advisory same-team review.

The first fixed profile attempt at `90cd33c` failed 15 unit tests on each
interpreter because retained historical packets were recomputed using the
new Scout-bound definition. Its general mutation campaign caught 75/76;
the copied-worker mutant failed through a later guard and was inconclusive
under the strict classifier. `826abdf` selects the legacy definition only
when the Git-verified installed inventory lacks the Scout worker, and adds
a direct postrun tamper test and mutant. The retained audit tests and the
full fixed profiles above then passed. Failed attempts remain in the record.

The public-synthetic v6 packet at
`artifacts/integrated-admission-v6-826abdf.json` has SHA-256
`39ca67c6c2c4213fa6a4f81b55d196ddd9043d9e630019d0e09f9a218537b7a3`.
Its separate same-team structural verifier returned exit 0 against that
digest and source commit/tree. The packet reports `PASS_BUILDER_ONLY`,
`NO_DISCOVERY` and certification `HELD`; it cannot authenticate stopped
PostgreSQL custody or independent evaluation.

The full local Git bundle `../engineering-evidence/zero-day-local-d5420d3.bundle`
has SHA-256 `9e34fdd8d257d9f5aa061c6cb36691e2b28323100a7672154aea523f8e059f2c`.
`git bundle verify` returned exit 0; a separate clean checkout restored
commit `d5420d337cda5a8c61a14135a3283d0e54efabd8` and tree
`359ce89c8eef52e681505a582b952f6c0efb872d`, and `git fsck --full`
returned exit 0. The compact local receipt archive
`../engineering-evidence/builder-receipts-826abdf.tar.gz` has SHA-256
`46d92ddbb079a115cc5b6c16d768e4e2ec4bd7e011a39b13b7222197cc1d0f98`.
These are same-host backups, not independent assurance.

No GitHub contact, paid provider call, deployment or canonical AEGIS change
occurred. Licensed real data, sealed holdout custody, actual AEGIS Crew/Red
Team dispatch, independent signer and hosted CI remain outstanding.
Production remains `NOT_CERTIFIED`.
