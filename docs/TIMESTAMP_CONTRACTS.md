# Timestamp representation and ordering

Timestamp syntax is not proof of source chronology. All controller clocks and imported timestamps remain trusted assertions until an approved source/owner and independent provenance exist.

`instant_microseconds` compares aware datetime values using exact integers and offsets. It supports DST folds and the complete aware datetime range without floating-point rounding or constructing a potentially overflowing UTC datetime.

Legacy mission cutoff, observation, principal-expiry and evaluation-case fields use `LosslessAwareDatetime`. They reject naive values and UTC offsets containing seconds or fractional seconds because the existing JSON serializer cannot represent those offsets exactly. Whole-minute offsets retain their original timezone representation, including extreme instants outside representable UTC. Explicit serialization round-trip regressions cover those extremes. A consumer with historical second-offset data may normalize to representable UTC before constructing these legacy models; unsupported inputs fail closed rather than silently changing their instant.

Forecast-book format 2 instead normalizes cutoff, forecast and nested resolution timestamps to UTC before serialization/hashing. This accepts second-offset timestamps when exact UTC is representable and makes equivalent instants share a canonical digest. UTC conversion overflow is rejected. Experimental format 1 is held after its lossy serialization defect; no automatic reinterpretation or migration occurs.

Authorization revalidates actual Principal/Mission field values at entry. Frozen Pydantic models expose unchecked copy/construct APIs, so Python type identity alone is insufficient. Malformed copies cause PolicyDenied; string capabilities do not become grants through enum equality. The discovery controller already performed its own boundary revalidation; this also hardens direct callers of the policy helper.

All future delayed evaluation phases must authorize with a fresh controller clock. Reusing a pre-cutoff authorization instant after waiting is not a trusted-time mechanism. No laboratory timestamp checks establish protected holdout ownership, actual market cutoff authenticity or production certification.
