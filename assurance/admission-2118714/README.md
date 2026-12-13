# Local atomic-admission builder checkpoint

This record describes local execution only. The implementation source was
`2118714db631a3a8ebf912f8d45dc6600b44502f`, tree
`16d7257c208739516c8baaad1a1cb591d88bad49`, on
`codex/genesis-implementation`. It added the version 2 guarded admission
table, same-transaction forecast admission, a point-in-time current-use
recheck, the five-primitive preflight and an opt-in public-synthetic sidecar.

| Execution at `2118714` | Result | Local artifact SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile v16 | 1,834 passed; 0 failed/errors/skipped | `9a64fd97d4d5551ecdca5f940758c1dd121ecacb5245436e7a604eacb6fab39f` |
| Python 3.12 selected PostgreSQL profile v16 | 581 passed; 0 failed/errors/skipped | `359c38108496326d6be1b393b6b0f713308690f42b78eb605bf6951dfdb53dd5` |
| Python 3.14 installed-wheel unit profile v16 | 1,834 passed; 0 failed/errors/skipped | `3d490f504695cfd720e74c8cd8732b61f43db96e5001c9114fbe4e154f73ab54` |
| Python 3.14 selected PostgreSQL profile v16 | 581 passed; 0 failed/errors/skipped | `fdcff625fb0debb35bc6e66ddaa93562bbab9ee5289c526f7d9192490b63e302` |
| Held synthetic admission command | Exit 0, `PASS_BUILDER_ONLY`; server lifecycle `stopped=true` | `9d821c37aff6619cabf7149376aa02a88d89bf0dd4a6fe62d15e88df83d87f8f` |

The initial PostgreSQL mutation run at that source caught 89/90 and was
**INCONCLUSIVE**. Its empty-body probe was masked by the forecast foreign
key; its report SHA-256 is
`136eb8e7ff6ab9f41687e411d8d075830ccfdf395ebcb4bd84ad53b594105de4`.
The failing run remains part of the record.

The detector was repaired in test-only commit
`a18a8ff645bda072baf1c7d11e71129fcece045f`, tree
`70dc1619d885c3b7fd3ec7c134299e162c3250e6`. At that exact revision the
PostgreSQL mutation campaign caught **90/90** with exit 0 and report SHA-256
`03754e87375464716b773d419845abd1ab7473c8e8a6ebbb23530b441bee3e81`.
The general campaign caught **70/70** with exit 0 and report SHA-256
`21df389eb73d96f4f2d9ae63cfdf10751dce650f8d2faea5f2c27647b2f343dc`.
Both reports bind to `PINNED_CLEAN` source identity. The four complete test
profiles above bind to the earlier implementation commit; their results are
not represented as tests of the later test-only commit.

The sidecar uses public synthetic bytes, a local issuer assertion and a
trusted local database owner. The specialist preflight does not dispatch
workers. No licensed data, authorized provider, isolated AEGIS Crew/Red Team,
independent holdout, distinct signer, hosted CI or production certification is
established. Certification stays `HELD` / `NOT_CERTIFIED`.
