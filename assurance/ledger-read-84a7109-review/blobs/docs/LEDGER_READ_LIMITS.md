# Ledger history read limits

The SQLite and PostgreSQL laboratory ledgers validate the mission header, event metadata and pending reservation in the same transaction before they fetch event payloads. Registration, recovery, capacity checks, append readback and public history reads share this path.

| Stored field | Check before payload transfer |
| --- | --- |
| Mission header | One four-field row. The definition and head are 64 lowercase hexadecimal characters. The budget is an integer from 1 through 32. The head sequence is an integer from zero through the budget. An empty mission has the zero hash. |
| Events | Read at most the head sequence plus one metadata rows. Require exactly the declared count, contiguous integer sequences starting at one, unique valid event IDs, valid stage transitions, linked predecessor hashes and a final digest matching the header. |
| Payload size | Each stored payload must be text occupying 1 through 1,048,576 bytes in its canonical representation. The event count and this per-event limit bound a history read to 32 MiB of payload. |
| Pending execution | Read at most two bounded metadata rows. Allow one reservation with a valid unused ID, a valid next work stage and a slot in the mission budget. |

The database returns fixed-size numeric metadata and checks the length of text fields before returning their values. The second event query returns a body only when its byte length still matches the checked size for that sequence. The reader compares the row count, metadata and actual bytes with the first query, then checks canonical JSON and recomputes every event digest. Invalid history, including undecodable SQLite text and excessively nested stored JSON, raises `LedgerCorruption`.

SQLite uses its transaction write lock and measures physical text bytes, accounting for its supported UTF-16 file encodings when reading canonical ASCII. PostgreSQL uses its existing mission advisory and row locks and measures stored text with `octet_length`. These limits bound rows and body bytes returned to the application. The database may still inspect stored values and indexes while executing the queries.

The change uses the existing schema, canonical JSON, chain digest and write limits. Existing valid histories reopen without migration. The hash chain detects inconsistent stored data. A writer with sufficient privileges can rewrite the entire chain and its head.
