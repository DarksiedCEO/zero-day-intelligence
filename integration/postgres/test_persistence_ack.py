"""Actual newly owned PostgreSQL trigger faults; no preexisting database access."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from psycopg import sql

from zero_day.evidence import EvidenceAuthority, EvidenceDenied
from zero_day.job_queue import JobQueue, JobStatus, QueueConflict
from zero_day.ledger import LedgerConflict, LedgerCorruption, Stage
from zero_day.postgres import PostgresLedger, PostgresUnavailable
from zero_day.postgres_evidence import PostgresEvidenceLedger

NOW = datetime(2026, 1, 1, tzinfo=UTC)
LEDGER_DENIED = (LedgerConflict, LedgerCorruption, PostgresUnavailable)
QUEUE_DENIED = (QueueConflict, PostgresUnavailable)


@contextmanager
def trigger(config, schema, table, operation, *, deletion=False, deferred=False):
    assert operation in {"INSERT", "UPDATE", "DELETE"}
    identifier = sql.Identifier(schema, table)
    function = sql.Identifier(schema, "ack_fault")
    predicate = (
        sql.SQL("tenant=NEW.tenant")
        if table.startswith("evidence_")
        else sql.SQL("tenant=NEW.tenant AND mission=NEW.mission")
    )
    body = (
        sql.SQL("DELETE FROM {} WHERE {}; RETURN NEW;").format(identifier, predicate)
        if deletion
        else sql.SQL("RETURN NULL;")
    )
    with config.connect() as db:
        db.execute(
            sql.SQL(
                "CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN {} END $$"
            ).format(function, body)
        )
        if deferred:
            statement = sql.SQL(
                "CREATE CONSTRAINT TRIGGER ack_fault AFTER {} ON {} "
                "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION {}()"
            )
        else:
            statement = sql.SQL(
                "CREATE TRIGGER ack_fault {} {} ON {} FOR EACH ROW EXECUTE FUNCTION {}()"
            )
        if deferred:
            db.execute(statement.format(sql.SQL(operation), identifier, function))
        else:
            db.execute(
                statement.format(
                    sql.SQL("AFTER" if deletion else "BEFORE"),
                    sql.SQL(operation),
                    identifier,
                    function,
                )
            )
    try:
        yield
    finally:
        with config.connect() as db:
            db.execute(sql.SQL("DROP TRIGGER ack_fault ON {}").format(identifier))
            db.execute(sql.SQL("DROP FUNCTION {}()").format(function))


def ledger_for(config):
    return PostgresLedger(config, schema="genesis_" + uuid4().hex)


def start(ledger):
    ledger.register("t", "m", "a" * 64, max_steps=8)
    ledger.append("t", "m", "start", Stage.STARTED, {})


def test_pg_suppressed_registration_is_not_acknowledged(pg_config):
    ledger = ledger_for(pg_config)
    with trigger(pg_config, ledger.schema, "missions", "INSERT"):
        with pytest.raises(LEDGER_DENIED):
            ledger.register("t", "m", "a" * 64, max_steps=8)
    ledger.register("t", "m", "a" * 64, max_steps=8)
    assert ledger.history("t", "m") == []


def test_pg_suppressed_reservation_is_not_acknowledged(pg_config):
    ledger = ledger_for(pg_config)
    start(ledger)
    before = ledger.history("t", "m")
    with trigger(pg_config, ledger.schema, "pending", "INSERT"):
        with pytest.raises(LEDGER_DENIED):
            ledger.reserve_execution("t", "m", "scout", Stage.SCOUTED)
    assert ledger.history("t", "m") == before and not ledger.has_pending("t", "m")
    ledger.reserve_execution("t", "m", "scout", Stage.SCOUTED)
    assert ledger.has_pending("t", "m")


def test_pg_deferred_reservation_loss_is_not_acknowledged(pg_config):
    ledger = ledger_for(pg_config)
    start(ledger)
    before = ledger.history("t", "m")
    with trigger(pg_config, ledger.schema, "pending", "INSERT", deletion=True, deferred=True):
        with pytest.raises(LEDGER_DENIED):
            ledger.reserve_execution("t", "m", "scout", Stage.SCOUTED)
    assert ledger.history("t", "m") == before and not ledger.has_pending("t", "m")
    ledger.reserve_execution("t", "m", "scout", Stage.SCOUTED)
    assert ledger.has_pending("t", "m")


def test_pg_suppressed_event_insert_rolls_back_header(pg_config):
    ledger = ledger_for(pg_config)
    start(ledger)
    before = ledger.history("t", "m")
    with trigger(pg_config, ledger.schema, "events", "INSERT"):
        with pytest.raises(LEDGER_DENIED):
            ledger.append("t", "m", "scout", Stage.SCOUTED, {})
    assert ledger.history("t", "m") == before
    assert ledger.append("t", "m", "scout", Stage.SCOUTED, {}).stage is Stage.SCOUTED


def test_pg_suppressed_pending_delete_does_not_finalize(pg_config):
    ledger = ledger_for(pg_config)
    start(ledger)
    ledger.reserve_execution("t", "m", "scout", Stage.SCOUTED)
    before = ledger.history("t", "m")
    with trigger(pg_config, ledger.schema, "pending", "DELETE"):
        with pytest.raises(LEDGER_DENIED):
            ledger.finalize_pending_failure("t", "m", "synthetic")
    assert ledger.history("t", "m") == before and ledger.has_pending("t", "m")
    assert ledger.finalize_pending_failure("t", "m", "synthetic").stage is Stage.FAILED


@pytest.mark.parametrize("table", ["evidence_journal", "evidence_heads"])
def test_pg_suppressed_evidence_write_does_not_acknowledge_record(pg_config, table):
    authority = EvidenceAuthority()
    ledger = PostgresEvidenceLedger(pg_config, schema="genesis_" + uuid4().hex, authority=authority)
    with trigger(pg_config, ledger.schema, table, "INSERT"):
        with pytest.raises((EvidenceDenied, PostgresUnavailable)):
            ledger.add_raw("record", "t", b"synthetic", authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.get("record", "t")
    assert ledger.add_raw("record", "t", b"synthetic", authority=authority).version == 1


@pytest.mark.parametrize("table", ["evidence_journal", "evidence_heads"])
def test_pg_deferred_evidence_loss_is_not_acknowledged(pg_config, table):
    authority = EvidenceAuthority()
    ledger = PostgresEvidenceLedger(pg_config, schema="genesis_" + uuid4().hex, authority=authority)
    with trigger(pg_config, ledger.schema, table, "INSERT", deletion=True, deferred=True):
        with pytest.raises((EvidenceDenied, PostgresUnavailable)):
            ledger.add_raw("record", "t", b"synthetic", authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.get("record", "t")
    assert ledger.add_raw("record", "t", b"synthetic", authority=authority).version == 1


def queue_for(config):
    schema = "genesis_" + uuid4().hex
    queue = JobQueue(config, schema=schema)
    queue._ack_test_schema = schema
    return queue


def queue_rows(queue):
    with queue.config.connect() as db:
        return db.execute(
            sql.SQL(
                "SELECT tenant,mission,job_id,payload,max_attempts,attempts,"
                "status,result,error_code,worker_id,token,expires_at FROM {} "
                "ORDER BY tenant,mission,job_id"
            ).format(queue.table)
        ).fetchall()


def queue_schema(queue):
    return queue._ack_test_schema


def test_pg_suppressed_enqueue_has_typed_failure(pg_config):
    queue = queue_for(pg_config)
    with trigger(pg_config, queue_schema(queue), "jobs", "INSERT"):
        with pytest.raises(QUEUE_DENIED):
            queue.enqueue("t", "m", "job", {}, 2)
    assert queue_rows(queue) == []
    assert queue.enqueue("t", "m", "job", {}, 2).status is JobStatus.QUEUED


@pytest.mark.parametrize("deferred", [False, True])
def test_pg_deleted_claim_cannot_return_execution_lease(pg_config, deferred):
    queue = queue_for(pg_config)
    queue.enqueue("t", "m", "job", {}, 2)
    before = queue_rows(queue)
    with trigger(
        pg_config, queue_schema(queue), "jobs", "UPDATE", deletion=True, deferred=deferred
    ):
        with pytest.raises(QUEUE_DENIED):
            queue.claim("t", "m", "worker", now=NOW)
    assert queue_rows(queue) == before
    assert queue.claim("t", "m", "worker", now=NOW).attempt == 1


def test_pg_deleted_completion_does_not_acknowledge_success(pg_config):
    queue = queue_for(pg_config)
    queue.enqueue("t", "m", "job", {}, 2)
    lease = queue.claim("t", "m", "worker", now=NOW)
    before = queue_rows(queue)
    with trigger(pg_config, queue_schema(queue), "jobs", "UPDATE", deletion=True):
        with pytest.raises(QUEUE_DENIED):
            queue.complete(lease, result={"synthetic": True}, now=NOW)
    assert queue_rows(queue) == before
    assert queue.complete(lease, result={}, now=NOW).status is JobStatus.SUCCEEDED


def test_pg_deleted_retry_does_not_acknowledge_queued_state(pg_config):
    queue = queue_for(pg_config)
    queue.enqueue("t", "m", "job", {}, 2)
    lease = queue.claim("t", "m", "worker", now=NOW)
    queue.fail(lease, error_code="synthetic", now=NOW)
    before = queue_rows(queue)
    with trigger(pg_config, queue_schema(queue), "jobs", "UPDATE", deletion=True):
        with pytest.raises(QUEUE_DENIED):
            queue.retry("t", "m", "job")
    assert queue_rows(queue) == before
    assert queue.retry("t", "m", "job").status is JobStatus.QUEUED


def test_pg_suppressed_recovery_does_not_report_empty_expired_work(pg_config):
    queue = queue_for(pg_config)
    queue.enqueue("t", "m", "job", {}, 2)
    queue.claim("t", "m", "worker", now=NOW, lease_seconds=1)
    before = queue_rows(queue)
    with trigger(pg_config, queue_schema(queue), "jobs", "UPDATE"):
        with pytest.raises(QUEUE_DENIED):
            queue.recover("t", "m", now=NOW + timedelta(seconds=2))
    assert queue_rows(queue) == before
    assert queue.recover("t", "m", now=NOW + timedelta(seconds=2)) == 1


def test_pg_append_cannot_acknowledge_trigger_widened_budget(pg_config):
    ledger = ledger_for(pg_config)
    start(ledger)
    before = ledger.history("t", "m")
    function = sql.Identifier(ledger.schema, "widen_budget")
    table = sql.Identifier(ledger.schema, "missions")
    with pg_config.connect() as db:
        db.execute(
            sql.SQL(
                "CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS "
                "$$ BEGIN NEW.max_steps=32; RETURN NEW; END $$"
            ).format(function)
        )
        db.execute(
            sql.SQL(
                "CREATE TRIGGER widen_budget BEFORE UPDATE ON {} FOR EACH ROW EXECUTE FUNCTION {}()"
            ).format(table, function)
        )
    try:
        with pytest.raises(LEDGER_DENIED):
            ledger.append("t", "m", "scout", Stage.SCOUTED, {})
    finally:
        with pg_config.connect() as db:
            db.execute(sql.SQL("DROP TRIGGER widen_budget ON {}").format(table))
            db.execute(sql.SQL("DROP FUNCTION {}()").format(function))
    with pg_config.connect() as db:
        assert db.execute(
            sql.SQL("SELECT definition,max_steps FROM {} WHERE tenant=%s AND mission=%s").format(
                table
            ),
            ("t", "m"),
        ).fetchone() == ("a" * 64, 8)
    assert ledger.history("t", "m") == before
    assert ledger.append("t", "m", "scout", Stage.SCOUTED, {}).stage is Stage.SCOUTED


@pytest.mark.parametrize("fault", ["metadata", "status"])
def test_pg_claim_reconfirms_recovery_after_later_claim_writes(pg_config, fault):
    queue = queue_for(pg_config)
    queue.enqueue("t", "m", "a", {}, 2)
    assert queue.claim("t", "m", "first-worker", now=NOW, lease_seconds=1).job.job_id == "a"
    queue.enqueue("t", "m", "b", {}, 2)
    before = queue_rows(queue)
    function = sql.Identifier(queue_schema(queue), "alter_recovered_job")
    change = sql.SQL("error_code='housekeeping'" if fault == "metadata" else "status='QUEUED'")
    with pg_config.connect() as db:
        db.execute(
            sql.SQL(
                "CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN "
                "IF NEW.job_id='b' AND NEW.status='RUNNING' THEN "
                "UPDATE {} SET {} WHERE tenant=NEW.tenant AND mission=NEW.mission AND job_id='a'; "
                "END IF; RETURN NEW; END $$"
            ).format(function, queue.table, change)
        )
        db.execute(
            sql.SQL("CREATE TRIGGER alter_recovered_job AFTER UPDATE ON {} "
                    "FOR EACH ROW EXECUTE FUNCTION {}()").format(queue.table, function)
        )
    try:
        with pytest.raises(QueueConflict, match="recovery state was not confirmed"):
            queue.claim("t", "m", "second-worker", now=NOW + timedelta(seconds=2))
    finally:
        with pg_config.connect() as db:
            db.execute(sql.SQL("DROP TRIGGER alter_recovered_job ON {}").format(queue.table))
            db.execute(sql.SQL("DROP FUNCTION {}()").format(function))
    # Recovery and the later claim form one transaction: neither change survived.
    assert queue_rows(queue) == before
    lease = queue.claim("t", "m", "second-worker", now=NOW + timedelta(seconds=2))
    assert lease is not None and lease.job.job_id == "b" and lease.attempt == 1
    after = queue_rows(queue)
    assert after[0][2] == "a" and after[0][6] == "HELD" and after[0][8] is None
    assert after[0][5] == 1 and after[0][9:] == (None, None, None)
    assert after[1][2] == "b" and after[1][6] == "RUNNING"
