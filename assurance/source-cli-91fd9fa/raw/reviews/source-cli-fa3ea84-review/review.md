# Source CLI and report sink follow-up review

The three original findings are addressed at `fa3ea84cdcec4c13438ada20067407726b708186`, tree `c276ed0a1593d1dde3f03a260947cc39aee087ba`. One additional finding concerns the on-disk terminal metadata itself.

## Original findings

I replayed the original reviewer’s script byte for byte against Git revision `5fb5c7f`. Changed and empty cycle files still permitted COMPLETED, a failing UTC observation after publication produced a FAILED terminal response despite the stored COMPLETED summary, and the raw worker validator accepted each changed claim or observation-ID list. The original pinned 18-case suite passed. [Original replay output](original-results.log)

At the fixed revision, ten operator controls used the real report sink and fake case, source and server owners. The healthy run retained exactly the accepted positive and negative records. Its recorded 92 bytes, two records and digest agreed with an independent read of the file. Empty data, same-size alteration, an absent file, and a same-byte replacement inode each returned exit 1 without publishing a summary. Changing the cycle file after the real heartbeat writer returned also prevented publication. A raised mandatory heartbeat write error prevented publication. Optional post-publication UTC, monotonic and stdout exceptions each retained exit 0 and the correct persisted evidence. A failed optional stdout produced no terminal line. [Operator controls](fixed-results.json)

The source CLI compares the full ordered, typed worker hypotheses with the persisted SYNTHESIZED checkpoint, including their statements and observation-ID tuples. The comparison occurs after canonical ledger history readback. The focused CLI and sink suite passed 39 cases, including independent changed-statement and changed-valid-source-subset controls and eight reported write, flush, fsync or close errors before publication. [Pinned test output](pytest.log) · [JUnit](tests.xml)

## Additional P2. A successful metadata write can still publish inconsistent bytes

At `tools/soak_laboratory.py:374`, the sink flushes and fsyncs the staged summary, writes the mandatory heartbeat, then rechecks the cycle file before exclusive publication. It does not reread the stored summary or heartbeat against the original serialized bytes. This is a different fault surface from an altered cycle file.

A disposable-directory control used a writer adapter that stored a single incorrect byte while returning the actual full write count. The real flush, fsync, close and rename followed. In the summary case the CLI returned 0 and the published COMPLETED summary said three cycles. Its own cycle-stream receipt and the actual file both contained two. The heartbeat digest disagreed with the published summary. In the heartbeat-only case the real summary and stream agreed, but the published heartbeat digest was incorrect and the CLI again returned 0. This is a simulated silent storage fault before publication. The probe found no evidence of faulty storage on an ordinary run. [Raw results](metadata-fault.json) · [Fault model](metadata-fault.py)

A bounded readback of the newly staged summary and mandatory heartbeat against the expected serialized bytes before publication would catch both cases. Keep the no-replacement commit and the existing final cycle verification. A local readback provides no guarantee about modifications after the last read or later power loss.

## Scope

The scripts extracted the exact Git subjects into temporary directories. They used public fixtures and real private temporary output files. The independent fault control changed the test writer only. Backend owners, worker execution, server lifecycle and source checks were recording substitutes. No PostgreSQL, IPC or certification activity occurred in this review. [Execution record](execution.json)
