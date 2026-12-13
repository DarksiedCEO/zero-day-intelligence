# Held synthetic integration packet at `748c120`

- Source commit: `748c120d1ede8c659e778d55da3f3f8c9cc6ebef`.
- Source tree: `c055d5741c66eaf62637cb47e85710ae59e282a2`.
- `packet.json` SHA-256: `e0a0e2c46d8162ad378089399274761433690b441e073232514a3b2490f24fbf`.
- Python 3.12 and 3.14 produced byte-identical packets and each passed the
  exact-source verifier using the digest above.

The packet uses fixed public synthetic sports and advertising source bytes.
It is a same-team mechanism check with `NO_DISCOVERY`,
`UNQUALIFIED_LABORATORY`, and `HELD`. It has no owner-issued domain mapping,
licensed data, independent custody, specialist qualification or certification.
To reproduce, check out the source commit, install its matching noneditable
wheel, copy `packet.json` to a fresh direct child of `artifacts/`, and run
`tools/verify_integrated_lab_packet.py --packet <absolute-path> --sha256
<digest>` from that clean checkout. The verifier refuses a different source
commit.
