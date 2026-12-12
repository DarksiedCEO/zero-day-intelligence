# Composed offline dispatch workflow

The owned PostgreSQL integration test in
`integration/postgres/test_dispatch_workflow.py` queues one public synthetic
preparation request, confirms a durable three-event FROZEN checkpoint, then
supplies resolved synthetic outcomes from outside the queue. It queues a
separate completion job and confirms a seven-event `NO_DISCOVERY` terminal
history before queue acknowledgement. Both jobs have one attempt and finish
`SUCCEEDED`; neither can be retried. The completion payload and result contain
no outcome labels or case IDs. The fixed test binding key is a fixture only.

This composes the two trusted dispatchers over one owned laboratory schema.
It exercises neither live provider access nor real licensed data. The outcome
source is a synthetic test fixture, not independently held evaluation data.
Queue success and the local durable history do not establish predictive
skill, independent AEGIS review, or production certification.
