# Disposable PostgreSQL bootstrap

The local lab built PostgreSQL **18.7** from the official release source on 2026-11-28. It is an ignored development artifact, not a production distribution or AEGIS certification. No existing database was used.

Source: https://ftp.postgresql.org/pub/source/v18.7/postgresql-18.7.tar.bz2

Checksum: https://ftp.postgresql.org/pub/source/v18.7/postgresql-18.7.tar.bz2.sha256

Verified SHA256: `441dfae4280cae3e0425e5f876f80559fb0731c140f1aae22b3e5a54d0411bfd`.

Official installation reference: https://www.postgresql.org/docs/18/install-getsource.html

The bootstrap downloaded only the public source and checksum over HTTPS before building. Archive extraction checked every member, rejected absolute/traversal paths, required the expected top-level directory, and rejected links and other nonregular members. Build subprocesses used a small explicit environment without inherited credentials. Nothing was installed globally and no system service was registered.

## Local artifacts

All build artifacts live under `artifacts/postgres-lab/`:

- `install/bin/postgres`, `initdb`, `pg_ctl`, and `psql`: actual compiled binaries.
- `manifest.json`: source and server binary SHA256, compiler/make versions, explicit environment, build commands and smoke result.
- `build.log`: build and installation transcript, including earlier configuration failures.
- `bootstrap.py`: local source verification, safe extraction and build driver.
- `smoke.py`: disposable private cluster demonstration with bounded commands and shutdown in `finally`.
- `run-*/`: private test data and command/server logs, retained after shutdown for evidence.

Paths in the manifest are absolute for this checkout. Artifacts are intentionally ignored and must be rebuilt on another machine. The initial CLT default MacOSX27.0 SDK was incompatible with its linker (`unknown architecture arm64e.x1`). The successful build explicitly selected the already installed `/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk`, using Apple clang 21.0.0 and system make. Configure used `--without-icu --without-readline --without-zlib --without-ldap` and the private installation prefix. TLS was not enabled; this is a Unix-socket lab only.

## Observed execution

The smoke run initialized a fresh cluster with explicit `genesis_lab` owner, local trust authentication and host authentication rejection. It configured `listen_addresses = ''`, a private Unix socket, and port 57437 (socket filename only). It created its own `genesis_smoke` database, returned PostgreSQL 18.7 from `version()`, returned 42 from `6*7`, verified the empty listen address, and returned `genesis_smoke|genesis_lab`. The recorded postmaster PID was 4888 and exact-directory shutdown succeeded; the manifest records `stopped: true`.

The filesystem sandbox blocks PostgreSQL's required macOS `shmget` operation. Running this local smoke test therefore required reviewed execution outside that sandbox; it did not enable network listening.

## Integration harness contract

Consumers should discover `server_binary` from `manifest.json`, verify its recorded hash and version, and create a new owned cluster for each suite. Do not reuse the retained smoke data or probe existing databases. Use explicit user/database/socket parameters, `psql -X -w`, `PGPASSFILE=/dev/null`, `PGSERVICEFILE=/dev/null`, and a sanitized environment.

macOS limits Unix socket path length. This checkout's absolute path exceeds that limit, so create a fresh mode-0700 container with `tempfile.mkdtemp(prefix='genesis-pg-', dir='/private/tmp')`; place an ownership marker and a single socket-directory symlink inside it. The symlink must resolve to a fresh mode-0700 socket directory physically within the suite's owned artifact directory. Record both paths. After stopping only the exact owned data directory and verifying the owned PID marker, unlink the owned alias and marker and remove the empty container; do not recursively clean external paths. `smoke.py` demonstrates this arrangement and removes its alias on exit.

Use `pg_ctl -D <exact-new-owned-data> -w -t 30 start` and bounded shutdown of the same path, with cleanup in `finally`. Keep `listen_addresses=''` and host authentication rejection. A fresh lab is authorized for tests; production or preexisting database operations are outside this procedure.
