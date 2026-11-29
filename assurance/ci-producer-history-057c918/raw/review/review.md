# CI source-auditor failure at 8bf58d8

The hosted checkout fetched a single commit. The finite evidence fixture requires historical producer 91fd9fa and the compact fixture also requires 5e6f4cc. Providing that history fixed all 19 reproduced failures and setup errors while retaining the same reader, tests and golden data.

**Hosted observations.** Run 46317017593, job 141516119904, logged checkout depth 1 and an explicit fetch with `--depth=1` at `8bf58d824b93e2dbef4185f9b6aedceaf178eb0f`. Ruff and mypy passed. Pytest reported 6 failures, 1,174 passes and 13 errors. The negative-fixture CLI and mutation steps were then skipped. The hosted failing-step log shows the compact setup's `git.blob` call failing, and the finite checks stopping at stage `source`. GitHub's original process did not separately print `cat-file -t` diagnostics for both historical commits. [Hosted run](https://github.com/DarksiedCEO/zero-day-intelligence/actions/runs/46317017593) · [Original checkout lines](hosted-checkout.json) · [Full decoded job-log fingerprint](hosted-full-log-digest.json)

**Code paths.** The finite fixture supplies the full 91fd9fa commit and tree from lines 17–18 of the pinned test. The reader’s source check requires a local commit, resolves its tree, enumerates its fingerprint and reads blobs through fixed local Git commands. The compact fixture directly reads blobs at the full 5e6f4cc producer revision on test line 150 before calling the reader. The source blobs and golden files used in both local phases match the corresponding 8bf58d8 Git content. [Source and workflow hashes](source-and-patch.json)

| Local experiment at identical checkout | Historical object availability | Focused 39-test outcome |
| --- | --- | --- |
| Fresh isolated depth-one fetch via file transport | Both producer commits, the compact fixture blob and the finite tree probe returned exit 128 | Exit 1. Six failures, 20 passes, 13 setup errors. All 19 affected node IDs matched hosted CI. |
| Hydrate the same repository's 8bf58d8 ancestry | Both producer commits, the compact blob and the finite tree probe succeeded | Exit 0. All 39 passed. |

The same Python interpreter and tested files were used in both phases. Only local Git history was hydrated. This comparison reproduced the auditor failure selection; it did not rerun the complete hosted workflow. [Raw comparison with commands](comparison.json) · [Matching node identities](matching-node-ids.json) · [Shallow JUnit](shallow.xml) · [Hydrated JUnit](hydrated.xml)

**Workflow review.** Add `fetch-depth: 0` under the existing pinned checkout action. Both original fixture commits are ancestors of the CI subject. Full history preserves these and future retained ancestor fixtures without requiring credentials or network access inside the offline reader. The reviewed workflow changes exactly two lines, one setting and its explanatory comment. Its SHA-256 is `f1bc9ca3afa38cd90e177aa623be416e43cb7c8a5b9699bf016c2cc51db69d9d`. The existing read-only permissions, action pin, disabled credential persistence and test commands are unchanged. A new hosted run establishes the result for the submitted workflow and its downstream steps.
