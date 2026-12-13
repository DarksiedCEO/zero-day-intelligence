# Held synthetic integration demonstration at `9fb1667`

- Source commit: `9fb1667137a2ef73ffdf37cd5f80d522c5d82c07`.
- Source tree: `7e43ca0fb30275af96a5a40f62eeda3901274a1d`.
- `packet.json` SHA-256: `8f931c490ff5b4166b30e2a74a997284dd07c0b9b0b881a75eeff6777c72188f`.
- Python 3.12 and 3.14 produced byte-identical packets; each passed the
  exact-source local verifier with the out-of-band digest.

The fixed sports and advertising cases now derive their local checksums from
exact closed synthetic source bytes. The raw bytes are reproducible from the
source fixture but are not retained as owner-issued evidence in this packet.
The result remains `NO_DISCOVERY`, `UNQUALIFIED_LABORATORY`, and `HELD`.
This is same-team builder evidence without independent custody or signing.

To reproduce, check out the source commit in a clean local environment, copy
`packet.json` to a fresh direct child of `artifacts/`, install its matching
noneditable wheel, and run `tools/verify_integrated_lab_packet.py --packet
<absolute-path> --sha256 <digest>`. The verifier intentionally rejects the
packet at another source commit.
