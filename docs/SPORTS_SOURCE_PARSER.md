# Exact synthetic sports-case byte parser

`zero_day.sports.parse_synthetic_sports_case` validates one closed public
synthetic sports-case JSON byte string and returns a `SportsForecastCase` with
the SHA-256 of those exact bytes. It requires an exact integer format version,
the explicit synthetic marker, case ID, quote and event times, and a finite
baseline probability. Duplicate keys, outcome labels, extra fields, nonfinite
values, malformed text, and more than 16,384 source bytes are denied.

`sports_sample_from_sources` uses the same single-case parser and retains its
64-case and 1,048,576-total-byte bounds, ordering, and forecast chronology
checks. A change in whitespace or another source byte changes the source
digest even if the parsed case fields remain equal.

This extraction prepares an exact-byte parser for a future versioned evidence
owner format. It is a caller-supplied laboratory contract. It does **not**
create an owner-issued `ObservationRef`, authenticate timestamps or data
rights, join the durable source manifest, establish predictive skill, or lift
the `HELD` certification state. See
[domain source binding prerequisite](DOMAIN_SOURCE_BINDING_PLAN.md).
