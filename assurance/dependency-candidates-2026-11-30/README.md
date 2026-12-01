# Dependency candidate evidence — held investigation

This portable builder-side packet curates five completed artifact investigations on2026-12-01. It documents a blocked dependency qualification, not a dependency upgrade, independent assurance or certification. Canonical default dependency/lock/runtime profiles were not changed by these investigations.

## Findings and actual execution boundary

* Official PyPI queries report psycopg/psycopg-binary/psycopg-c3.3.9 as latest, while direct3.3.10 queries returned404. OpenSSL's published3.5.9/4.0.3/4.1.0 remain inside the twelve relevant Low affected ranges; vendor fix boundaries3.5.10/4.0.4/4.1.1 were not published on the retained download page. No gate-clearing published upgrade was found. Raw successful/failed official responses, exact URLs/statuses/timestamps/hashes and collector scripts are retained; this is a time-specific observation, not a permanent release claim.
* A C-extension/no-SSL-libpq build protocol was prepared, but no third-party build backend or compiler build ran. Six official wheel/sdist inputs were downloaded and actual SHA256 checked; they are omitted here while their exact filenames/URLs/hashes/licenses and member inventories remain. A fork-capable sandbox was proposed, not qualified; process/resource escape limitations remain explicit.
* Docker CLI29.9.2/Desktop4.98.0 was installed; a limited read-only query to the verified local Unix endpoint could not connect. No VM/container/image/workload was started or listed. No usable dedicated VM-backed build boundary was established. Linux containers also do not directly produce a Darwin extension linked to the retained Mac libpq.
* Pure-Python discovery/implementation selection was source-reviewed, then twelve actual candidate subprocesses ran through unchanged SandboxRunner policy2, six per ABI. The actual positive import exited1 on BOTH3.12 and3.14 because REAL ctypes import calls os.uname and received EPERM BEFORE Psycopg import/library discovery. No uname shim or sandbox relaxation was used. Missing-file/SHA/wrong-path-mode guard prechecks returned20 in six runs; the wrong-path mode explicitly forces denial, so those receipts are NOT proof of hostile loader substitution resistance. Invalid-mode and dlopen negative targets were blocked by the same earlier ctypes import, NOT passed. No actual libpq version/dladdr identity observation or successful Psycopg import occurred.
* The twelve-receipt COLLECTION command exited0 only because it collected outcomes and verified staged inputs unchanged. That is NOT qualification. Candidate remains HELD; no DB lane, provider, IPC action, paid execution, default migration or production promotion follows.

## Packet layout and omissions

`evidence/` preserves all reports, collector/probe/staging/inspection code, raw metadata/pages, decoded subprocess output, source snippets, input hashes and original inventories from:

1. overnight-dependency-preflight-2026-11-30
2. psycopg-candidate-build-plan
3. local-build-isolation-feasibility
4. psycopg-pure-candidate-preflight
5. psycopg-pure-candidate-qualification

`curation-manifest.json` records EVERY source regular file, copied or omitted, with exact SHA256/bytes and omission reason. Wheels/sdists and staged vendor/native inputs are excluded; only the trusted candidate probe from qualification/inputs is included. No dylib/executable, archive, environment, database or SDK is included. Source text is data, never executed by curation. Copied payload4,772,124bytes, below the8MiB cap. The absolute source paths in historical receipts identify their original execution location; relocating files does not create execution at the destination. Scripts are retained detector/collector history, not automatically runnable from this relocated layout; no script is invoked by the verifier except its own fixed inventory validation.

Original nested inventory.json files describe their ORIGINAL artifact trees and can name intentionally omitted archives/input files. They are retained raw evidence, not destination-completeness claims. `source-inventory-checks.json` records successful entry-byte/hash checks before copying. The exact destination root `inventory.json` is the packet completeness authority: it includes EVERY regular packet file, including ALL nested inventories, except itself. `verify_inventory.py` detects missing/unlisted/changed files and unsafe symlinks without executing subject/vendor code or contacting services.

## Verification

From any directory:

    python3 /absolute/path/to/assurance/dependency-candidates-2026-11-30/verify_inventory.py

The verifier validates exact file sets, bytes and SHA256, all inclusion/omission manifest relationships and the twelve child receipt outcomes. It deliberately requires the positive imports remain recorded as BLOCKED. A successful verification means packet consistency only; it does not convert failed qualification into PASS or assert authenticated evidence origin. Sandbox outputs are decoded text returned by the canonical owner, not original pipe-byte captures. Historical parent tool exit observations are builder-observed and not signed OS attestations.

Primary sources remain directly linked in the retained reports: [PyPI](https://pypi.org/pypi/psycopg/json), [Psycopg installation](https://www.psycopg.org/psycopg3/docs/basic/install.html), [OpenSSL downloads](https://openssl-library.org/source/), [OpenSSL advisories](https://openssl-library.org/news/vulnerabilities-3.5/), [Apple SIP](https://developer.apple.com/library/archive/documentation/Security/Conceptual/System_Integrity_Protection_Guide/RuntimeProtections/RuntimeProtections.html). No protected calibration data or canonical AEGIS changes are part of this packet.
