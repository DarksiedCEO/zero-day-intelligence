# Current-head public synthetic smoke

Pinned source: commit `25615d51f877dd152fcfa25d583012fa28143e1a`, tree
`742c669712c6ee67f10e4ed34f41582299c03a69`.

The initial local positive and negative controls used a stale installed wheel.
Those observations were excluded from this packet. `uv sync --frozen
--no-editable --offline --reinstall-package zero-day-intelligence` rebuilt the
local package; a file-by-file SHA-256 comparison then matched all 28 installed
runtime modules to the pinned source. Both controls were rerun under the native
macOS isolation backend, each exiting 0. The public positive fixture returned
`HELD`; the public negative fixture returned `NO_DISCOVERY`. Both packets say
`certification: HELD` and `qualification: UNQUALIFIED_LABORATORY`.

The retained SQLite databases each contain seven history events. `verify.py`
checks their hash chains, stage histories, terminal dispositions, artifact
hashes and all 28 pinned Git source blobs. `negative.py` checks rejection of a
changed JSON packet and of a modified ledger payload whose new database hash
has been rewrapped in the outer manifest.

```sh
uv sync --frozen --no-editable --offline --reinstall-package zero-day-intelligence
.venv/bin/python -I assurance/current-head-smoke-25615d5/verify.py
.venv/bin/python -I assurance/current-head-smoke-25615d5/negative.py
```

These are same-team laboratory observations. Original process stdout and OS
process attestation were not retained in this packet. It does not prove live
provider use, reviewer isolation, independent holdout ownership, predictive
skill or AEGIS certification. Production remains **NOT_CERTIFIED**.
