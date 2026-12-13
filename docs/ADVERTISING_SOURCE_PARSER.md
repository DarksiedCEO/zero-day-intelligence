# Public synthetic advertising source parser

`parse_synthetic_ad_case(raw)` accepts one bounded, closed JSON byte string
containing `format_version: 1`, `synthetic: true`, `case_id`, `exposure_at`,
and `baseline_probability`. It rejects duplicate keys, nonfinite values,
extra fields (including outcome labels), malformed timestamps, and sources
larger than 16 KiB. The resulting `SyntheticAdCase.source_sha256` hashes the
**exact input bytes**, including whitespace. It can be used as a local fixture
checksum when constructing a held `SyntheticAdSample`.

The parser does not establish source ownership, collection time, data rights,
randomized exposure, or causal lift. It does not create an owner-issued
`ObservationRef` or admit a domain mission to the durable evidence gate.
Production source binding needs a versioned owner operation and replayable
domain-aware admission decision as described in
[DOMAIN_SOURCE_BINDING_PLAN.md](DOMAIN_SOURCE_BINDING_PLAN.md).
