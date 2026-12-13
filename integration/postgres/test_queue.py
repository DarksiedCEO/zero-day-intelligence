"""Real PostgreSQL tests: missing pg_config is a hard fixture error, never a skip."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from psycopg import sql

from zero_day.job_queue import MAX_RECOVERY_TARGETS, JobQueue, JobStatus, QueueConflict
from zero_day.postgres import ensure_lab_schema

NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def queue(pg_config):
    return JobQueue(pg_config, schema="genesis_queue_" + uuid4().hex)


def test_enqueue_idempotency_and_scope(queue):
    first = queue.enqueue("tenant", "mission", "job", {"value": 1}, 2)
    assert queue.enqueue("tenant", "mission", "job", {"value": 1}, 2) == first
    with pytest.raises(QueueConflict):
        queue.enqueue("tenant", "mission", "job", {"value": 2}, 2)
    with pytest.raises(QueueConflict):
        queue.enqueue("tenant", "mission", "job", {"value": 1}, 1)
    assert queue.claim("other", "mission", "worker", now=NOW) is None
    assert queue.claim("tenant", "other", "worker", now=NOW) is None
    lease = queue.claim("tenant", "mission", "worker", now=NOW)
    with pytest.raises(QueueConflict):
        queue.complete(replace(lease, job=replace(lease.job, tenant="other")), result={}, now=NOW)
    assert queue.complete(lease, result={"ok": True}, now=NOW).status == JobStatus.SUCCEEDED
    with pytest.raises(QueueConflict):
        queue.complete(lease, result={}, now=NOW)


@pytest.mark.parametrize(
    "drift",
    [
        "column", "many_columns", "type", "check", "extra_check", "many_checks", "primary",
        "default", "index", "trigger", "rls", "acl", "column_acl",
    ],
)
def test_reopen_rejects_counterfeit_queue_table_without_repair(queue, drift):
    original = queue.enqueue("tenant", "mission", "sentinel", {"value": 1})
    with queue._db() as db:
        if drift == "column":
            db.execute(sql.SQL("ALTER TABLE {} ADD COLUMN bypass TEXT").format(queue.table))
        elif drift == "many_columns":
            for i in range(30):
                db.execute(
                    sql.SQL("ALTER TABLE {} ADD COLUMN {} TEXT").format(
                        queue.table, sql.Identifier(f"extra_{i}")
                    )
                )
        elif drift == "type":
            db.execute(
                sql.SQL("ALTER TABLE {} ALTER COLUMN payload TYPE VARCHAR(100)").format(
                    queue.table
                )
            )
        elif drift == "check":
            name = db.execute(
                "SELECT conname FROM pg_constraint WHERE conrelid=to_regclass(%s) "
                "AND contype='c' AND conkey=%s::smallint[]",
                (queue.schema + ".jobs", [5]),
            ).fetchone()
            assert name is not None
            db.execute(
                sql.SQL("ALTER TABLE {} DROP CONSTRAINT {}").format(
                    queue.table, sql.Identifier(name[0])
                )
            )
        elif drift == "many_checks":
            for i in range(30):
                db.execute(
                    sql.SQL("ALTER TABLE {} ADD CONSTRAINT {} CHECK (tenant IS NOT NULL)").format(
                        queue.table, sql.Identifier(f"extra_check_{i}")
                    )
                )
        elif drift == "extra_check":
            db.execute(
                sql.SQL("ALTER TABLE {} ADD CONSTRAINT extra_check CHECK (length(tenant)>0)")
                .format(queue.table)
            )
        elif drift == "primary":
            name = db.execute(
                "SELECT conname FROM pg_constraint WHERE conrelid=to_regclass(%s) "
                "AND contype='p'",
                (queue.schema + ".jobs",),
            ).fetchone()
            assert name is not None
            db.execute(
                sql.SQL("ALTER TABLE {} DROP CONSTRAINT {}").format(
                    queue.table, sql.Identifier(name[0])
                )
            )
        elif drift == "default":
            db.execute(
                sql.SQL("ALTER TABLE {} ALTER COLUMN attempts DROP DEFAULT").format(queue.table)
            )
        elif drift == "index":
            db.execute(
                sql.SQL("CREATE INDEX {} ON {} (job_id)").format(
                    sql.Identifier("extra_" + uuid4().hex), queue.table
                )
            )
        elif drift == "trigger":
            db.execute(
                sql.SQL(
                    "CREATE TRIGGER extra BEFORE UPDATE ON {} FOR EACH ROW "
                    "EXECUTE FUNCTION pg_catalog.suppress_redundant_updates_trigger()"
                ).format(queue.table)
            )
        elif drift == "rls":
            db.execute(sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY").format(queue.table))
        elif drift == "column_acl":
            db.execute(sql.SQL("GRANT SELECT (payload) ON {} TO PUBLIC").format(queue.table))
        else:
            db.execute(sql.SQL("GRANT SELECT ON {} TO PUBLIC").format(queue.table))
    with pytest.raises(QueueConflict, match="unexpected queue"):
        JobQueue(queue.config, schema=queue.schema)
    with queue._db() as db:
        stored = db.execute(
            sql.SQL("SELECT tenant,mission,job_id,payload FROM {} WHERE job_id=%s").format(
                queue.table
            ),
            ("sentinel",),
        ).fetchone()
    assert stored == (original.tenant, original.mission, original.job_id, original.payload_json)


def test_reopen_rejects_large_replacement_check_without_rendering_all_metadata(queue):
    original = queue.enqueue("tenant", "mission", "sentinel", {"value": 1})
    text = "".join(hashlib.sha256(str(i).encode()).hexdigest() for i in range(400))
    with queue._db() as db:
        name = db.execute(
            "SELECT conname FROM pg_constraint WHERE conrelid=to_regclass(%s) "
            "AND contype='c' AND conkey=%s::smallint[]",
            (queue.schema + ".jobs", [5]),
        ).fetchone()
        assert name is not None
        db.execute(
            sql.SQL("ALTER TABLE {} DROP CONSTRAINT {}").format(
                queue.table, sql.Identifier(name[0])
            )
        )
        db.execute(
            sql.SQL("ALTER TABLE {} ADD CONSTRAINT large_check "
                    "CHECK(max_attempts BETWEEN 1 AND 3 AND length({})>0)")
            .format(queue.table, sql.Literal(text))
        )
        size = db.execute(
            "SELECT pg_column_size(conbin) FROM pg_constraint "
            "WHERE conrelid=to_regclass(%s) AND conname='large_check'",
            (queue.schema + ".jobs",),
        ).fetchone()
        assert size is not None and size[0] > 8192
    with pytest.raises(QueueConflict, match="unexpected queue table shape"):
        JobQueue(queue.config, schema=queue.schema)
    assert queue.inspect("tenant", "mission", "sentinel") == original


def test_reopen_rejects_preexisting_view_without_modifying_it(pg_config):
    schema = "genesis_queue_" + uuid4().hex
    ensure_lab_schema(pg_config, schema)
    with pg_config.connect() as db:
        db.execute(
            sql.SQL("CREATE VIEW {} AS SELECT 'decoy'::text AS tenant").format(
                sql.Identifier(schema, "jobs")
            )
        )
    with pytest.raises(QueueConflict, match="unexpected queue relation"):
        JobQueue(pg_config, schema=schema)
    with pg_config.connect() as db:
        row = db.execute("SELECT relkind FROM pg_class WHERE oid=to_regclass(%s)",
                         (schema + ".jobs",)).fetchone()
    assert row == ("v",)


def test_inspect_is_nonmutating_bounded_snapshot(queue):
    assert queue.inspect("tenant", "mission", "missing") is None
    queued = queue.enqueue("tenant", "mission", "job", {"value": 1})
    assert queue.inspect("tenant", "mission", "job") == queued
    assert queue.inspect("other", "mission", "job") is None
    lease = queue.claim("tenant", "mission", "worker", now=NOW, job_id="job")
    assert lease is not None
    running = queue.inspect("tenant", "mission", "job")
    assert running == lease.job and running.attempts == 1
    succeeded = queue.complete(lease, result={"ok": True}, now=NOW)
    assert queue.inspect("tenant", "mission", "job") == succeeded
    assert queue.inspect("tenant", "mission", "job") == succeeded


@pytest.mark.parametrize("column", ["worker_id", "error_code"])
def test_inspect_rejects_oversized_stored_metadata_before_return(queue, column):
    queue.enqueue("tenant", "mission", "job", {})
    with queue._db() as db:
        if column == "worker_id":
            db.execute(
                sql.SQL(
                    "UPDATE {} SET status='RUNNING',attempts=1,worker_id=%s,token=%s,"
                    "expires_at=%s WHERE tenant=%s AND mission=%s AND job_id=%s"
                ).format(queue.table),
                ("w" * 100_000, "a" * 64, NOW + timedelta(seconds=30),
                 "tenant", "mission", "job"),
            )
        else:
            db.execute(
                sql.SQL(
                    "UPDATE {} SET status='FAILED',attempts=1,error_code=%s "
                    "WHERE tenant=%s AND mission=%s AND job_id=%s"
                ).format(queue.table),
                ("e" * 100_000, "tenant", "mission", "job"),
            )
    with pytest.raises(QueueConflict, match="stored queue state is unavailable"):
        queue.inspect("tenant", "mission", "job")


@pytest.mark.parametrize(
    "status,attempts,error_code",
    [("QUEUED", 1, None), ("HELD", 0, None), ("QUEUED", 0, "bad")],
)
def test_inspect_rejects_inconsistent_stored_status(queue, status, attempts, error_code):
    queue.enqueue("tenant", "mission", "job", {})
    with queue._db() as db:
        db.execute(
            sql.SQL(
                "UPDATE {} SET status=%s,attempts=%s,error_code=%s "
                "WHERE tenant=%s AND mission=%s AND job_id=%s"
            ).format(queue.table),
            (status, attempts, error_code, "tenant", "mission", "job"),
        )
    with pytest.raises(QueueConflict, match="stored queue state is unavailable"):
        queue.inspect("tenant", "mission", "job")


def test_concurrent_claims_charge_once(queue):
    for i in range(10):
        queue.enqueue("tenant", "mission", f"job{i}", {"i": i})

    def claim(i):
        return queue.claim("tenant", "mission", f"worker{i}", now=NOW)

    with ThreadPoolExecutor(max_workers=8) as pool:
        leases = list(pool.map(claim, range(20)))
    claimed = [lease for lease in leases if lease is not None]
    assert len(claimed) == 10
    assert len({lease.job.job_id for lease in claimed}) == 10
    assert len({lease.token for lease in claimed}) == 10
    assert all(lease.attempt == lease.job.attempts == 1 for lease in claimed)
    assert queue.claim("tenant", "mission", "worker", now=NOW) is None


def test_filtered_claim_does_not_charge_another_queued_job(queue):
    queue.enqueue("tenant", "mission", "aaa-unrelated", {"kind": "other"})
    queue.enqueue("tenant", "mission", "source-completion", {"kind": "completion"})
    assert queue.claim(
        "tenant", "mission", "worker", now=NOW, job_id="missing"
    ) is None
    unrelated = queue.enqueue("tenant", "mission", "aaa-unrelated", {"kind": "other"})
    assert unrelated.status is JobStatus.QUEUED and unrelated.attempts == 0
    lease = queue.claim(
        "tenant", "mission", "worker", now=NOW, job_id="source-completion"
    )
    assert lease is not None and lease.job.job_id == "source-completion"
    unrelated = queue.enqueue("tenant", "mission", "aaa-unrelated", {"kind": "other"})
    assert unrelated.status is JobStatus.QUEUED and unrelated.attempts == 0
    assert queue.complete(lease, result={"ok": True}, now=NOW).status is JobStatus.SUCCEEDED


def test_expired_is_held_then_explicit_retry_and_stale_ack_rejected(queue, monkeypatch):
    queue.enqueue("tenant", "mission", "job", {}, 2)
    old = queue.claim("tenant", "mission", "worker", now=NOW, lease_seconds=1)
    expired = NOW + timedelta(seconds=1)
    with pytest.raises(QueueConflict):
        queue.complete(old, result={}, now=expired)
    original_confirmation = queue._confirm_recovery
    observed_recoveries = []

    def confirm_actual_recovery_state(db, tenant, mission):
        rows = db.execute(
            sql.SQL(
                "SELECT target.job_id,current.status,current.token,current.worker_id,"
                "current.expires_at,current.payload,current.max_attempts,current.attempts,"
                "current.result,current.error_code FROM pg_temp.genesis_recovery_targets AS target "
                "LEFT JOIN {} AS current ON current.tenant=%s AND current.mission=%s "
                "AND current.job_id=target.job_id ORDER BY target.job_id"
            ).format(queue.table),
            (tenant, mission),
        ).fetchall()
        if rows:
            # Inspect real transaction-visible rows before the retained fallback guard.
            assert rows == [
                (old.job.job_id, "HELD", None, None, None, old.job.payload_json,
                 old.job.max_attempts, old.attempt, old.job.result_json, old.job.error_code)
            ], "expired jobs must become HELD without transient automatic redelivery"
            observed_recoveries.append(rows)
        original_confirmation(db, tenant, mission)

    monkeypatch.setattr(queue, "_confirm_recovery", confirm_actual_recovery_state)
    assert queue.claim("tenant", "mission", "worker", now=expired) is None
    assert observed_recoveries
    held = queue.enqueue("tenant", "mission", "job", {}, 2)
    assert held.status == JobStatus.HELD
    assert held.attempts == 1
    assert queue.retry("tenant", "mission", "job").status == JobStatus.QUEUED
    new = queue.claim("tenant", "mission", "worker", now=expired)
    assert new.attempt == 2 and new.token != old.token
    with pytest.raises(QueueConflict):
        queue.fail(old, error_code="stale", now=expired)
    assert queue.fail(new, error_code="test_failure", now=expired).status == JobStatus.FAILED
    with pytest.raises(QueueConflict):
        queue.retry("tenant", "mission", "job")


def test_explicit_recover_scope_and_no_automatic_retry(queue):
    queue.enqueue("tenant", "mission", "job", {}, 1)
    lease = queue.claim("tenant", "mission", "worker", now=NOW)
    later = NOW + timedelta(seconds=31)
    assert queue.recover("other", "mission", now=later) == 0
    assert queue.recover("tenant", "mission", now=later) == 1
    assert queue.recover("tenant", "mission", now=later) == 0
    assert queue.claim("tenant", "mission", "worker", now=later) is None
    with pytest.raises(QueueConflict):
        queue.retry("tenant", "mission", "job")
    with pytest.raises(QueueConflict):
        queue.complete(lease, result={}, now=later)


def test_invalid_input_before_database_changes(queue):
    for payload in ({"x": float("nan")}, {"x": "a" * 65536}):
        with pytest.raises(ValueError):
            queue.enqueue("tenant", "mission", "job", payload)
    for cap in (0, 4, True):
        with pytest.raises(ValueError):
            queue.enqueue("tenant", "mission", "job", {}, cap)
    for ttl in (0, 121, True):
        with pytest.raises(ValueError):
            queue.claim("tenant", "mission", "worker", now=NOW, lease_seconds=ttl)
    with pytest.raises(ValueError):
        queue.claim("tenant", "mission", "worker", now=datetime.max.replace(tzinfo=UTC))
    assert queue.claim("tenant", "mission", "worker", now=NOW) is None


def test_concurrent_duplicate_enqueue_and_ack_identity(queue):
    def enqueue(_):
        return queue.enqueue("tenant", "mission", "same", {"fixed": "input"}, 3)

    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = list(pool.map(enqueue, range(16)))
    assert all(job == jobs[0] for job in jobs)
    lease = queue.claim("tenant", "mission", "worker", now=NOW)
    for wrong in (replace(lease, worker_id="other"), replace(lease, token="wrong")):  # noqa: S106
        with pytest.raises(QueueConflict):
            queue.complete(wrong, result={}, now=NOW)
    failed = queue.fail(lease, error_code="controlled_failure", now=NOW)
    assert failed.payload == {"fixed": "input"}
    retried = queue.retry("tenant", "mission", "same")
    assert retried.payload_json == failed.payload_json
    assert retried.attempts == 1
    second = queue.claim("tenant", "mission", "worker", now=NOW)
    success = queue.complete(second, result={"answer": 42}, now=NOW)
    assert success.status == JobStatus.SUCCEEDED and success.attempts == 2
    with pytest.raises(QueueConflict):
        queue.retry("tenant", "mission", "same")


def test_oversized_stored_payload_is_masked_before_claim_or_ack(queue):
    queue.enqueue("tenant", "mission", "queued", {}, 2)
    oversized = '{"x":"' + "x" * 65536 + '"}'
    with queue._db() as db:
        db.execute(
            sql.SQL("UPDATE {} SET payload=%s WHERE tenant=%s AND mission=%s AND job_id=%s")
            .format(queue.table),
            (oversized, "tenant", "mission", "queued"),
        )
        row = queue._row(db, "tenant", "mission", "queued")
        assert row[3] == "", "oversized body must not be transferred to Python"
    with pytest.raises(QueueConflict, match="stored queue state is unavailable"):
        queue.claim("tenant", "mission", "worker", now=NOW)

    queue.enqueue("tenant", "othermission", "running", {}, 1)
    lease = queue.claim("tenant", "othermission", "worker", now=NOW)
    with queue._db() as db:
        db.execute(
            sql.SQL("UPDATE {} SET payload=%s WHERE tenant=%s AND mission=%s AND job_id=%s")
            .format(queue.table),
            (oversized, "tenant", "othermission", "running"),
        )
    with pytest.raises(QueueConflict):
        queue.complete(lease, result={"ok": True}, now=NOW)


def test_oversized_stored_result_is_masked_before_retry(queue):
    queue.enqueue("tenant", "mission", "failed", {}, 2)
    lease = queue.claim("tenant", "mission", "worker", now=NOW)
    queue.fail(lease, error_code="expected_failure", now=NOW)
    oversized = '{"x":"' + "x" * 65536 + '"}'
    with queue._db() as db:
        db.execute(
            sql.SQL("UPDATE {} SET result=%s WHERE tenant=%s AND mission=%s AND job_id=%s")
            .format(queue.table),
            (oversized, "tenant", "mission", "failed"),
        )
        row = queue._row(db, "tenant", "mission", "failed")
        assert row[7] == "", "oversized result must not be transferred to Python"
    with pytest.raises(QueueConflict, match="stored queue state is unavailable"):
        queue.retry("tenant", "mission", "failed")


@pytest.mark.parametrize("column", ["payload", "result"])
def test_recovery_rejects_oversized_stored_body_before_update(queue, column):
    queue.enqueue("tenant", "mission", "damaged", {}, 1)
    lease = queue.claim("tenant", "mission", "worker", now=NOW, lease_seconds=1)
    assert lease is not None
    oversized = '{"x":"' + "x" * 65536 + '"}'
    with queue._db() as db:
        db.execute(
            sql.SQL("UPDATE {} SET {}=%s WHERE tenant=%s AND mission=%s AND job_id=%s")
            .format(queue.table, sql.Identifier(column)),
            (oversized, "tenant", "mission", "damaged"),
        )
    expired = NOW + timedelta(seconds=1)
    with queue._db() as db:
        with pytest.raises(QueueConflict, match="recovery target set is unavailable"):
            queue._recover(db, "tenant", "mission", expired)
        stored_payload, stored_result, size_ok = db.execute(
            "SELECT payload,result,target_shape_ok FROM pg_temp.genesis_recovery_targets"
        ).fetchone()
        assert size_ok is False
        assert (stored_payload if column == "payload" else stored_result) == "", (
            "oversized text must be masked before TEMP materialization"
        )
    with queue._db() as db:
        assert db.execute(
            sql.SQL("SELECT status,token,worker_id FROM {} WHERE tenant=%s AND mission=%s")
            .format(queue.table),
            ("tenant", "mission"),
        ).fetchone() == ("RUNNING", lease.token, "worker")
    queue.enqueue("tenant", "healthy", "normal", {}, 1)
    queue.claim("tenant", "healthy", "worker", now=NOW, lease_seconds=1)
    assert queue.recover("tenant", "healthy", now=expired) == 1


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("job_id", "x" * 65),
        ("error_code", "x" * 65536),
        ("job_id", "!"),
        ("error_code", "!"),
    ],
)
def test_recovery_rejects_invalid_stored_identifiers_before_update(queue, column, value):
    queue.enqueue("tenant", "mission", "damaged", {}, 1)
    lease = queue.claim("tenant", "mission", "worker", now=NOW, lease_seconds=1)
    assert lease is not None
    with queue._db() as db:
        db.execute(
            sql.SQL("UPDATE {} SET {}=%s WHERE tenant=%s AND mission=%s AND job_id=%s")
            .format(queue.table, sql.Identifier(column)),
            (value, "tenant", "mission", "damaged"),
        )
    with queue._db() as db:
        with pytest.raises(QueueConflict, match="recovery target set is unavailable"):
            queue._recover(db, "tenant", "mission", NOW + timedelta(seconds=1))
        stored_id, stored_error, shape_ok = db.execute(
            "SELECT job_id,error_code,target_shape_ok FROM pg_temp.genesis_recovery_targets"
        ).fetchone()
        expected = value if len(value) <= 64 else ""
        assert (stored_id if column == "job_id" else stored_error) == expected
        assert shape_ok is (len(value) <= 64)
    with queue._db() as db:
        assert db.execute(
            sql.SQL("SELECT status,token,worker_id FROM {} WHERE tenant=%s AND mission=%s")
            .format(queue.table),
            ("tenant", "mission"),
        ).fetchone() == ("RUNNING", lease.token, "worker")


def test_recovery_target_count_is_bounded_and_atomic(queue):
    expired = NOW + timedelta(seconds=1)
    with queue._db() as db:
        db.execute(
            sql.SQL(
                "INSERT INTO {} (tenant,mission,job_id,payload,max_attempts,attempts,"
                "status,worker_id,token,expires_at) "
                "SELECT %s,%s,'job-'||n,'{{}}',1,1,'RUNNING','worker','token',%s "
                "FROM generate_series(0,%s) AS n"
            ).format(queue.table),
            ("tenant", "bulk", NOW, MAX_RECOVERY_TARGETS),
        )
    with pytest.raises(QueueConflict, match="recovery target set is unavailable"):
        queue.recover("tenant", "bulk", now=expired)
    with queue._db() as db:
        assert db.execute(
            sql.SQL("SELECT count(*) FROM {} WHERE tenant=%s AND mission=%s "
                    "AND status='RUNNING'").format(queue.table),
            ("tenant", "bulk"),
        ).fetchone() == (MAX_RECOVERY_TARGETS + 1,)
        db.execute(
            sql.SQL("DELETE FROM {} WHERE tenant=%s AND mission=%s AND job_id=%s")
            .format(queue.table),
            ("tenant", "bulk", f"job-{MAX_RECOVERY_TARGETS}"),
        )
    assert queue.recover("tenant", "bulk", now=expired) == MAX_RECOVERY_TARGETS
    with queue._db() as db:
        assert db.execute(
            sql.SQL("SELECT count(*) FROM {} WHERE tenant=%s AND mission=%s "
                    "AND status='HELD'").format(queue.table),
            ("tenant", "bulk"),
        ).fetchone() == (MAX_RECOVERY_TARGETS,)
