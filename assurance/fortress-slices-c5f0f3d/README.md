# Local phased, domain and reviewer transport evidence

Tested source commit `c5f0f3d197e54ca3477debfc563c50eb85b9d0b6`, tree
`1d2fe5581a28a3c76be8832a14b715208dfa5012`, branch
`codex/genesis-implementation`. Base `f2c4c68e48c0ddb197d147cc9ddaa9f9dc527c77`.
This index is committed later than its tested source and is not itself a
source-bound execution receipt.

| Local run | Exit/result | Primary SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile v17 | 0; 1,855 passed, 0 failures/errors/skips | `4d4073a0e3f93ef8bdb94e6388d7a83be581c43f372072bfa6022fe5e7c9aad2` |
| Python 3.14 installed-wheel unit profile v17 | 0; 1,855 passed, 0 failures/errors/skips | `0d58340e5957086a4a0477e1d79ba2b8a53471684172a2ecb16e67be56f095af` |
| Python 3.12 selected PostgreSQL profile v17 | 0; 588 passed, 0 failures/errors/skips | `1136d1bbfe5b65162c3a900e254c7ab64e43500752576fdd3870d92b7c3709f1` |
| Python 3.14 selected PostgreSQL profile v17 | 0; 588 passed, 0 failures/errors/skips | `f46d6feb10faf805a3adfb69481547f3548a4ea28e627b8d20da9375ae89e0da` |
| General planted defects | 0; 74/74 caught | `6265068bcfff5cb3707c40f541f6c87faa040e52e1a23980b25ba842bffae571` |
| Owned PostgreSQL planted defects | 0; 90/90 caught | `7082a87f2b48973ab45dfbecd81e948f25abf71b23f25c835e68b56921906c0c` |
| Local readiness checker | 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` | `cb57ed16a3dc7a1f83bd238562c71de5e251f1c7ab685ebcd4398e6a39b5e768` |

A separate combined local reproduction of changed reviewer, phased and domain
tests passed 170/170 under native macOS Seatbelt permissions. Ruff, `mypy`
for six changed source files and `git diff --check` passed before commit.

The two-admission public-synthetic run returned `PASS_BUILDER_ONLY`,
`NO_DISCOVERY`, certification `HELD`; packet
`artifacts/integrated-admission-c5f0f3d.json` has SHA-256
`823813958ddf19d8587b5f6b498359beccc0d7a795993248819d164cd0abc876`.
Its same-team structural verifier returned exit 0 at this source. The later
bind now checks current owner source status; a retracted first-round source
denies the packet in the PostgreSQL negative test. The check is not atomic
with later publication or independent source custody.

The version 2 public reviewer transport canary published four source-bound
operator records, each with zero model calls, qualification `HELD` and
reviewer activation `UNVERIFIED`:

| Runtime/fixture | Operator SHA-256 |
| --- | --- |
| Python 3.12 / public-a | `59fa30afd3be8b124b36286816dd59c232ff78ae455c50472ad5892df129e5a9` |
| Python 3.12 / public-b | `5758c1623f2137faa6bd4b59bd33dd510cb31edcfd6df733f5204d9bcbf2cbad` |
| Python 3.14 / public-a | `0606997f5d4236a54d9010d0ec79afc07f38e78b9f3701e20b4501d1f09eaf59` |
| Python 3.14 / public-b | `43a5aa448faa0b8671cbe0dd9a1e1acc0a510c9f74bf0cda20fb42c7a05a4bac` |

Each task response reports UID/EUID/GID/EGID equal to the scope probe and
trusted parent. The fixed reader self-reports that identity; the unkeyed
response hash and same-host operator do not create independent attestation.
The phased PostgreSQL controller now supplies a live scoped SYNTHESIZE grant
to the isolated worker preflight. The legacy SQLite controller remains a
laboratory direct-call path. No 26-role qualification follows.

The complete local Git bundle
`../engineering-evidence/zero-day-local-c5f0f3d.bundle` has SHA-256
`28aa7d072e3141a09c23aec492503568805886bbbc8fa637f5adcee72fd06b2d`.
`git bundle verify` passed. An explicit checkout restored the exact commit and
tree above to a separate clean directory; `git fsck --full` exited 0. This
is same-host recovery proof, not independent reproduction.

No GitHub contact, paid provider, deployment or canonical AEGIS modification
occurred. Protected reviewer custody, actual AEGIS Crew/Red Team dispatch,
licensed real data, independent holdouts and a separate verdict signer remain
unverified. Production remains `NOT_CERTIFIED`.
