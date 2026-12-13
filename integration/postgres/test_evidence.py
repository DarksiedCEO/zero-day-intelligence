"""Durable evidence uses only fresh owned PostgreSQL fixture instances."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from psycopg import sql

from zero_day.contracts import EvidenceState
from zero_day.evidence import EvidenceAuthority, EvidenceDenied, SourceSpan
from zero_day.postgres_evidence import PostgresEvidenceLedger, _evidence_shape


@pytest.fixture
def evidence(pg_config):
    authority = EvidenceAuthority()
    schema = "genesis_" + uuid4().hex
    return PostgresEvidenceLedger(pg_config, schema=schema, authority=authority), authority


def test_source_bytes_and_exact_spans_survive_reopen(pg_config, evidence):
    ledger, authority = evidence
    source = "A naïve source: provenanced bytes.".encode()
    raw = ledger.add_raw("source", "tenant", source, authority=authority)
    fresh_authority = EvidenceAuthority()
    reopened = PostgresEvidenceLedger(pg_config, schema=ledger.schema, authority=fresh_authority)
    assert reopened.get("source", "tenant") == raw
    with pytest.raises(EvidenceDenied):
        reopened.transition(
            "source", "tenant", EvidenceState.PROVENANCE_RESOLVED, authority=authority
        )
    resolved = reopened.transition(
        "source", "tenant", EvidenceState.PROVENANCE_RESOLVED, authority=fresh_authority
    )
    quote = "naïve"
    start = source.index(quote.encode())
    span = SourceSpan(
        source_sha256=raw.source_sha256,
        start=start,
        end=start + len(quote.encode()),
        quote=quote,
    )
    reported = reopened.transition(
        "source",
        "tenant",
        EvidenceState.SOURCE_REPORTED,
        authority=fresh_authority,
        supporting_spans=(span,),
    )
    assert resolved.version == 2
    assert reported.version == 3 and reported.supporting_spans == (span,)
    assert ledger.get("source", "tenant") == reported


def test_wrong_authority_and_semantic_promotion_do_not_change_state(evidence):
    ledger, authority = evidence
    raw = ledger.add_raw("source", "tenant", b"registered", authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.retract("source", "tenant", authority=EvidenceAuthority())
    with pytest.raises(EvidenceDenied):
        ledger.transition("source", "tenant", EvidenceState.REPLICATED, authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.add_raw("untrusted", "tenant", b"wrong authority", authority=EvidenceAuthority())
    assert ledger.get("source", "tenant") == raw
    with pytest.raises(EvidenceDenied):
        ledger.get("untrusted", "tenant")


def test_cross_tenant_sources_and_parents_are_unavailable(evidence):
    ledger, authority = evidence
    ledger.add_raw("source", "first", b"registered", authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.get("source", "second")
    with pytest.raises(EvidenceDenied):
        ledger.add_hypothesis("claim", "second", ("source",), authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.retract("source", "second", authority=authority)
    assert ledger.get("source", "first").state is EvidenceState.RAW


def test_transitive_retraction_persists_and_preserves_terminal_descendants(pg_config, evidence):
    ledger, authority = evidence
    ledger.add_raw("source", "tenant", b"registered", authority=authority)
    ledger.add_hypothesis("hypothesis", "tenant", ("source",), authority=authority)
    ledger.add_creative("creative", "tenant", ("hypothesis",), authority=authority)
    ledger.add_hypothesis("rejected", "tenant", ("creative",), authority=authority)
    ledger.transition("rejected", "tenant", EvidenceState.REJECTED, authority=authority)
    ledger.retract("source", "tenant", authority=authority)
    reopened = PostgresEvidenceLedger(
        pg_config, schema=ledger.schema, authority=EvidenceAuthority()
    )
    assert reopened.get("source", "tenant").state is EvidenceState.RETRACTED
    assert reopened.get("hypothesis", "tenant").state is EvidenceState.CONTESTED
    assert reopened.get("creative", "tenant").state is EvidenceState.CONTESTED
    assert reopened.get("rejected", "tenant").state is EvidenceState.REJECTED


def test_trusted_expiry_persists_and_replays_without_replay_clock(pg_config):
    authority = EvidenceAuthority()
    now = datetime(2026, 12, 1, 12, tzinfo=UTC)
    schema = "genesis_" + uuid4().hex
    ledger = PostgresEvidenceLedger(
        pg_config, schema=schema, authority=authority, clock=lambda: now,
    )
    raw = ledger.add_raw("source", "tenant", b"dated source", authority=authority)
    ledger.add_hypothesis("child", "tenant", ("source",), authority=authority)
    before = journal_rows(ledger)
    with pytest.raises(EvidenceDenied):
        ledger.expire("source", "tenant", now + timedelta(microseconds=1),
                      authority=authority)
    assert journal_rows(ledger) == before

    expired = ledger.expire("source", "tenant", now, authority=authority)
    assert expired.state is EvidenceState.STALE and expired.version == raw.version + 1
    assert ledger.get("child", "tenant").state is EvidenceState.CONTESTED
    with pytest.raises(EvidenceDenied):
        ledger.expire("source", "tenant", now, authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.add_hypothesis("new-child", "tenant", ("source",), authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.transition("source", "tenant", EvidenceState.SOURCE_REPORTED,
                          authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.transition("source", "tenant", EvidenceState.STALE, authority=authority)

    fresh_authority = EvidenceAuthority()
    reopened = PostgresEvidenceLedger(
        pg_config, schema=schema, authority=fresh_authority,
        clock=lambda: datetime(2000, 1, 1, tzinfo=UTC),
    )
    try:
        replayed = reopened.get("source", "tenant")
    except EvidenceDenied as exc:
        pytest.fail(f"replay must use the recorded expiry decision: {exc}")
    assert replayed == expired
    assert reopened.get("child", "tenant").state is EvidenceState.CONTESTED


def test_replay_rejects_expiry_decision_before_deadline_even_with_recomputed_hash(pg_config):
    import json

    from zero_day.postgres_evidence import _event_digest

    authority = EvidenceAuthority()
    now = datetime(2026, 12, 1, 12, tzinfo=UTC)
    ledger = PostgresEvidenceLedger(
        pg_config, schema="genesis_" + uuid4().hex, authority=authority, clock=lambda: now,
    )
    ledger.add_raw("source", "tenant", b"dated source", authority=authority)
    ledger.expire("source", "tenant", now, authority=authority)
    tenant, seq, encoded, result, previous, _digest = journal_rows(ledger)[-1]
    operation = json.loads(encoded)
    operation["decided_at"] = "2026-12-01T11:59:59Z"
    encoded = json.dumps(operation, sort_keys=True, separators=(",", ":"))
    digest = _event_digest(tenant, seq, encoded, result, previous)
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET operation=%s,hash=%s WHERE tenant=%s AND seq=%s")
            .format(sql.Identifier(ledger.schema, "evidence_journal")),
            (encoded, digest, tenant, seq),
        )
        db.execute(
            sql.SQL("UPDATE {} SET last_hash=%s WHERE tenant=%s")
            .format(sql.Identifier(ledger.schema, "evidence_heads")),
            (digest, tenant),
        )
    with pytest.raises(EvidenceDenied):
        ledger.get("source", "tenant")


def test_concurrent_duplicate_evidence_identity_has_one_winner(evidence):
    ledger, authority = evidence

    def add(number):
        try:
            return ledger.add_raw(
                "same", "tenant", f"source {number}".encode(), authority=authority
            )
        except EvidenceDenied:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        records = list(pool.map(add, range(4)))
    winners = [record for record in records if record is not None]
    assert len(winners) == 1
    assert ledger.get("same", "tenant") == winners[0]


def journal_rows(ledger):
    with ledger.config.connect() as db:
        return db.execute(
            sql.SQL(
                "SELECT tenant,seq,operation,result,previous_hash,hash FROM {} ORDER BY tenant,seq"
            ).format(sql.Identifier(ledger.schema, "evidence_journal"))
        ).fetchall()


@pytest.mark.parametrize("name", ["evidence_journal", "evidence_heads"])
@pytest.mark.parametrize(
    "fault",
    [
        "column", "many_columns", "constraint", "long_constraint", "many_constraints", "index",
        "grant", "table_grant", "rls", "trigger", "view",
    ],
)
def test_reopen_rejects_counterfeit_evidence_relations_without_repair(evidence, name, fault):
    ledger, _ = evidence
    table = sql.Identifier(ledger.schema, name)
    with ledger.config.connect() as db:
        if fault == "column":
            db.execute(sql.SQL("ALTER TABLE {} ADD COLUMN injected TEXT").format(table))
        elif fault == "many_columns":
            for number in range(12):
                db.execute(
                    sql.SQL("ALTER TABLE {} ADD COLUMN {} TEXT").format(
                        table, sql.Identifier("injected_" + str(number))
                    )
                )
        elif fault == "constraint":
            db.execute(
                sql.SQL("ALTER TABLE {} ADD CONSTRAINT injected CHECK(length(tenant)>0)")
                .format(table)
            )
        elif fault == "long_constraint":
            db.execute(
                sql.SQL("ALTER TABLE {} ADD CONSTRAINT injected CHECK(tenant<>{})").format(
                    table, sql.Literal("x" * 9000)
                )
            )
        elif fault == "many_constraints":
            for number in range(8):
                db.execute(
                    sql.SQL("ALTER TABLE {} ADD CONSTRAINT {} CHECK(length(tenant)>0)")
                    .format(table, sql.Identifier("injected_" + str(number)))
                )
        elif fault == "index":
            db.execute(
                sql.SQL("CREATE INDEX {} ON {} (tenant)").format(
                    sql.Identifier("injected_" + name), table
                )
            )
        elif fault == "grant":
            db.execute(sql.SQL("GRANT SELECT (tenant) ON {} TO PUBLIC").format(table))
        elif fault == "table_grant":
            db.execute(sql.SQL("GRANT SELECT ON {} TO PUBLIC").format(table))
        elif fault == "rls":
            db.execute(sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY").format(table))
        elif fault == "trigger":
            trigger_function = sql.Identifier(ledger.schema, "injected_trigger")
            db.execute(
                sql.SQL(
                    "CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql "
                    "AS $$BEGIN RETURN NEW; END;$$"
                ).format(trigger_function)
            )
            db.execute(
                sql.SQL(
                    "CREATE TRIGGER injected BEFORE INSERT ON {} FOR EACH ROW EXECUTE "
                    "FUNCTION {}()"
                ).format(table, trigger_function)
            )
        else:
            db.execute(sql.SQL("DROP TABLE {}").format(table))
            db.execute(sql.SQL("CREATE VIEW {} AS SELECT 'tenant'::text AS tenant").format(table))
    with pytest.raises(EvidenceDenied, match="unexpected evidence"):
        PostgresEvidenceLedger(
            ledger.config, schema=ledger.schema, authority=EvidenceAuthority()
        )
    with ledger.config.connect() as db:
        row = db.execute(
            "SELECT c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname=%s AND c.relname=%s",
            (ledger.schema, name),
        ).fetchone()
        assert row is not None and row[0] == ("v" if fault == "view" else "r")


def test_evidence_schema_drift_rejection_preserves_existing_rows(evidence):
    ledger, authority = evidence
    ledger.add_raw("source", "tenant", b"registered", authority=authority)
    before = journal_rows(ledger)
    table = sql.Identifier(ledger.schema, "evidence_journal")
    with ledger.config.connect() as db:
        db.execute(sql.SQL("ALTER TABLE {} ADD COLUMN injected TEXT").format(table))
    with pytest.raises(EvidenceDenied, match="unexpected evidence table shape"):
        PostgresEvidenceLedger(
            ledger.config, schema=ledger.schema, authority=EvidenceAuthority()
        )
    assert journal_rows(ledger) == before


@pytest.mark.parametrize("fault", ["default", "check", "index_expression", "index_predicate"])
def test_oversized_evidence_expression_rejected_without_rendering_or_repair(evidence, fault):
    ledger, authority = evidence
    ledger.add_raw("source", "tenant", b"registered", authority=authority)
    before = journal_rows(ledger)
    value = "".join(hashlib.sha256(str(i).encode()).hexdigest() for i in range(400))
    table = sql.Identifier(ledger.schema, "evidence_journal")
    relation = ledger.schema + ".evidence_journal"
    with ledger.config.connect() as db:
        if fault == "default":
            db.execute(
                sql.SQL("ALTER TABLE {} ALTER COLUMN seq SET DEFAULT length({})").format(
                    table, sql.Literal(value)
                )
            )
            size = db.execute(
                "SELECT pg_column_size(d.adbin) FROM pg_attrdef d "
                "JOIN pg_attribute a ON (a.attrelid,a.attnum)=(d.adrelid,d.adnum) "
                "WHERE d.adrelid=to_regclass(%s) AND a.attname='seq'",
                (relation,),
            ).fetchone()
        elif fault == "check":
            db.execute(
                sql.SQL("ALTER TABLE {} ADD CONSTRAINT oversized "
                        "CHECK(length(tenant || {})>0)").format(table, sql.Literal(value))
            )
            size = db.execute(
                "SELECT pg_column_size(conbin) FROM pg_constraint "
                "WHERE conrelid=to_regclass(%s) AND conname='oversized'",
                (relation,),
            ).fetchone()
        else:
            statement = (
                "CREATE INDEX oversized ON {} ((length(tenant || {})))"
                if fault == "index_expression"
                else "CREATE INDEX oversized ON {} (tenant) WHERE length(tenant || {})>0"
            )
            db.execute(sql.SQL(statement).format(table, sql.Literal(value)))
            column = "indexprs" if fault == "index_expression" else "indpred"
            size = db.execute(
                sql.SQL("SELECT pg_column_size({}) FROM pg_index "
                        "WHERE indexrelid=to_regclass(%s)").format(sql.Identifier(column)),
                (ledger.schema + ".oversized",),
            ).fetchone()
        assert size is not None and size[0] > 8192
        oid = db.execute("SELECT to_regclass(%s)::oid", (relation,)).fetchone()[0]
        shape = _evidence_shape(db, oid)
        if fault == "default":
            assert next(row for row in shape[0] if row[1] == "seq")[7] is None
        elif fault == "check":
            assert next(row for row in shape[1] if row[0] == "c" and row[2] is None)
        else:
            field = 14 if fault == "index_expression" else 15
            assert next(row for row in shape[2] if row[2] is False)[field] is None
    with pytest.raises(EvidenceDenied, match="unexpected evidence table shape"):
        PostgresEvidenceLedger(ledger.config, schema=ledger.schema, authority=EvidenceAuthority())
    assert journal_rows(ledger) == before


def test_denied_operations_do_not_append_journal(evidence):
    ledger, authority = evidence
    ledger.add_raw("source", "tenant", b"registered", authority=authority)
    before = journal_rows(ledger)
    with pytest.raises(EvidenceDenied):
        ledger.transition("source", "tenant", EvidenceState.COMPUTED, authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.add_hypothesis("claim", "other", ("source",), authority=authority)
    with pytest.raises(EvidenceDenied):
        ledger.retract("source", "tenant", authority=EvidenceAuthority())
    assert journal_rows(ledger) == before


@pytest.mark.parametrize("column", ["operation", "result", "previous_hash", "hash", "seq"])
def test_corrupt_history_blocks_reads_and_appends_without_repair(evidence, column):
    ledger, authority = evidence
    ledger.add_raw("source", "tenant", b"registered", authority=authority)
    replacement = 2 if column == "seq" else "corrupted"
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET {}=%s WHERE tenant=%s").format(
                sql.Identifier(ledger.schema, "evidence_journal"), sql.Identifier(column)
            ),
            (replacement, "tenant"),
        )
    before = journal_rows(ledger)
    with pytest.raises(EvidenceDenied):
        ledger.get("source", "tenant")
    with pytest.raises(EvidenceDenied):
        ledger.add_raw("next", "tenant", b"next", authority=authority)
    assert journal_rows(ledger) == before


def test_unknown_operation_is_rejected_even_with_recomputed_hash(evidence):
    import json

    from zero_day.postgres_evidence import _event_digest

    ledger, authority = evidence
    ledger.add_raw("source", "tenant", b"registered", authority=authority)
    tenant, seq, encoded, result, previous, _digest = journal_rows(ledger)[0]
    operation = json.loads(encoded)
    operation["operation"] = "certify"  # Same width as add_raw: no byte-count mismatch.
    encoded = json.dumps(operation, sort_keys=True, separators=(",", ":"))
    digest = _event_digest(tenant, seq, encoded, result, previous)
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET operation=%s,hash=%s WHERE tenant=%s").format(
                sql.Identifier(ledger.schema, "evidence_journal")
            ),
            (encoded, digest, tenant),
        )
        db.execute(
            sql.SQL("UPDATE {} SET last_hash=%s WHERE tenant=%s")
            .format(sql.Identifier(ledger.schema, "evidence_heads")),
            (digest, tenant),
        )
    with pytest.raises(EvidenceDenied):
        ledger.get("source", "tenant")


def test_replay_and_append_enforce_event_and_byte_limits(evidence, monkeypatch):
    import zero_day.postgres_evidence as module

    ledger, authority = evidence
    ledger.add_raw("source", "tenant", b"registered", authority=authority)
    before = journal_rows(ledger)
    with monkeypatch.context() as patch:
        patch.setattr(module, "MAX_EVENTS", 1)
        assert ledger.get("source", "tenant").state is EvidenceState.RAW
        original_apply = ledger._apply
        new_operations = []

        def observe_new_work(memory, operation):
            # Existing source replay is legitimate; only the new over-cap operation is forbidden.
            if operation.record_id == "next":
                new_operations.append(operation.record_id)
                pytest.fail("event cap must deny before applying the new operation")
            return original_apply(memory, operation)

        patch.setattr(ledger, "_apply", observe_new_work)
        with pytest.raises(EvidenceDenied):
            ledger.add_raw("next", "tenant", b"next", authority=authority)
        assert new_operations == []
    with monkeypatch.context() as patch:
        patch.setattr(module, "MAX_JOURNAL_BYTES", 1)
        with pytest.raises(EvidenceDenied):
            ledger.get("source", "tenant")
        with pytest.raises(EvidenceDenied):
            ledger.add_raw("next", "tenant", b"next", authority=authority)
    with monkeypatch.context() as patch:
        patch.setattr(module, "MAX_EVENT_BYTES", 1)
        with pytest.raises(EvidenceDenied):
            ledger.add_raw("next", "other", b"next", authority=authority)
    assert journal_rows(ledger) == before


def test_failed_journal_append_rolls_back_authoritative_state(evidence):
    from zero_day.postgres import PostgresUnavailable

    ledger, authority = evidence
    original = ledger.add_raw("source", "tenant", b"registered", authority=authority)
    before = journal_rows(ledger)
    function = sql.Identifier(ledger.schema, "reject_evidence_insert")
    table = sql.Identifier(ledger.schema, "evidence_journal")
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL(
                "CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS "
                "$$ BEGIN RAISE EXCEPTION 'synthetic append failure'; END $$"
            ).format(function)
        )
        db.execute(
            sql.SQL(
                "CREATE TRIGGER reject_append BEFORE INSERT ON {} "
                "FOR EACH ROW EXECUTE FUNCTION {}()"
            ).format(table, function)
        )
    try:
        with pytest.raises(PostgresUnavailable):
            ledger.retract("source", "tenant", authority=authority)
    finally:
        with ledger.config.connect() as db:
            db.execute(sql.SQL("DROP TRIGGER reject_append ON {}").format(table))
    assert journal_rows(ledger) == before
    assert ledger.get("source", "tenant") == original
    assert ledger.retract("source", "tenant", authority=authority).state is EvidenceState.RETRACTED


def test_owned_server_restart_preserves_evidence_journal(pg_config, evidence, pg_restart):
    ledger, authority = evidence
    original = ledger.add_raw("source", "tenant", b"survives owned restart", authority=authority)
    pg_restart()
    reopened = PostgresEvidenceLedger(
        pg_config, schema=ledger.schema, authority=EvidenceAuthority()
    )
    assert reopened.get("source", "tenant") == original


def test_deleted_tail_cannot_resurrect_retracted_evidence(evidence):
    ledger, authority = evidence
    ledger.add_raw("source", "tenant", b"registered", authority=authority)
    ledger.retract("source", "tenant", authority=authority)
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL("DELETE FROM {} WHERE tenant=%s AND seq=2").format(
                sql.Identifier(ledger.schema, "evidence_journal")
            ),
            ("tenant",),
        )
    with pytest.raises(EvidenceDenied):
        ledger.get("source", "tenant")
    with pytest.raises(EvidenceDenied):
        ledger.add_raw("next", "tenant", b"next", authority=authority)


def test_consistent_operation_and_result_corruption_requires_digest_check(evidence):
    import base64
    import hashlib
    import json

    from zero_day.ledger import canonical

    ledger, authority = evidence
    ledger.add_raw("source", "tenant", b"registered", authority=authority)
    _tenant, _seq, encoded, result, _previous, _digest = journal_rows(ledger)[0]
    operation = json.loads(encoded)
    changed_source = b"alteration"
    operation["source_base64"] = base64.b64encode(changed_source).decode()
    changed_result = json.loads(result)
    changed_result["source_sha256"] = hashlib.sha256(changed_source).hexdigest()
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET operation=%s,result=%s WHERE tenant=%s").format(
                sql.Identifier(ledger.schema, "evidence_journal")
            ),
            (canonical(operation), canonical(changed_result), "tenant"),
        )
    # Both source values are ten bytes, keeping all encoded-length metadata equal.
    # Replay would create a perfectly valid changed record; only the unchanged
    # stored event digest can reject this internally consistent alteration.
    with pytest.raises(EvidenceDenied):
        ledger.get("source", "tenant")


def test_unowned_schema_is_rejected_without_table_creation(pg_config):
    from zero_day.postgres import PostgresScopeError

    schema = "genesis_" + uuid4().hex
    with pg_config.connect() as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    with pytest.raises(PostgresScopeError):
        PostgresEvidenceLedger(pg_config, schema=schema, authority=EvidenceAuthority())
    with pg_config.connect() as db:
        assert db.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema=%s", (schema,)
        ).fetchone() == (0,)


def test_head_write_failure_rolls_back_preceding_journal_insert(evidence):
    from zero_day.postgres import PostgresUnavailable

    ledger, authority = evidence
    function = sql.Identifier(ledger.schema, "reject_head_insert")
    heads = sql.Identifier(ledger.schema, "evidence_heads")
    with ledger.config.connect() as db:
        db.execute(
            sql.SQL(
                "CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS "
                "$$ BEGIN RAISE EXCEPTION 'synthetic head failure'; END $$"
            ).format(function)
        )
        db.execute(
            sql.SQL(
                "CREATE TRIGGER reject_head BEFORE INSERT OR UPDATE ON {} "
                "FOR EACH ROW EXECUTE FUNCTION {}()"
            ).format(heads, function)
        )
    try:
        with pytest.raises(PostgresUnavailable):
            ledger.add_raw("source", "tenant", b"registered", authority=authority)
    finally:
        with ledger.config.connect() as db:
            db.execute(sql.SQL("DROP TRIGGER reject_head ON {}").format(heads))
    assert journal_rows(ledger) == []
    with ledger.config.connect() as db:
        assert db.execute(sql.SQL("SELECT count(*) FROM {}").format(heads)).fetchone() == (0,)
    with pytest.raises(EvidenceDenied):
        ledger.get("source", "tenant")
    assert ledger.add_raw("source", "tenant", b"registered", authority=authority).version == 1


def test_maximum_source_and_full_span_survive_reopen(pg_config, evidence):
    import hashlib

    ledger, authority = evidence
    source = b"a" * (1024 * 1024)
    raw = ledger.add_raw("maximum", "tenant", source, authority=authority)
    assert raw.source_sha256 == hashlib.sha256(source).hexdigest()
    ledger.transition("maximum", "tenant", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    span = SourceSpan(
        source_sha256=raw.source_sha256,
        start=0,
        end=len(source),
        quote=source.decode(),
    )
    reported = ledger.transition(
        "maximum",
        "tenant",
        EvidenceState.SOURCE_REPORTED,
        authority=authority,
        supporting_spans=(span,),
    )
    reopened = PostgresEvidenceLedger(
        pg_config, schema=ledger.schema, authority=EvidenceAuthority()
    )
    restored = reopened.get("maximum", "tenant")
    assert restored == reported
    assert restored.supporting_spans[0].quote.encode() == source
    assert restored.source_sha256 == raw.source_sha256


def test_oversized_aggregate_span_payload_leaves_journal_and_head_unchanged(evidence):
    ledger, authority = evidence
    source = b"a" * (1024 * 1024)
    raw = ledger.add_raw("maximum", "tenant", source, authority=authority)
    resolved = ledger.transition(
        "maximum", "tenant", EvidenceState.PROVENANCE_RESOLVED, authority=authority
    )
    span = SourceSpan(
        source_sha256=raw.source_sha256,
        start=0,
        end=len(source),
        quote=source.decode(),
    )
    before = journal_rows(ledger)
    with ledger.config.connect() as db:
        heads_before = db.execute(
            sql.SQL("SELECT tenant,last_seq,last_hash,total_bytes FROM {} ORDER BY tenant").format(
                sql.Identifier(ledger.schema, "evidence_heads")
            )
        ).fetchall()
    with pytest.raises(EvidenceDenied):
        ledger.transition(
            "maximum",
            "tenant",
            EvidenceState.SOURCE_REPORTED,
            authority=authority,
            supporting_spans=(span,) * 8,
        )
    assert journal_rows(ledger) == before
    with ledger.config.connect() as db:
        assert (
            db.execute(
                sql.SQL(
                    "SELECT tenant,last_seq,last_hash,total_bytes FROM {} ORDER BY tenant"
                ).format(sql.Identifier(ledger.schema, "evidence_heads"))
            ).fetchall()
            == heads_before
        )
    assert ledger.get("maximum", "tenant") == resolved


def test_valid_event_just_below_byte_cap_is_admitted(evidence):
    from zero_day.evidence import EvidenceLedger
    from zero_day.ledger import canonical
    from zero_day.postgres_evidence import EVENT_DIGEST_BYTES, MAX_EVENT_BYTES

    ledger, authority = evidence
    source = b"a" * 1048300
    raw = ledger.add_raw("r", "t", source, authority=authority)
    ledger.transition("r", "t", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    spans = tuple(
        SourceSpan(source_sha256=raw.source_sha256, start=i, end=len(source),
                   quote=source[i:].decode()) for i in (0, 1)
    )
    memory = EvidenceLedger(authority)
    memory.add_raw("r", "t", source, authority=authority)
    memory.transition("r", "t", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    expected = memory.transition("r", "t", EvidenceState.SOURCE_REPORTED,
                                 authority=authority, supporting_spans=spans)
    envelope = dict(version=1, operation="transition", record_id="r", tenant_id="t",
                    target=EvidenceState.SOURCE_REPORTED.value,
                    supporting_spans=[span.model_dump(mode="json") for span in spans])
    size = (len(canonical(envelope).encode())
            + len(canonical(expected.model_dump(mode="json")).encode()) + EVENT_DIGEST_BYTES)
    assert size == 4194112 < MAX_EVENT_BYTES
    assert ledger.transition("r", "t", EvidenceState.SOURCE_REPORTED,
                             authority=authority, supporting_spans=spans) == expected
    assert ledger.get("r", "t") == expected
