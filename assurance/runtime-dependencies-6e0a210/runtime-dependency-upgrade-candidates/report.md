# Psycopg binary upgrade candidates

**No published upgrade pair met the requested criteria at 2026-11-29 18:36 UTC.** Both official PyPI project indexes identify 3.3.9 as current and contain no higher version with release files, including prereleases. The upstream release notes list 3.3.10 as unreleased. The direct 3.3.10 metadata endpoints for both distributions returned HTTP 404. Consequently there is no official upgrade wheel pair, hash, bundled OpenSSL or libpq version to verify or send into compatibility testing. [Psycopg index](https://pypi.org/pypi/psycopg/json) [Binary index](https://pypi.org/pypi/psycopg-binary/json) [Maintainer release notes](https://www.psycopg.org/psycopg3/docs/news.html#future-releases)

OpenSSL’s 3.5 advisory index identifies versions before 3.5.10 as affected by the twelve previously recorded Low advisories. The public LTS downloads page currently lists 3.5.9 and has no 3.5.10 tarball listing. A documented fix boundary does not establish availability of a released replacement artifact. The installed 3.3.9 CPython 3.12 macOS arm64 wheel previously reported OpenSSL 3.5.9 and libpq 18.6. The installed CPython 3.14 distribution declares matching native-library RECORD hashes for libssl, libcrypto and libpq. This second-ABI comparison used metadata only. [OpenSSL downloads](https://openssl-library.org/source/) [OpenSSL 3.5 advisories](https://openssl-library.org/news/vulnerabilities-3.5/) [Native inventory](../runtime-dependency-review/native-inventory.json)

## Current release baseline

The project at `db2fe3be02047fc2a9d851b4b75b97ea62c93e9a` uses the same uv.lock and pyproject.toml blobs as the reviewed `6e0a210` runtime. The two packages declare LGPL-3.0-only and require Python >=3.10. On CPython the binary extra requires exactly psycopg-binary==3.3.9. On macOS, typing-extensions>=4.6 applies to Python 3.12 and the project’s 4.16.0 pin satisfies it. Python 3.14 does not activate that marker. The tzdata requirement is Windows-only. These are properties of the available pair. Future dependency and licensing changes remain unknown. [Psycopg 3.3.9](https://pypi.org/pypi/psycopg/3.3.9/json) [Psycopg binary 3.3.9](https://pypi.org/pypi/psycopg-binary/3.3.9/json)

| Official current wheel | Published UTC | SHA-256 matched to lock |
|---|---|---|
| `psycopg-3.3.9-py3-none-any.whl` | 2026-11-12 | `d2d7d04a1ce6dab4f5b27316bea3b52585cafa2f2d631e5b09dd69823f5c26f6` |
| `psycopg_binary-3.3.9-cp312-cp312-macosx_11_0_arm64.whl` | 2026-11-12 | `08689018e9169ca8e6769f5b3f2ce748442bda95b5f1ec260995a8ff63e6d6a4` |
| `psycopg_binary-3.3.9-cp314-cp314-macosx_11_0_arm64.whl` | 2026-11-12 | `e853041acf10de2dcb595167138dc9fc27de293d67caa1d80ed282ec27a28e87` |

All three files were unyanked. The current PyPI release vulnerability lists and shared Psycopg-maintainer advisory endpoint returned no entries. Those feeds cannot establish native-library coverage. The prior review checks the twelve OpenSSL ranges separately and documents a demonstrated package-feed coverage gap. The isolated Unix-socket path has no demonstrated trigger for these advisories. No security exception or production approval follows. [Maintainer advisories](https://github.com/psycopg/psycopg/security/advisories) [Dated dependency review](../runtime-dependency-review/report.md)

## Compatibility-lane decision

There is no published official pair to test against the OpenSSL >=3.5.10 and libpq >18.6 criteria. A future candidate requires release files for both normal arm64 CPython ABIs, their archive hashes, exact bundled native versions, new dependency markers/license data, and a current advisory check. A development-version documentation label supplies none of those artifacts. The review installed no packages, downloaded no wheels, executed no wheel code and opened no database connection.

[Public metadata, response hashes and timestamps](public-metadata.json) · [Installed wheel metadata comparison](baseline-native-metadata.json)
