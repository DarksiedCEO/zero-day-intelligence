# Actual stale-wheel refusal

At pinned78004b7, a trusted operator negative control temporarily replaced one regular-wheel Python module with the exact known1849bb9 Git blob. The real verification supervisor returned exit1/FAILED before admitting a pytest child. It reported installed runtime bytes inconsistent with pinned source. All27 runtime Python files were restored to their original hashes in a finally block. The probe process itself exited0 after checking the expected refusal and restoration.

This targeted admission control ran through Python3.14; it is not a unit-suite rerun, database execution or independent assurance. Original successful matrix outputs were not changed. Only a known historical module was planted, and its implementation was not imported by the manifest-only installed-package probe. No dependency, RECORD or source Git blob was altered.

Raw summary and commands identify the tested subject, environment lane, exact old/new hashes and actual exit. Unsigned builder evidence only; production remains NOT_CERTIFIED.
