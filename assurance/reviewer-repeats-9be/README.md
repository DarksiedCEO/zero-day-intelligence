# Public reviewer transport repetition at `9be0412`

Ten sequential, source-bound deterministic transport canaries ran at commit
`9be0412add12fbad93482b60c9f030080d0890fd`, tree
`6e7d32509d477a6284ceea9da1a1ca1590e0b831`: five on Python 3.12 and
five on 3.14, alternating the two registered public synthetic fixtures.
All ten exited 0 and published an operator record. Each recorded nine passing
native startup checks, eight passing task-scope checks, one worker task, zero
model calls, and `reviewer_activation: UNVERIFIED`.

The prior input-directory mode drift did not recur in this bounded series.
Its cause remains unresolved. These are deterministic transport checks, not
AEGIS specialist activation or independent reviewer qualification.

`raw.zip` holds the 30 reservation, receipt and operator records. The manifest
binds their bytes. Recheck with:

```sh
python3 assurance/reviewer-repeats-9be/verify.py
python3 assurance/reviewer-repeats-9be/negative.py
```

Certification remains **HELD**.
