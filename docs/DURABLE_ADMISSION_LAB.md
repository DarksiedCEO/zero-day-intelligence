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

## Advertising target source binding (version 3)

`--integrated-v3-output` adds a local owner-issued advertising source binding
to the same two held sports admissions and unchanged synthetic integrated
plan. The fixed public synthetic target bytes are imported into the same
PostgreSQL evidence ledger under the `advertising` domain at a controller
clock before the target forecast. Immediately before assembling the packet,
the runner reads the historical owner receipt and verifies that binding is
still current. It requires the exact tenant, `synthetic_ad_0` record, typed
target case and source hash. A retraction or receipt mismatch denies output.

The bounded version 3 packet adds the full typed target binding receipt,
source digest and separately domain-tagged receipt digest. It retains
`NO_DISCOVERY`, `UNQUALIFIED_LABORATORY` and `HELD`. No advertising outcome is
admitted to PostgreSQL. This is still a public synthetic fixture with local
clock and issuer assertions; it does not establish real source rights, live
provider execution, independent review or certification. The current-source
read is a live-session check at packet assembly, not proof of source state
after the owned server stops.

```sh
.venv/bin/python tools/run_durable_admission_lab.py \
  --integrated-v3-output "$PWD/artifacts/integrated-admission-v3-<run-id>.json"

.venv/bin/python tools/verify_durable_admission_packet_v3.py \
  --packet "$PWD/artifacts/integrated-admission-v3-<run-id>.json" \
  --sha256 '<exact published SHA-256>'
```

The version 3 verifier checks the exact clean source commit and tree, both
version 2 sports admissions, the typed advertising receipt and fixture case,
all target hashes, the exact field set and canonical packet bytes. It reports
same-team structural verification only and cannot replay stopped database
custody or independently authenticate the synthetic source.

## Internal advertising forecast and outcome owner

`DurableAdvertisingGate` provides a separate, internal controller path for
the synthetic advertising sample. During forecast submission it checks the
current mission grant and owner-issued advertising source in the same
PostgreSQL transaction that inserts the immutable forecast. The source
replay holds the tenant lock while the book confirms the insert. A later
call, using a separate resolution authority after exposure, rechecks the
source and exact frozen forecast, persists one resolution and recomputes a
HELD score from the stored inputs. A duplicate or conflicting resolution is
denied. The score is recomputed rather than stored as a score row.

The returned `HeldAdvertisingSubmission` is an in-memory controller receipt.
It is not a separately persisted admission record, independently
authenticated custody proof or authorization token for an external caller.
The gate and its authorities must stay in the trusted controller. A lost
database commit acknowledgment has an uncertain outcome and is reported as
unavailable; callers must inspect owner state before retrying. This service
does not alter the version 3 packet, which still binds only the advertising
source. No licensed data, provider execution or independent certification is
implied by this local fixture path.

## Integrated owner-write packet (version 4)

`--integrated-v4-output` exercises the two held sports admissions and the
advertising controller in one owned PostgreSQL session. It binds the current
advertising target source, issues a separate scoped target mission grant,
submits the fixed target forecast before exposure, and later persists the
fixed synthetic outcome with a separate resolution authority. The runner
rechecks the stored forecast and outcome and recomputes the HELD score before
assembling the version 4 packet. A retraction between target submission and
resolution denies the latter. The earlier version 1–3 paths remain available.

The packet adds the full typed in-memory submission receipt and advertising
comparison receipt with separately tagged digests. The version 4 verifier
checks exact typed identities, unchanged fixture, digests, canonical bytes,
source commit and tree. It can check packet structure but cannot replay the
stopped PostgreSQL owner or authenticate source custody. Sports and target
current-source reads occur sequentially, not in one cross-domain snapshot.

```sh
.venv/bin/python tools/run_durable_admission_lab.py \
  --integrated-v4-output "$PWD/artifacts/integrated-admission-v4-<run-id>.json"

.venv/bin/python tools/verify_durable_admission_packet_v4.py \
  --packet "$PWD/artifacts/integrated-admission-v4-<run-id>.json" \
  --sha256 '<exact published SHA-256>'
```

Version 4 proves only a same-team synthetic exercise of durable advertising
forecast and outcome *inputs* with a recomputed score. The current runner also
writes an advertising admission row, but the version 4 packet does not bind
or verify that row. It has no score row, licensed data, hidden holdout,
independent assurance or production certification. Disposition remains
`NO_DISCOVERY`, qualification `UNQUALIFIED_LABORATORY`, certification `HELD`.

## Ordered sports owner outcomes (version 5)

`--integrated-v5-output` resolves each admitted synthetic sports round into
the same owned PostgreSQL forecast book before admitting the next round.
The first outcome is stored and read back before the second forecast; the
second outcome is stored and read back before the advertising target
forecast. Each sports resolution rechecks the current owner source,
historical admission row and frozen forecast under one transaction, then
persists the outcome and recomputes a HELD score from stored inputs. The
later advertising write path is the version 4 path in the same local server.

The version 5 packet adds two ordered full typed `HeldSportsResolution`
receipts, their domain-tagged digests, and live-session owner readback. Its
separate verifier checks those against the sports admissions, exact public
fixture outcomes and integrated series identities, along with the complete
version 4 structure, source commit/tree, packet SHA-256 and canonical bytes.
Both runner and verifier require the first sports resolution check to precede
the second sports forecast and the second sports resolution check to precede
the advertising target forecast. A later timestamp is denied even when its
typed receipt and digest are internally consistent.
It cannot replay stopped database custody. The local receipts are not
independently authenticated; the fixture labels are constructed in the same
process, so there is no sealed holdout or prediction-skill proof.

```sh
.venv/bin/python tools/run_durable_admission_lab.py \
  --integrated-v5-output "$PWD/artifacts/integrated-admission-v5-<run-id>.json"

.venv/bin/python tools/verify_durable_admission_packet_v5.py \
  --packet "$PWD/artifacts/integrated-admission-v5-<run-id>.json" \
  --sha256 '<exact published SHA-256>'
```

Version 5 remains `NO_DISCOVERY`, `UNQUALIFIED_LABORATORY` and `HELD`.
Sports and advertising forecast and outcome *inputs* have owner storage;
scores are recomputed, not stored as score rows. No real source rights,
independent assurance or production certification are implied.

## Advertising admission owner row (version 6)

`--integrated-v6-output` retains the ordered public-synthetic version 5
exercise and binds the separately stored advertising admission to its frozen
submission. The owner writes an immutable HELD admission row in the same
transaction as the advertising forecast. The row has a foreign key to the
forecast book and a domain-tagged SHA-256 over its canonical typed body. The
runner reopens the owned schema, reads the historical row and forecast in a
live PostgreSQL session, and requires the row to match the version 5
submission exactly before publishing the packet.

The additive packet includes the full typed admission body, its digest and a
live-session readback flag. The version 6 verifier checks the complete version
5 structure, exact submission and public fixture identities, time ordering,
canonical bytes, source commit and tree, and packet digest. It rejects a
rehashed but altered admission time or source binding. It cannot replay the
stopped database or authenticate independent custody of its records.

```sh
.venv/bin/python tools/run_durable_admission_lab.py \
  --integrated-v6-output "$PWD/artifacts/integrated-admission-v6-<run-id>.json"

.venv/bin/python tools/verify_durable_admission_packet_v6.py \
  --packet "$PWD/artifacts/integrated-admission-v6-<run-id>.json" \
  --sha256 '<exact published SHA-256>'
```

Version 6 remains `NO_DISCOVERY`, `UNQUALIFIED_LABORATORY` and `HELD`.
The admission and outcome inputs are durable owner records; scores remain
recomputed results. There is no licensed real-data evaluation, sealed holdout,
independent assurance or production certification.
