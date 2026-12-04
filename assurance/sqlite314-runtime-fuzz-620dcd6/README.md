# Python 3.14 bounded malformed SQLite replay

**Same-team laboratory evidence; qualification and production certification
remain HELD.** The original Python 3.14 native run under the default Seatbelt
policy was blocked before auditor import because its installed SQLite extension
required a Homebrew dylib outside the allowed read roots. That original result
is not relabeled as a pass.

A prior healthy profile proved one narrower alternative: unchanged canonical
Seatbelt policy 2 with read and executable mapping access to exactly
`/opt/homebrew/Cellar/sqlite/3.53.0/lib/libsqlite3.3.53.0.dylib`, SHA-256
`b4e993433371d8375b3db569a08789cbf2ea9ccc8c5e513d0e01b994fde73a78`.
No Homebrew directory grant, loader shim, binary change or policy edit was made.
The first malformed replay attempt stopped before any sandbox launch because
all five pinned runtime files had a changed device ID. Their content hashes
and remaining recorded metadata matched. A fresh profile recorded the new
exact identities and bracketed every subsequent child launch.

The final profile used auditor source at commit
`620dcd604e68660bc3c0128afd10805e51fd0d6c`, tree
`cc09f71cb9920acdc181f8142e4de968c8d962eb`, auditor SHA-256
`3d7311ae937ca50530baab27db1de485b89922748831bb2e4496b56295b86f90`.
All eight canonical startup controls and eight actual-profile denials passed;
the positive public read and healthy Python 3.14 SQLite import passed. The
historical malformed UTF-8 image was rejected as `AuditRejected`.

The same 500 indexed cases and seed `73452` from the earlier Python 3.12
replay completed inside the restricted child. The child recorded 600 API
observations: 160 accepted observations, 437 `AuditRejected`, and three
`OutsideAuditProfile`. File descriptors began, ended and peaked after each
case at three. The child emitted no stderr and returned zero. No malformed
SQLite image was opened by the parent verifier; it only checks hashes and
the case ledger. No provider, payment, model call or real spending occurred.
The unchanged worker's `accepted_api_calls` field is historically misnamed:
healthy-control observations contain two API calls. The number 160 is not a
count of all public API invocations.

`raw.zip` retains the runtime design, prior healthy proof, failed first
attempt and complete final 12-launch profile. `manifest.json` binds all 123
members by byte length and SHA-256. No installed runtime library or other
vendor binary is included. The static verifier checks the exact source Git
objects, all bracketed before/after identities, runtime device rebinding,
access controls and every case result without starting a sandbox child:

```sh
python3 -I -B assurance/sqlite314-runtime-fuzz-620dcd6/verify.py
```

The runtime files reside in a developer-owned Homebrew tree. Equal endpoint
hashes and metadata do not rule out transient replacement between samples or
establish independent custody. The 500 cases are bounded robustness probes,
not evidence of forecasting skill or specialist activation.
