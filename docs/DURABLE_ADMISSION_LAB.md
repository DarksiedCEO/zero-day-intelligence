# Held synthetic sports admission sidecar

`tools/run_durable_admission_lab.py` is an opt-in local exercise separate
from the version 1 integrated sports-to-advertising packet. It starts an
owned PostgreSQL server on a private Unix socket, imports the existing public
synthetic sports source, issues a local scoped grant, freezes one forecast and
writes a held admission in one transaction. It checks historical owner rows
and a fresh current-use read while the owned server is live, then publishes
a small JSON sidecar directly under `artifacts/`.

The sidecar includes the exact clean source commit and tree, laboratory and
schema identity, source/sample/manifest/forecast/admission digests, evidence
head, the live-session current-use result, and `HELD`/`UNQUALIFIED_LABORATORY`
labels. It does not include
provider credentials, raw source bytes or outcome labels. The server is
stopped before the sidecar is published. A failed or uncertain operation
produces no success sidecar; its private server artifacts remain for local
inspection. The sidecar is same-team builder evidence, not a signed packet.

Run only from a clean checkout with an installed local Python environment:

```sh
.venv/bin/python tools/run_durable_admission_lab.py \
  --output "$PWD/artifacts/durable-admission-<run-id>.json"
```

The source is synthetic, the issuer and clock are local assertions, and the
database owner remains trusted. No licensed data, live provider, sealed
holdout, predictive skill, qualified specialist, independent AEGIS review or
production certification is established. The existing deterministic
integrated packet is unchanged.
