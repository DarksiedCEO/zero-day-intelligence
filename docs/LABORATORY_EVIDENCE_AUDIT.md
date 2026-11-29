# Laboratory evidence consistency audit

`tools/audit_laboratory_evidence.py` checks an already committed assurance bundle without executing its recorded commands, subject tests or models. It returns `CONSISTENT` or `INCONSISTENT`; neither is an AEGIS verdict, execution attestation, independent reproduction or production certification.

```sh
.venv/bin/python tools/audit_laboratory_evidence.py --repository "$PWD" --bundle assurance/laboratory-2609ae8 --output artifacts/evidence-audit.json
```

Run from the repository being inspected. The input must be a tracked directory under `assurance/`. Output, if requested, is a newly created file under `artifacts/`; existing files are never overwritten. No network, database or paid model call is required. Git lazy fetching is disabled.

The audit checks the complete tracked SHA256 inventory, exact Git commit/tree and source blobs, both interpreter manifests, matching nonempty JUnit identities/counts, declared test commands and every mutation baseline/detection. It independently recomputes sibling hashes, permitted assertion exception classes, source patches and selected test binding. It rejects boolean exit codes, duplicate/nonfinite JSON, XML DTD/entities, empty/skipped/error results, wrong subjects, stale output paths and command/report contradictions.

Reads are descriptor-relative with no-follow and hardlink checks. Paths are canonical relative paths; traversal and case/Unicode aliases reject. Limits are 4,096 inventory files, 8 MiB per file, 64 MiB cumulative read bytes and a 60-second audit window. Bounded Git subprocesses use fixed read-only argument vectors; strings inside evidence remain inert. The tool trusts the local Git executable/configuration and host ownership and cannot defeat a malicious owner replacing the entire bundle/toolchain.

All inputs can be forged by an untrusted producer. Hash/source consistency does not prove that commands actually ran, who ran them, whether the reviewer was independent or whether timestamps are truthful. Original AEGIS mutation/calibration evidence remains separate. The tool never upgrades artifacts into trusted classifications or certification.
