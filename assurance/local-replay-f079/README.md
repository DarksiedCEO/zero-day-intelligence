# Local workflow replay at f079bc9

The source-bound local replay ran at producer commit
`f079bc985a0a0b817d6aa811b1bd34fb1fa06dea`, tree
`07284d34f215c798fdecb28d79e2b8e89219f753`. Python 3.12 and
Python 3.14 each passed **101/101** retained workflow verifiers and one
fresh, persisted synthetic `NO_DISCOVERY` mission. Both supervisors exited
zero, and both receipts retain certification `HELD`.

`raw.zip` retains the complete summaries, negative output packets, and SQLite
ledgers from `artifacts/replay-f079-312` and `artifacts/replay-f079-314`.
`manifest.json` binds all six members and the archive by byte count and
SHA-256. `verify.py` checks the pinned Git tree, workflow inventory,
installed wheel source hashes, child exits, packet hashes, persisted mission
hash chains, arbitration reason, and terminal disposition. `negative.py`
checks an untouched packet and rejects five altered variants, including
rebound failed checks, stale wheel identity, persisted stage, and packet
reason. Run from the repository root:

```sh
.venv/bin/python assurance/local-replay-f079/verify.py
.venv/bin/python assurance/local-replay-f079/negative.py
```

This is same-team builder evidence. It is not hosted CI, independent AEGIS
assurance, or production certification. Production remains **NOT_CERTIFIED**.
