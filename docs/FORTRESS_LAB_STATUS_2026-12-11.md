# Fortress laboratory checkpoint — December 11, 2026 (Pacific)

**Restricted laboratory engineering advanced. Fortress MVP is not certified.**
Week-one acceptance and production remain **HELD / NOT_CERTIFIED** while
hosted CI, independent reviewer qualification and real-data holdout evidence
remain open. This checkpoint does not promote builder tests to assurance.

## Exact implementation

The base was `6c37d906940546bcb1c1502cdb40efcc36d9936a`. The tested and
pushed source is `8f4b77a0ea17595df1073bd0b9b8f10cfd8ece44`, tree
`d38392fbcd4a5e0605ad09e3b073a083884f3355`, on
`codex/genesis-implementation`. It contains two bounded fixes:

- `e7e27b6`: PostgreSQL queue reads mask an oversized stored payload or
  result in SQL before transferring text to the client. The Job contract
  checks byte size before JSON parsing. An oversized/corrupt row fails closed
  on claim, acknowledgement or retry. The server-side recovery TEMP table
  still handles stored bodies inside PostgreSQL; this fix makes no database
  disk-quota claim.
- `8f4b77a`: forecast controller clocks with faulty caller-supplied timezone
  objects produce a generic denial. Forecast model timestamp inputs normalize
  timezone failures before Pydantic parsing; rendered validation errors hide
  attacker-supplied input representations. Valid JSON timestamp roundtrips
  remain accepted. Future API/logging code must avoid serializing raw
  `ValidationError.errors()` inputs; current forecast call paths do not do so.

## Executed builder checks

| Check at `8f4b77a` | Python 3.12 | Python 3.14 | Retained evidence |
| --- | --- | --- | --- |
| Full source-bound native unit profile | 1,505 passed; zero failures/errors/skips | 1,505 passed; zero failures/errors/skips | [Unit packet](../assurance/native-unit-8f4/README.md) |
| Source-bound selected PostgreSQL profile | 288 passed; zero failures/errors/skips | 288 passed; zero failures/errors/skips | [PostgreSQL packet](../assurance/selected-postgres-8f4/README.md) |
| Local retained workflow replay | 101/101 verifiers and fresh persisted synthetic negative mission | 101/101 verifiers and fresh persisted synthetic negative mission | [Replay packet](../assurance/local-replay-8f4/README.md) |
| Focused forecast and queue contracts | 33 passed | 33 passed | Local builder run |
| Focused native forecast and queue integration | 42 passed | 42 passed | Local builder run |

An initial Python 3.12 replay failed **before any verifier** because its
installed-wheel identity probe timed out. Inspection found 29 unexpected
` 2.py` duplicate installed modules in each ignored local environment. Both
owned environments were recreated from the locked regular wheel; each then
had exactly 29 expected modules and no duplicates. Fresh replay attempts
passed on both versions. The failed preflight is retained in the replay
packet and is not represented as a passing run. The actor creating duplicates
is unknown; the installed-inventory gate remains necessary.

The focused test suites were run after the final source edits, and the full
profiles were source-bound to the exact committed tree. All execution and
review in this checkpoint came from the implementation team. The 43/43 core
mutation packet predates these two source fixes and is not claimed as mutation
coverage of the new guard branches.

## Remaining gates

GitHub Actions still needs its account usage reset before hosted execution
can be observed. The founder elected to wait for that reset. Licensed real
data, separately owned chronological holdout, actual qualified AEGIS Crew and
Red Team dispatch, protected reviewer isolation and a distinct signer remain
required. No paid call, main-branch merge or production deployment occurred.
