# Read-only dependency preflight

Observed 2026-12-01 around05:10UTC. Builder-side investigation only; no installation, build, dependency/lock edit, database start, IPC action or qualification execution occurred. The inherited binary profile remains unchanged. This report does not certify a replacement.

## Decision

No published fixed drop-in upgrade was found. Official PyPI metadata reports psycopg, psycopg-binary and psycopg-c3.3.9 as latest; direct3.3.10 package queries return404. Development documentation's3.3.10 heading explicitly says unreleased. OpenSSL's downloads list3.5.9 LTS,4.0.3 and4.1.0; the twelve current Low advisories affecting3.5.9 also affect those published4.x versions. Their vendor fix boundaries are3.5.10,4.0.4 and4.1.1 respectively. A referenced fix commit is not evidence of a published supported package.

Primary sources: [PyPI psycopg](https://pypi.org/pypi/psycopg/json), [binary](https://pypi.org/pypi/psycopg-binary/json), [C](https://pypi.org/pypi/psycopg-c/json), [release notes](https://www.psycopg.org/psycopg3/docs/news.html), [OpenSSL downloads](https://openssl-library.org/source/), [OpenSSL3.5 advisories](https://openssl-library.org/news/vulnerabilities-3.5/). Raw responses, timestamps, statuses and hashes are retained; failed requests remain explicit.

The twelve records are enumerated in openssl-current-advisories.json. OpenSSL3.5's published LTS endpoint is8April2030;4.0 and4.1 have shorter lifetimes. Merely changing major versions cannot clear this gate. No exploit was demonstrated in this investigation; the existing private Unix-socket scope does not establish universal unreachability or authorize an exception.

## Proposed next bounded experiment — unexecuted

Qualify psycopg3.3.9 plus psycopg-c3.3.9, linked to a fully pinned PostgreSQL18.7 libpq built without OpenSSL, for the existing private Unix laboratory only. This removes the bundled OpenSSL component from that client dependency profile; it does not patch OpenSSL or establish that the whole Python process contains no OpenSSL. Official [Psycopg installation guidance](https://www.psycopg.org/psycopg3/docs/basic/install.html) supports local C builds linked to local libpq.

Actual read-only otool inspection of artifacts/postgres-lab/install/lib/libpq.5.dylib lists only libSystem besides its own install name. Its installed pg_config.h identifies18.7 and undefines USE_OPENSSL and USE_LDAP. Hashes and exact command output are in local-input-identities.json and local-libpq-inspection.json. These are observations of retained bytes, not freshly reproduced build provenance. The existing four-executable build manifest alone must not be presented as authentication of every library/header.

The inherited PostgreSQL source recipe pins18.7 tar.bz2 SHA256441dfae4280cae3e0425e5f876f80559fb0731c140f1aae22b3e5a54d0411bfd, clang21.0.0 and MacOSX15.4 SDK. Its configure command omits optional SSL and disables ICU/readline/zlib/LDAP. The direct official build-document fetch timed out; the retained configure/header and linkage observations support only this local candidate. Do not assume any additional configure flag or transitive property without checking it. [Official checksum](https://ftp.postgresql.org/pub/source/v18.7/postgresql-18.7.tar.bz2.sha256) was retrieved successfully.

Selected-package-metadata.json records exact sdist URLs and advertised hashes: psycopg3.3.9 SHA25687c1d85c3e0e88e811d3c0b3808f947bd967c6faf34af6cd86fd021f77793d6c; psycopg-c3.3.9 SHA256591fcbcb40e089235a7f096b9e887e71ccae78fd337aba198d918e33707c5e01. Archives were not downloaded or verified. Tagged C-build metadata pins setuptools84.1.0 but leaves wheel>=0.37; a reproducible candidate must select and hash an exact compatible wheel build dependency, not claim this proposal is already fully pinned. The sdist-generated C path should avoid introducing an unpinned Cython build. Any compiler/SDK/header/linker inputs and produced wheels/dylibs need manifests.

Both packages declare Python>=3.10, and the tagged C metadata includes3.12/3.14 classifiers. That is compatibility declaration, not local ABI proof. Test CPython3.12.14 and3.14.4 separately. Use PSYCOPG_IMPL=c and assert actual implementation to reject silent fallback. The pure-Python alternative is less attractive here: its macOS loader uses ctypes library discovery and optionally pg_config; no direct PSYCOPG_LIBPQ selector was observed. Avoid ambient Homebrew/system resolution or global library changes.

## Integration and security gates before adoption

1. Build in a separate candidate environment after explicit assignment, from hash-verified sdists and exact build inputs, without modifying the existing binary environment. Preserve old profile evidence.
2. Bind runtime/build libpq versions, absolute loaded path, dylib hash, wheel hashes and transitive linkage on both ABIs. Fail if psycopg-binary remains installed or C selection/library resolution differs. Inventory Python's other loaded crypto libraries separately.
3. Version dependency-evidence profiles explicitly. tools/soak_laboratory.py and tools/audit_source_laboratory.py currently name psycopg-binary in required distribution metadata. A lock-only switch would break that contract; do not weaken existing hash checks or reinterpret historical reports.
4. Preserve private Unix-socket-only configuration, exact owned-server identity, denied worker network and default-deny policy. Exercise negative TCP/loader/fallback controls. A no-TLS build must never become a plaintext remote fallback. Future remote/TLS operation requires a different reviewed profile.
5. Run focused import/ABI checks first, then unit suites on both versions, normal-owned selected PostgreSQL and queue controls, unchanged mutation catalogs, finite positive/negative source loop and replay/export-auditor conformance with explicit profile identity. Observe actual exits and normal reaping. No claims from collection-only tests or reconstructed executions; no historical IPC cleanup.
6. Reassess native advisories and dependency licenses for the entire candidate; removing one vulnerable bundle is not an all-dependencies security finding. Record residual host trust, local loader tampering and package supply-chain assumptions.

PyPI/tag metadata declares LGPL-3.0-only for Psycopg; retain license and distribution/source/relink obligations. PostgreSQL's [official permissive license](https://www.postgresql.org/about/licence/) is separate. Any future OpenSSL3+ profile adds Apache2.0 obligations. This is an engineering inventory, not a legal determination. Two attempted GitHub license/setup paths returned404 and supply no license-file evidence; package declarations are identified as such.

## Evidence limits

Network restriction initially caused DNS errors; the complete failed attempt is retained in restricted-attempt/. A separately authorized read-only network query then obtained public official metadata; postgres-build timed out and two guessed GitHub paths returned404. No fallback unofficial source was used. Query collector code and all raw results are retained. Exact package archive bytes and newly built artifacts remain unverified. Source tree may advance concurrently under the sole implementation owner; local-input-identities.json records the observed HEAD and specific input hashes rather than asserting a clean immutable execution pin. Inventory excludes only this directory's exact root inventory.json and includes nested inventories if present.
