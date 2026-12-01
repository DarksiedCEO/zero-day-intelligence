# Overnight branch review closure

The source review compared Zero-Day base `26f40c490916f202785d03c85bf979f390d7b165` with head `34ce1d96016ce73f33783cefedbaf7a28ebf5144`, tree `3660734dafca7b3d873bdacedee78c7390164cc3`. The later checks sampled the repaired files by SHA-256. This is same-team advisory engineering evidence.

| Original observation | Subsequent observation |
|---|---|
| A grant clock reading the public synthetic dispatch counter blocked the confirmed claim thread on its own counter lock. Both interpreter lanes retained a committed claim. | The original observer completed all 27 samples on each interpreter. Both claims returned within a second. Four focused cases passed per lane, covering the counter, grant expiry and interleaved settlement. |
| Optimized compilation removed the transport packet checker's assertion comparisons while retaining its success print. | Three assertion-based packet checkers now explicitly refuse optimized execution. On both interpreters every ordinary run returned 0 and every optimized run returned 1 with empty stdout. |
| A short write followed by a simulated storage error left a one-byte final reservation file. | Both lanes reproduced the incomplete reservation and absence of a success receipt. The revised usage document now describes incomplete initial files and reserves its staging guarantee for terminal success records. |
| The newly curated budget packet checker made source binding, full-matrix and inventory checks conditional on the checkpoint file's existence. | The repaired checker unconditionally reads the checkpoint. On CPython 3.12.14 and 3.14.4 the retained packet with a missing checkpoint exited 1 with FileNotFoundError and empty stdout. The intact packet exited 0 on both interpreters. The exact same verifier bytes ran in both conditions. |

The fourth repair's checker SHA-256 is `255ef24d9fd0925c10cb4edca343927c0841d5bf480c61ab6a0a880a51586082`. Named raw receipts for this check are `checkpoint-cpython-312.json` and `checkpoint-cpython-314.json`. Both include exact arguments, observed exits, stdout, stderr and before/after hashes. The coordinator retains its earlier failure run and original verifier under `artifacts/budget-packet-checkpoint-fix/`. Earlier observations and their closure receipts retain their original filenames in this directory.

The fixed behavior was observed within this bounded review. Native CLI execution and broad unit runs have separate coordinator receipts. This review measured no independent specialist activation, calibration, hidden-holdout custody, provider integration, real expenditure or production behavior. All qualification and certification gates remain with their designated owners.

The root inventory names each review file and its SHA-256 relative to this directory. It also records directory entries and pytest-generated symlinks. For symlinks the digest covers the literal target bytes returned by readlink. The inventory excludes only its own root file.
