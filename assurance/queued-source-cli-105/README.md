# Queued synthetic source laboratory packet

Producer source commit `105f29a7d6dbce29517a82cc35056afb75e84229`, tree
`b723f1575946ac81fe530f6c457634e7980430c7`. Both Python 3.12 and 3.14
completed the two public synthetic controls through owned local PostgreSQL,
with one preparation and one completion queue acknowledgement per mission.
The four producer/auditor interpreter combinations returned `CONSISTENT`.

`raw/` retains each summary, canonical cycle stream, heartbeat metadata and
owned-server lifecycle receipt. `manifest.json` binds their bytes. Run
`verify.py` and `negative.py` from a checkout of the exact producer commit
with this packet copied into the same relative path. A later checkout with
changed runtime or tool source intentionally fails this local pin check. The
verifier checks all
53 local tool and runtime Python files against the producer Git pin before
running the auditor, and rejects extra Python files in those import roots.
A modified auditor file and an untracked import-shadow module are explicit
negative controls.
Manifest and raw-file reads are size-bounded and refuse nonregular files;
an oversized receipt is another negative control.
This source check does not attest the host, Python interpreter, third-party
packages or Git binary. These are unsigned,
same-team builder records; the HMAC key and resolved outcomes never entered
the queue. The auditor cannot authenticate the opaque HMAC tag without that
key. Real data, independent assurance, hosted CI and certification remain
HELD. Production is **NOT_CERTIFIED**.
