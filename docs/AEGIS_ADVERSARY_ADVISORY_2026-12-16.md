# AEGIS Crew advisory on isolated Adversary

**HELD / NOT_CERTIFIED.** This bounded review used Zero-Day subject commit
`e1166156b15480dd066fbb0eaefebf536931a2ae`, tree
`07b2dabc675cad12278b946f23193f343357de81`, in separate detached
clones. The pinned AEGIS source remains
`7085b69661fb7e83557f74e0a75b74c7ca9e8e6a` (tree
`9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784`). The reviewers were
uncalibrated, used builder-supplied execution dependencies, and had no
independent signer or hidden-holdout custody.

The 25 small advisory evidence files are retained outside Git in
`../engineering-evidence/aegis-adversary-e116615.tar.gz`, SHA-256
`5ea00d67665bf456550d3503525c6ca4217ae8a14ed2513092c4cde082b4d213`.
The archive includes only regular files with relative paths. This hash is a
local integrity reference, not proof of independent custody.

| Crew role | Executed check | Result |
| --- | --- | --- |
| AEGIS security | Five focused tests including actual Seatbelt dispatch passed; four additional wrong-scope, expired-session and extra-capability probes denied before launch. | No break in tested boundary; gate `INSUFFICIENT_EVIDENCE` at observed level 2. |
| AEGIS reliability | Five focused unit tests, three owned PostgreSQL post-resolution retry/session-expiry tests, and one timeout regression passed. | No break in tested recovery path; gate `INSUFFICIENT_EVIDENCE` at observed level 2. PostgreSQL binaries were builder supplied and hash checked. |
| AEGIS source | Traced worker, adapter, phased call site and registry; ran two worker inputs with distinct output. | One E2 claim drift: the worker sees aggregate scores, so it flags metric weakness and missing replication but cannot inspect factual counterevidence. Gate `INSUFFICIENT_EVIDENCE` at observed level 2. |

The source finding is accepted. The implemented registry task and registry
documentation have been narrowed to the behavior actually executed; factual
counterevidence remains an open mission capability. These three advisory
roles do not constitute the full Crew or Red Team. No deterministic AEGIS
verdict was produced. The earlier [Crew advisory](AEGIS_CREW_ADVISORY_2026-12-16.md)
records other bounded roles and the missing reporter prerequisites.
