# Engineering decision ledger

## 2026-11-28 — Offline laboratory authorization

The founder explicitly permits restricted offline laboratory implementation while independent assurance and certification remain held. Routine reversible decisions are delegated to Codex. Canonical AEGIS changes, paid provider calls, production deployment, main-branch modifications and merges remain prohibited. The next eight hours are an authorized work window, not a claim of eight hours of completed computation.

## D001 — Single local Python package

Use Python 3.12.14 and typed Pydantic v2 contracts for the first offline loop. Five primitives share an explicit controller; each has a singular output. An API and frontend are deferred because neither is needed to exercise the first measurable loop.

## D002 — Deterministic fixture adapters

No provider credentials or paid-call authorization were supplied. The first adapter is deterministic, local and explicitly synthetic. It must not claim to be an LLM, a live Scout or evidence of forecasting skill. Provider-backed execution remains unimplemented and held.

## D003 — Persistence scope

Implement a local transactional laboratory ledger with explicit backend identity. PostgreSQL remains the production persistence target; a local database is not a silent fallback and cannot establish PostgreSQL readiness. Recovery must validate transitions and history before advancing.

## D004 — Evaluation authority and isolation

Worker inputs exclude held-out outcomes. Separation by Python types or directories is insufficient to establish secrecy. Prove OS-level denial of protected paths, writes and network using a restricted runner before claiming isolation. Unsupported platforms fail closed. Test fixtures are public synthetic engineering data, never an independently owned hidden benchmark.

## D005 — Dependency selection

Verify and pin versions against primary package metadata and a reproducible lockfile. Use local virtual environments and a worktree-local cache. A successful installation proves compatibility in the tested interpreter, not the absence of vulnerabilities. Sources: https://pypi.org/project/pydantic/ ; https://pypi.org/project/pytest/ ; https://pypi.org/project/hypothesis/ ; https://pypi.org/project/mypy/ ; https://pypi.org/project/ruff/ .

## D006 — One-shot evaluation

The first laboratory controller uses one bounded candidate generation and one frozen evaluation pass. It does not feed outcome labels or evaluation feedback into another generation. Completed mission packets are recovered without another cognitive execution. Cross-process local execution uses an OS-managed mission lock; process death releases the lock without guessing at a lease expiry.

## D007 — Regular wheel installation

The host marks generated `.pth` files hidden, and Python skips them. An editable installation therefore installed metadata and a console script without making the package importable. Use `uv sync --frozen --no-editable` to install a regular wheel; do not change Python's path-file security checks. An installed-entrypoint regression exercises import with `-I`, independent of pytest's source path.

## D008 — Honest mutation accounting

Canonical AEGIS mutation verification recorded 66/68, with both survivors reproduced serially. A Zero-Day supplement tests the unisolated-filesystem admission guard and records retained wrong-type Git-object rejection as observed equivalent behavior. It does not rewrite the original count. Canonical AEGIS remains unchanged.

## D009 — Review fixes: reservations and startup gates

Fresh advisory review reproduced unlimited failed worker attempts because only successful stage events consumed budget. Reserve execution durably before startup probes or worker launch, finalize failures into the same reserved slot, and fail closed on abandoned reservations after interruption. A real SIGKILL regression checks persistence and OS lock release. Partial successful synthesis is recovered from its recorded output. Sandbox startup proof is now required by the controller, not merely exercised in tests; a failed report holds dispatch.

## D010 — Primitive definitions remain unqualified

The registry records exactly the five implemented deterministic components, their singular tasks, typed contracts, capabilities, versions and source artifact hashes. Its canonical digest is carried in each packet. These are consistency bindings, not proof of specialist competence. All qualification records remain UNQUALIFIED_LABORATORY; no code path promotes them to independently qualified status.

## D011 — Deferred database service

The installed libpq distribution supplies client/initdb utilities but no PostgreSQL server executable. No server was installed, started against an existing database, or replaced by an implicitly selected backend. PostgreSQL runtime verification and production queue integration remain deferred.
