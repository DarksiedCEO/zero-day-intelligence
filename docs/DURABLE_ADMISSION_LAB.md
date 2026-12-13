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
labels. It does not include provider credentials, raw source bytes or outcome
labels. The server is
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

## Two-round integrated sidecar

`--integrated-v2-output` selects a separate version 2 sidecar. It admits both
fixed synthetic sports rounds under distinct mission scopes in one owned
PostgreSQL session. Each admission is checked for current use immediately
after its own pre-cutoff submission. The second import advances the shared
tenant evidence head, so the first admission is historical by the time the
second round and later advertising transfer are assembled. The command
checks exact historical owner rows for both and requires that their samples,
frozen forecasts and digests match the two ordered source rounds of the
existing integrated plan. At this later bind it also rechecks each issued
sports case reference against the current owner source state, so a retracted
source cannot be carried forward solely because its admission remains
historically valid. This per-reference check does not require the first
round's old evidence head to equal the head after the second import; it is
a local check at binding time, not an atomic snapshot or independent source
custody. It then binds the unchanged integrated plan and
`NO_DISCOVERY` receipt to both full HELD admission receipts.

The version 2 JSON includes the complete public synthetic admission,
integrated plan and integrated receipt bodies, exact digests, source commit
and tree, owned database identity, and a 256 KiB size ceiling. It has no raw
provider payload,
credential or independent signature. The model output remains
`UNQUALIFIED_LABORATORY` and `HELD`; the integrated disposition remains
`NO_DISCOVERY`. The current-use checks are local checks at each round's
pre-cutoff controller clock, not transfer-time authority or outcome admission.

```sh
.venv/bin/python tools/run_durable_admission_lab.py \
  --integrated-v2-output "$PWD/artifacts/integrated-admission-<run-id>.json"
```

`tools/verify_durable_admission_packet.py` can reparse a published version 2
file with an expected SHA-256. It revalidates both full admission receipts,
their order and source hashes, the integrated plan and receipt, their digests,
the fixed synthetic fixture, and canonical bytes. Its result is
`VERIFIED_SAME_TEAM_STRUCTURE`. It cannot reproduce the stopped database's
write or prove that a local issuer, clock or source was independent.

```sh
.venv/bin/python tools/verify_durable_admission_packet.py \
  --packet "$PWD/artifacts/integrated-admission-<run-id>.json" \
  --sha256 '<exact published SHA-256>'
```
