# Core mutation calibration at `e67667b`

This packet preserves the clean-pin, 33-defect builder mutation campaign at
commit `e67667b50658fac5aa59384c0af3e8acef83d57e`, tree
`1b58fb21be8c4af21e72b0f94e9df5883323d742`. It includes the new
process-spawn denial proof mutant. The original 13 mutants also remain killed.

The raw archive contains the report, patch inputs, source and detector hashes,
JUnit output, exception classes, stdout and stderr. `manifest.json` binds all
331 archived files and the archive bytes. Recompute the same-team checks from
the repository root:

```sh
python3 assurance/core-mutations-e67667b/verify.py
python3 assurance/core-mutations-e67667b/negative.py
```

The observed result was **33/33 killed with 33 clean baselines**. Both archive
tampering negative controls were rejected. `pack.py` documents the one-time
construction and refuses to overwrite the packet. This is builder evidence;
independent AEGIS assurance and production certification remain held.
