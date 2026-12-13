# Held synthetic integration demonstration at `d360cc6`

- Source commit: `d360cc69377368806e51d4827d1945bbffb30f09`.
- Source tree: `5a0381f28a383470839d31835180d87e106690ac`.
- `packet.json` SHA-256: `1a0106f1e20429333dcd59d77fa834bf03bf50badb83826a005568d88e080876`.
- The local Python 3.12 and 3.14 producer commands returned exit 0 and wrote
  byte-identical packets. The verifier returned `VERIFIED_SAME_TEAM` on each
  packet with the out-of-band digest. A changed disposition was rejected with
  exit 2 even when its changed hash was supplied.

This retained packet is exact source-bound builder evidence, not a signed
attestation or independent verification. To reproduce, check out the source
commit above in a separate local environment, restore `packet.json` as a
fresh direct child of its `artifacts/` directory, and run
`tools/verify_integrated_lab_packet.py --packet <path> --sha256 <digest>`
from that clean checkout with its matching non-editable installed package.
The verifier intentionally rejects the packet at a later source commit.

The result remains synthetic `NO_DISCOVERY`, `UNQUALIFIED_LABORATORY`, and
`HELD`. It does not establish domain source custody, real predictive skill,
specialist activation, independent AEGIS assurance or Block 26 completion.
