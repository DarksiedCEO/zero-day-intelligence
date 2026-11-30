# Evidence inventory completeness correction

A root audit found that the nonkill detector packet's outer inventory omitted
two nested inventory files. Both the original producer and the coordinator's
first validator filtered every basename `inventory.json`, despite claiming to
exclude only the packet's own root inventory. The original packet contained
553 payloads and listed 551. Raw tests and classifications were unchanged.

The corrected packet retains the exact original inventory and correction
metadata, includes both nested inventories and now lists 555 payloads. The
validator compares exact relative path sets and excludes only the root path.
The original failure exited 1; the corrected validation exited 0. The coordinator
separately observed exit 0 and retained its output. The original inventory is
also available at commit `a8bf7492fe02f2cbaf27be903e1c64fed08dcc39`.

A broader coordinator audit checked all 28 other existing top-level JSON
inventory packets: 8,591 payloads and 82,325,391 bytes. Their exact path sets,
SHA-256 values and declared sizes matched. This scope excludes the actively
written endurance output, non-JSON manifest formats, this new packet, and the
nonkill packet while its metadata was being corrected. The latter was checked
separately after correction. The raw observations and validator are retained.

These are same-host metadata checks. They neither rerun the suites nor establish
artifact origin, independent assurance or certification. Earlier failures and
mutation non-kills retain their original classifications.
