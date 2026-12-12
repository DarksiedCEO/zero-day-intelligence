# Local workflow replay at 8f4b77a

The source-bound replay used producer commit
`8f4b77a0ea17595df1073bd0b9b8f10cfd8ece44`, tree
`d38392fbcd4a5e0605ad09e3b073a083884f3355`. Fresh Python 3.12 and
Python 3.14 attempts each passed **101/101** retained workflow verifiers and
one persisted synthetic `NO_DISCOVERY` mission. Both success receipts retain
`certification: HELD`.

The first Python 3.12 attempt **failed before any verifier**: its installed
wheel identity probe timed out, and inspection found 29 unexpected duplicate
` 2.py` files beside the 29 expected installed modules. The disposable
`.venv` and `.venv314` environments were recreated from the frozen lockfile;
inspection found 29 modules and zero duplicates in each before the fresh
successful replays. The cause of the duplicate files is unknown. The failed
preflight is retained as `failed-preflight/summary.json` and is not counted
as a passed run.

`raw.zip` retains both complete success summaries, negative JSON packets and
SQLite ledgers, plus the failed preflight summary. `manifest.json` binds all
seven members and the archive by byte count and SHA-256. `verify.py` checks
the pinned Git tree, workflow inventory, installed-wheel source hashes,
child exits, packet hashes, persisted mission chain, terminal disposition,
and the failed preflight's zero-verifier state. `negative.py` accepts the
untouched packet and rejects five altered variants.

Run from the checkout root:

```sh
.venv/bin/python assurance/local-replay-8f4/verify.py
.venv/bin/python assurance/local-replay-8f4/negative.py
```

This is same-team builder evidence, not hosted CI, independently qualified
AEGIS assurance, or production certification. Production remains
**NOT_CERTIFIED**.
