# Runtime dependency review

**The installed Psycopg binary includes OpenSSL 3.5.9. Twelve published OpenSSL advisories include that version in their affected ranges.** The vendor rates all twelve Low. Their trigger conditions were not demonstrated on the reviewed private Unix-socket database path. The seven Python distribution versions matched the lockfile and the seven exact-version public package queries returned no matches. A tested coverage gap in those package feeds makes the separate vendor checks material. [OpenSSL 3.5 advisories](https://openssl-library.org/news/vulnerabilities-3.5/)

## Subject and evidence

Reviewed 2026-11-29 UTC, checkout `6e0a21039a9f12306065b12a67338496878bcfe2`, tree `bae6670962da5310b33725eb8a4d406ec8ea8ba8`. The target was the root CPython 3.12.14 macOS arm64 virtual environment. Pinned uv.lock SHA-256 was `bbf102db10790496576405f4429f7adb9eef638d0433712b1f773ba60ca4c35c`. The dependency list below follows installed runtime requirements, active environment markers and the declared Psycopg binary extra. Development and build-only tools were outside this set.

| Runtime distribution | Installed version | Declared license | Verified installed RECORD entries | Exact publisher metadata |
|---|---:|---|---:|---|
| annotated-types | 0.8.0 | MIT | 8 | [PyPI release](https://pypi.org/pypi/annotated-types/0.8.0/json) |
| psycopg | 3.3.9 | LGPL-3.0-only | 91 | [PyPI release](https://pypi.org/pypi/psycopg/3.3.9/json) |
| psycopg-binary | 3.3.9 | LGPL-3.0-only | 22 | [PyPI release](https://pypi.org/pypi/psycopg-binary/3.3.9/json) |
| pydantic | 2.14.4 | MIT | 113 | [PyPI release](https://pypi.org/pypi/pydantic/2.14.4/json) |
| pydantic-core | 2.50.5 | MIT | 12 | [PyPI release](https://pypi.org/pypi/pydantic-core/2.50.5/json) |
| typing-extensions | 4.16.0 | PSF-2.0 | 6 | [PyPI release](https://pypi.org/pypi/typing-extensions/4.16.0/json) |
| typing-inspection | 0.4.5 | MIT | 10 | [PyPI release](https://pypi.org/pypi/typing-inspection/0.4.5/json) |

The installed metadata and public PyPI metadata agree on the declared license expressions. All seven distributions ship their declared license file. The Psycopg wheel also embeds third-party native code; the Python package license alone does not establish licensing for each embedded component. Redistribution obligations and application license compatibility were outside this review.

For every compatible wheel, the filename, URL, size and SHA-256 in the lock matched its exact-version PyPI release response. The uv HTTP cache also contains the same filename and archive digest. Rehashing installed files verified all 262 hashed installed RECORD entries and all 248 hashed payload entries in the separately located cached wheel RECORDs. The seven installed RECORD files omit their own hashes, as expected. No mismatches appeared. Whole compressed wheel archives were not independently rehashed, and publisher attestations, signing identities, source-build reproducibility and additional files outside RECORD were not audited. [Installed and lock evidence](installed-and-lock.json)

## Python advisory coverage

The GitHub Advisory Database returned an empty list for each exact package-version query, and all seven PyPI release JSON vulnerability lists were empty. Direct maintainer-repository queries returned eight published Pydantic advisories and none from the five other repository endpoints queried. The installed pydantic-core metadata now points into the Pydantic monorepo; both that repository and the older pydantic-core advisory endpoint were included. The two Psycopg distributions share one upstream repository. GitHub listed seven newer Pydantic advisories dated October 29, 2026. Their V2 affected ranges end at 2.14.0 or 2.14.2, and the other October entries concern V1. The older 2021 advisory was patched on the V1 release branches. A separate global record for GHSA-mr82-8j83-vxmv ends before 2.4.0 on V2. None of these published ranges identifies the installed 2.14.4. [Pydantic maintainer advisories](https://github.com/pydantic/pydantic/security/advisories) [Global advisory](https://github.com/advisories/GHSA-mr82-8j83-vxmv)

As a coverage check, the same GitHub exact-version query and PyPI release endpoint both returned no matches for Pydantic 2.14.1 even though the maintainer lists it in an affected range. The package-wide GitHub query returned only two older records. The empty results therefore establish what those interfaces returned on the review date. New, undisclosed, unindexed and vendored-component issues remain possible. [Maintainer affected range](https://github.com/pydantic/pydantic/security/advisories/GHSA-qpmf-fgh3-ff25) [Public API lookup inventory and hashes](feed-inventory.json)

## Native component with published matches

The exact bundled libcrypto version function reported OpenSSL 3.5.9 dated September 29, 2026. Mach-O linkage shows that the bundled libpq loads the bundled libssl and libcrypto. Each row below has the same vendor severity, **Low**, and the same affected range, **3.5.0 inclusive through versions before 3.5.10**. The vendor lists **3.5.10** as the 3.5-branch fixed boundary. The availability of a replacement Psycopg wheel containing these fixes was not assessed. [Native inventory](native-inventory.json) [Vendor 3.5 series release notes](https://openssl-library.org/news/openssl-3.5-notes/)

| Vendor ID | Published | Affected feature | Vendor range and fixes |
|---|---|---|---|
| CVE-2026-84785 | 2026-11-24 | QUIC out-of-order stream fragments | [OpenSSL](https://openssl-library.org/news/vulnerabilities-3.5/#CVE-2026-84785) |
| CVE-2026-107494 | 2026-11-24 | QUIC connection-ID retirement | [OpenSSL](https://openssl-library.org/news/vulnerabilities-3.5/#CVE-2026-107494) |
| CVE-2026-121482 | 2026-11-24 | CRL processing in certificate verification | [OpenSSL](https://openssl-library.org/news/vulnerabilities-3.5/#CVE-2026-121482) |
| CVE-2026-84786 | 2026-11-24 | Non-SMTP DANE client | [OpenSSL](https://openssl-library.org/news/vulnerabilities-3.5/#CVE-2026-84786) |
| CVE-2026-107493 | 2026-11-17 | Appending to an existing PEM certificate stack | [OpenSSL](https://openssl-library.org/news/vulnerabilities-3.5/#CVE-2026-107493) |
| CVE-2026-124709 | 2026-11-17 | QUIC rejected stream retention | [OpenSSL](https://openssl-library.org/news/vulnerabilities-3.5/#CVE-2026-124709) |
| CVE-2026-35190 | 2026-11-17 | TLS 1.3 Suite B key-share processing | [OpenSSL](https://openssl-library.org/news/vulnerabilities-3.5/#CVE-2026-35190) |
| CVE-2026-88823 | 2026-11-10 | AES-GCM-SIV incremental AAD handling | [OpenSSL](https://openssl-library.org/news/vulnerabilities-3.5/#CVE-2026-88823) |
| CVE-2026-107496 | 2026-11-10 | CMS encryption with an EC group | [OpenSSL](https://openssl-library.org/news/vulnerabilities-3.5/#CVE-2026-107496) |
| CVE-2026-88822 | 2026-11-10 | QUIC automatic peer detection | [OpenSSL](https://openssl-library.org/news/vulnerabilities-3.5/#CVE-2026-88822) |
| CVE-2026-95691 | 2026-11-10 | Retransmitted QUIC cryptographic frames | [OpenSSL](https://openssl-library.org/news/vulnerabilities-3.5/#CVE-2026-95691) |
| CVE-2026-95692 | 2026-11-10 | AES-GCM-SIV IV handling | [OpenSSL](https://openssl-library.org/news/vulnerabilities-3.5/#CVE-2026-95692) |

The repository configures an owned local PostgreSQL socket, supplies an empty host address, and verifies the server data directory, disabled listen addresses and Unix-only connection. PostgreSQL documents that sslmode and gssencmode are ignored on Unix-domain sockets. This limits the transport exposure of the reviewed path. The review found no application invocation of the listed QUIC, DANE, CMS, PEM-stack, TLS Suite B or AES-GCM-SIV features. This is an inference from the audited source path, without adversarial runtime tests or proof of global unreachability. Other clients, network-enabled deployments, crypto use elsewhere in the process, and wheel reuse require separate assessment. [PostgreSQL connection parameters](https://www.postgresql.org/docs/18/libpq-connect.html#LIBPQ-CONNECT-SSLMODE)

## Client/server distinction and limits

Psycopg selected its binary implementation. The loaded libpq runtime and build versions both reported 180006, PostgreSQL **18.6**. The previously exercised laboratory server is **18.7**. Server updates do not replace this wheel’s libpq. The 18.7 vendor security table lists client fixes for utilities such as pg_dump and pg_restore. Those utilities do not establish a libpq vulnerability merely by sharing a PostgreSQL release line. The 18.7 release notes also describe a libpq GSS connection memory-leak fix. No database connection or IPC operation was made for this review. [PostgreSQL 18 security table](https://www.postgresql.org/support/security/18/) [PostgreSQL 18.7 release notes](https://www.postgresql.org/docs/release/18.7/)

The binary wheel carries ten dynamic libraries, including Kerberos and LDAP libraries. Their filenames and hashes were recorded; remaining native dependency versions and advisories, upstream backports, and per-library license notices were not exhaustively adjudicated. The pydantic-core wheel also ships a CycloneDX inventory with 101 components. A separate Rust-crate advisory sweep was outside this seven-package scope. Other architectures, Python 3.14, operating-system libraries, build/dev packages and deployment profiles were not reviewed. This evidence establishes neither a production verdict nor a security exception. No package was installed or changed.

Exact source URLs and response hashes for the package queries, Pydantic control queries, maintainer feeds and native vendor tables are retained in [the feed inventory](feed-inventory.json). The [OpenSSL match data](openssl-version-matches.json) preserves the dated vendor ranges.
