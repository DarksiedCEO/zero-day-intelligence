"""Forecast freezing uses only public synthetic cases and fresh owned PostgreSQL."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from psycopg import sql

from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    ForecastBookConflict,
    ForecastBookDenied,
    FrozenForecastBundle,
    OutcomeBundle,
    ResolutionAuthority,
    ResolvedOutcome,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
)
from zero_day.postgres import PostgresScopeError, PostgresUnavailable
from zero_day.postgres_advertising_admission import (
    AdvertisingAdmissionWriteAuthority,
    PostgresAdvertisingAdmissionLedger,
)
from zero_day.postgres_domain_admission import (
    AdmissionWriteAuthority,
    PostgresDomainAdmissionLedger,
)
from zero_day.postgres_forecast_book import PostgresForecastBook, _forecast_shape

CUTOFF = datetime(2026, 11, 28, 12, tzinfo=UTC)
FROZEN_AT = CUTOFF - timedelta(minutes=5)
RESOLVED_AT = CUTOFF + timedelta(hours=1)


def forecast(*, tenant="tenant", mission="mission", probability=0.8):
    return FrozenForecastBundle(
        tenant_id=tenant,
        mission_id=mission,
        cutoff=CUTOFF,
        forecast_at=FROZEN_AT,
        dataset_sha256="a" * 64,
        baseline_name="public-synthetic-half",
        baseline=(CaseProbability(case_id="a", probability=0.5),
                  CaseProbability(case_id="b", probability=0.5)),
        candidates=(
            CandidateForecast(candidate_id="control", predictions=(
                CaseProbability(case_id="a", probability=0.5),
                CaseProbability(case_id="b", probability=0.5))),
            CandidateForecast(candidate_id="edge", predictions=(
                CaseProbability(case_id="a", probability=probability),
                CaseProbability(case_id="b", probability=1.0 - probability))),
        ),
    )


def outcomes(bundle, *, tenant=None, mission=None):
    return OutcomeBundle(
        tenant_id=tenant or bundle.tenant_id,
        mission_id=mission or bundle.mission_id,
        forecast_sha256=forecast_digest(bundle),
        outcomes=(ResolvedOutcome(case_id="a", outcome=1, resolved_at=RESOLVED_AT),
                  ResolvedOutcome(case_id="b", outcome=0, resolved_at=RESOLVED_AT)),
    )


@pytest.fixture
def book(pg_config):
    submit = SubmissionAuthority()
    resolve = ResolutionAuthority()
    score = ScoringAuthority()
    schema = "genesis_" + uuid4().hex
    store = PostgresForecastBook(
        pg_config, schema=schema, submission_authority=submit,
        resolution_authority=resolve, scoring_authority=score,
    )
    return store, submit, resolve, score


def rows(store):
    with store.config.connect() as db:
        return db.execute(
            sql.SQL("SELECT tenant,mission,forecast,forecast_sha256,outcomes,outcomes_sha256 "
                    "FROM {} ORDER BY tenant,mission")
            .format(sql.Identifier(store.schema, "forecast_books"))
        ).fetchall()


def test_reopen_after_admission_fk_still_rejects_extra_forecast_trigger(book):
    store, _, _, _ = book
    PostgresDomainAdmissionLedger(
        store.config, schema=store.schema, write_authority=AdmissionWriteAuthority()
    )
    with store.config.connect() as db:
        function = sql.Identifier(store.schema, "injected_forecast_trigger")
        db.execute(
            sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql "
                    "AS $$BEGIN RETURN NEW; END;$$").format(function)
        )
        db.execute(
            sql.SQL("CREATE TRIGGER injected BEFORE INSERT ON {} FOR EACH ROW "
                    "EXECUTE FUNCTION {}()").format(store.table, function)
        )
    with pytest.raises(ForecastBookDenied, match="unexpected forecast relation triggers"):
        PostgresForecastBook(
            store.config, schema=store.schema,
            submission_authority=SubmissionAuthority(),
            resolution_authority=ResolutionAuthority(),
            scoring_authority=ScoringAuthority(),
        )


def test_reopen_with_both_exact_admission_fks_and_reject_disabled_ad_trigger(book):
    store, _, _, _ = book
    PostgresDomainAdmissionLedger(
        store.config, schema=store.schema, write_authority=AdmissionWriteAuthority()
    )
    PostgresAdvertisingAdmissionLedger(
        store.config, schema=store.schema,
        write_authority=AdvertisingAdmissionWriteAuthority(),
    )
    PostgresForecastBook(
        store.config, schema=store.schema,
        submission_authority=SubmissionAuthority(),
        resolution_authority=ResolutionAuthority(),
        scoring_authority=ScoringAuthority(),
    )
    with store.config.connect() as db:
        trigger = db.execute(
            """SELECT t.tgname FROM pg_trigger t
               JOIN pg_constraint c ON c.oid=t.tgconstraint
               WHERE t.tgrelid=%s AND c.conrelid=to_regclass(%s)
               ORDER BY t.tgname LIMIT 1""",
            (db.execute("SELECT to_regclass(%s)::oid", (
                store.schema + ".forecast_books",
            )).fetchone()[0], store.schema + ".advertising_admissions_v1"),
        ).fetchone()
        assert trigger is not None
        db.execute(sql.SQL("ALTER TABLE {} DISABLE TRIGGER {}").format(
            store.table, sql.Identifier(trigger[0]),
        ))
    with pytest.raises(ForecastBookDenied, match="unexpected forecast relation triggers"):
        PostgresForecastBook(
            store.config, schema=store.schema,
            submission_authority=SubmissionAuthority(),
            resolution_authority=ResolutionAuthority(),
            scoring_authority=ScoringAuthority(),
        )


def test_reopen_with_advertising_admission_fk_only(book):
    store, _, _, _ = book
    PostgresAdvertisingAdmissionLedger(
        store.config, schema=store.schema,
        write_authority=AdvertisingAdmissionWriteAuthority(),
    )
    PostgresForecastBook(
        store.config, schema=store.schema,
        submission_authority=SubmissionAuthority(),
        resolution_authority=ResolutionAuthority(),
        scoring_authority=ScoringAuthority(),
    )


def test_reopen_rejects_unrecognized_forecast_foreign_key(book):
    store, _, _, _ = book
    with store.config.connect() as db:
        db.execute(sql.SQL(
            "CREATE TABLE {} (tenant TEXT, mission TEXT, "
            "FOREIGN KEY (tenant,mission) REFERENCES {} (tenant,mission))"
        ).format(
            sql.Identifier(store.schema, "unrecognized_admission"), store.table,
        ))
    with pytest.raises(ForecastBookDenied, match="unexpected forecast relation triggers"):
        PostgresForecastBook(
            store.config, schema=store.schema,
            submission_authority=SubmissionAuthority(),
            resolution_authority=ResolutionAuthority(),
            scoring_authority=ScoringAuthority(),
        )


@pytest.mark.parametrize(
    "fault",
    [
        "column", "many_columns", "constraint", "long_constraint", "many_constraints",
        "missing_primary_key", "missing_check", "index", "column_grant", "table_grant",
        "rls", "trigger", "rule", "owner", "type", "view",
    ],
)
def test_reopen_rejects_counterfeit_forecast_relation_without_repair(book, fault):
    store, _, _, _ = book
    table = sql.Identifier(store.schema, "forecast_books")
    with store.config.connect() as db:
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
            for number in range(12):
                db.execute(
                    sql.SQL("ALTER TABLE {} ADD CONSTRAINT {} CHECK(length(tenant)>0)")
                    .format(table, sql.Identifier("injected_" + str(number)))
                )
        elif fault in {"missing_primary_key", "missing_check"}:
            kind = "p" if fault == "missing_primary_key" else "c"
            name = db.execute(
                "SELECT conname FROM pg_constraint WHERE conrelid=%s::regclass "
                "AND contype=%s",
                (store.schema + ".forecast_books", kind),
            ).fetchone()
            assert name is not None
            db.execute(
                sql.SQL("ALTER TABLE {} DROP CONSTRAINT {}").format(
                    table, sql.Identifier(name[0])
                )
            )
        elif fault == "index":
            db.execute(sql.SQL("CREATE INDEX injected ON {} (tenant)").format(table))
        elif fault == "column_grant":
            db.execute(sql.SQL("GRANT SELECT (forecast) ON {} TO PUBLIC").format(table))
        elif fault == "table_grant":
            db.execute(sql.SQL("GRANT SELECT ON {} TO PUBLIC").format(table))
        elif fault == "rls":
            db.execute(sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY").format(table))
        elif fault == "trigger":
            trigger_function = sql.Identifier(store.schema, "injected_trigger")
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
        elif fault == "rule":
            db.execute(
                sql.SQL("CREATE RULE injected AS ON INSERT TO {} DO INSTEAD NOTHING")
                .format(table)
            )
        elif fault == "owner":
            role = sql.Identifier("injected_" + uuid4().hex)
            db.execute(sql.SQL("CREATE ROLE {}").format(role))
            db.execute(sql.SQL("ALTER TABLE {} OWNER TO {}").format(table, role))
        elif fault == "type":
            db.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN forecast TYPE VARCHAR(10000)")
                       .format(table))
        else:
            db.execute(sql.SQL("DROP TABLE {}").format(table))
            db.execute(sql.SQL("CREATE VIEW {} AS SELECT 'tenant'::text AS tenant").format(table))
    with pytest.raises(ForecastBookDenied, match="unexpected forecast"):
        PostgresForecastBook(
            store.config, schema=store.schema,
            submission_authority=SubmissionAuthority(),
            resolution_authority=ResolutionAuthority(),
            scoring_authority=ScoringAuthority(),
        )
    with store.config.connect() as db:
        row = db.execute(
            "SELECT c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname=%s AND c.relname='forecast_books'",
            (store.schema,),
        ).fetchone()
        assert row is not None and row[0] == ("v" if fault == "view" else "r")


def test_forecast_schema_drift_rejection_preserves_existing_rows(book):
    store, submit, _, _ = book
    store.submit(forecast(), authority=submit, now=CUTOFF)
    before = rows(store)
    with store.config.connect() as db:
        db.execute(
            sql.SQL("ALTER TABLE {} ADD COLUMN injected TEXT").format(
                sql.Identifier(store.schema, "forecast_books")
            )
        )
    with pytest.raises(ForecastBookDenied, match="unexpected forecast table shape"):
        PostgresForecastBook(
            store.config, schema=store.schema,
            submission_authority=SubmissionAuthority(),
            resolution_authority=ResolutionAuthority(),
            scoring_authority=ScoringAuthority(),
        )
    assert rows(store) == before


@pytest.mark.parametrize("fault", ["default", "check", "index_expression", "index_predicate"])
def test_oversized_forecast_expression_rejected_without_rendering_or_repair(book, fault):
    store, submit, _, _ = book
    store.submit(forecast(), authority=submit, now=CUTOFF)
    before = rows(store)
    value = "".join(hashlib.sha256(str(i).encode()).hexdigest() for i in range(400))
    table = sql.Identifier(store.schema, "forecast_books")
    relation = store.schema + ".forecast_books"
    with store.config.connect() as db:
        if fault == "default":
            db.execute(
                sql.SQL("ALTER TABLE {} ALTER COLUMN forecast_sha256 SET DEFAULT md5({})")
                .format(table, sql.Literal(value))
            )
            size = db.execute(
                "SELECT pg_column_size(d.adbin) FROM pg_attrdef d "
                "JOIN pg_attribute a ON (a.attrelid,a.attnum)=(d.adrelid,d.adnum) "
                "WHERE d.adrelid=to_regclass(%s) AND a.attname='forecast_sha256'",
                (relation,),
            ).fetchone()
        elif fault == "check":
            db.execute(
                sql.SQL("ALTER TABLE {} ADD CONSTRAINT oversized "
                        "CHECK(length(tenant || {})>0)")
                .format(table, sql.Literal(value))
            )
            size = db.execute(
                "SELECT pg_column_size(conbin) FROM pg_constraint "
                "WHERE conrelid=to_regclass(%s) AND conname='oversized'",
                (relation,),
            ).fetchone()
        elif fault == "index_expression":
            db.execute(
                sql.SQL("CREATE INDEX oversized ON {} ((length(tenant || {})))")
                .format(table, sql.Literal(value))
            )
            size = db.execute(
                "SELECT pg_column_size(indexprs) FROM pg_index "
                "WHERE indexrelid=to_regclass(%s)",
                (store.schema + ".oversized",),
            ).fetchone()
        else:
            db.execute(
                sql.SQL("CREATE INDEX oversized ON {} (tenant) "
                        "WHERE length(tenant || {})>0")
                .format(table, sql.Literal(value))
            )
            size = db.execute(
                "SELECT pg_column_size(indpred) FROM pg_index "
                "WHERE indexrelid=to_regclass(%s)",
                (store.schema + ".oversized",),
            ).fetchone()
        assert size is not None and size[0] > 8192
        oid = db.execute("SELECT to_regclass(%s)::oid", (relation,)).fetchone()[0]
        shape = _forecast_shape(db, oid)
        if fault == "default":
            assert next(row for row in shape[0] if row[1] == "forecast_sha256")[7] is None
        elif fault == "check":
            assert next(row for row in shape[1] if row[0] == "c" and row[2] is None)[2] is None
        else:
            field = 14 if fault == "index_expression" else 15
            assert next(row for row in shape[2] if row[4] is False)[field] is None
    with pytest.raises(ForecastBookDenied, match="unexpected forecast table shape"):
        PostgresForecastBook(
            store.config, schema=store.schema,
            submission_authority=SubmissionAuthority(),
            resolution_authority=ResolutionAuthority(),
            scoring_authority=ScoringAuthority(),
        )
    assert rows(store) == before


def test_freeze_resolve_reopen_and_named_baseline_scoring(pg_config, book):
    store, submit, resolve, score = book
    frozen = forecast()
    digest = store.submit(frozen, authority=submit, now=CUTOFF)
    assert digest == forecast_digest(frozen)
    assert store.frozen("tenant", "mission", authority=submit) == frozen
    with pytest.raises(ForecastBookDenied):
        store.score("tenant", "mission", authority=score)
    resolved = outcomes(frozen)
    resolved_digest = store.resolve(resolved, authority=resolve, now=RESOLVED_AT)
    fresh_submit, fresh_resolve, fresh_score = (
        SubmissionAuthority(), ResolutionAuthority(), ScoringAuthority()
    )
    reopened = PostgresForecastBook(
        pg_config, schema=store.schema, submission_authority=fresh_submit,
        resolution_authority=fresh_resolve, scoring_authority=fresh_score,
    )
    with pytest.raises(ForecastBookDenied):
        reopened.score("tenant", "mission", authority=score)
    receipt = reopened.score("tenant", "mission", authority=fresh_score)
    assert receipt.forecast_sha256 == digest
    assert receipt.outcomes_sha256 == resolved_digest
    assert receipt.baseline_name == "public-synthetic-half"
    assert receipt.qualification == "UNQUALIFIED_LABORATORY"
    assert receipt.certification == "HELD"
    scores = {item.candidate_id: item.summary for item in receipt.scores}
    assert scores["control"].brier_improvement == 0.0
    assert scores["edge"].brier == pytest.approx(0.04)
    assert scores["edge"].baseline_brier == 0.25
    assert scores["edge"].count == 2
    assert reopened.score("tenant", "mission", authority=fresh_score) == receipt


def test_wrong_capabilities_and_scope_leave_book_unchanged(book):
    store, submit, resolve, score = book
    frozen = forecast()
    for token in (SubmissionAuthority(), resolve, score, object()):
        with pytest.raises(ForecastBookDenied):
            store.submit(frozen, authority=token, now=CUTOFF)
    assert rows(store) == []
    store.submit(frozen, authority=submit, now=CUTOFF)
    before = rows(store)
    for token in (ResolutionAuthority(), submit, score, object()):
        with pytest.raises(ForecastBookDenied):
            store.resolve(outcomes(frozen), authority=token, now=RESOLVED_AT)
    for token in (ScoringAuthority(), submit, resolve, object()):
        with pytest.raises(ForecastBookDenied):
            store.score("tenant", "mission", authority=token)
    for tenant, mission in (("other", "mission"), ("tenant", "other")):
        with pytest.raises(ForecastBookDenied):
            store.frozen(tenant, mission, authority=submit)
        with pytest.raises(ForecastBookDenied):
            store.resolve(outcomes(frozen, tenant=tenant, mission=mission),
                          authority=resolve, now=RESOLVED_AT)
    assert rows(store) == before


def test_submission_reads_never_include_resolved_outcomes(book):
    store, submit, resolve, _ = book
    frozen = forecast()
    store.submit(frozen, authority=submit, now=CUTOFF)
    before = store.frozen("tenant", "mission", authority=submit)
    store.resolve(outcomes(frozen), authority=resolve, now=RESOLVED_AT)
    after = store.frozen("tenant", "mission", authority=submit)
    assert before == after == frozen
    assert "outcomes" not in after.model_dump()
    assert "outcome" not in after.model_dump_json()
    with pytest.raises(ForecastBookDenied):
        store.frozen("tenant", "mission", authority=resolve)


def test_identical_retry_is_idempotent_but_changes_conflict(book):
    store, submit, resolve, _ = book
    frozen = forecast()
    first = store.submit(frozen, authority=submit, now=CUTOFF)
    assert store.submit(frozen, authority=submit, now=CUTOFF) == first
    with pytest.raises(ForecastBookConflict):
        store.submit(forecast(probability=0.9), authority=submit, now=CUTOFF)
    resolved = outcomes(frozen)
    first_resolution = store.resolve(resolved, authority=resolve, now=RESOLVED_AT)
    assert store.resolve(resolved, authority=resolve, now=RESOLVED_AT) == first_resolution
    altered = resolved.model_copy(update={"outcomes": (
        ResolvedOutcome(case_id="a", outcome=0, resolved_at=RESOLVED_AT),
        ResolvedOutcome(case_id="b", outcome=0, resolved_at=RESOLVED_AT),
    )})
    with pytest.raises(ForecastBookConflict):
        store.resolve(altered, authority=resolve, now=RESOLVED_AT)
    assert len(rows(store)) == 1


def test_concurrent_contradictory_freeze_has_one_winner(book):
    store, submit, _, _ = book
    alternatives = (forecast(probability=0.7), forecast(probability=0.9))

    def attempt(bundle):
        try:
            return store.submit(bundle, authority=submit, now=CUTOFF)
        except ForecastBookConflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, alternatives))
    assert sum(result is not None for result in results) == 1
    retained = store.frozen("tenant", "mission", authority=submit)
    assert forecast_digest(retained) in results
    assert len(rows(store)) == 1


def test_temporal_gates_apply_even_to_idempotent_retries(book):
    store, submit, resolve, _ = book
    frozen = forecast()
    before = rows(store)
    for now in (CUTOFF + timedelta(microseconds=1), FROZEN_AT - timedelta(microseconds=1),
                CUTOFF.replace(tzinfo=None)):
        with pytest.raises(ForecastBookDenied):
            store.submit(frozen, authority=submit, now=now)
    assert rows(store) == before
    store.submit(frozen, authority=submit, now=CUTOFF)
    with pytest.raises(ForecastBookDenied):
        store.submit(frozen, authority=submit, now=CUTOFF + timedelta(seconds=1))
    resolved = outcomes(frozen)
    for now in (CUTOFF, RESOLVED_AT - timedelta(microseconds=1),
                RESOLVED_AT.replace(tzinfo=None)):
        with pytest.raises(ForecastBookDenied):
            store.resolve(resolved, authority=resolve, now=now)
    assert rows(store)[0][4:] == (None, None)


def test_dst_fold_freeze_compares_actual_instants(book):
    store, submit, _, _ = book
    zone = ZoneInfo("America/New_York")
    cutoff = datetime(2026, 11, 1, 1, 30, tzinfo=zone, fold=0)
    frozen = forecast().model_copy(update={"cutoff": cutoff,
                                          "forecast_at": cutoff - timedelta(minutes=5)})
    later_fold = cutoff.replace(fold=1)
    with pytest.raises(ForecastBookDenied):
        store.submit(frozen, authority=submit, now=later_fold)
    assert rows(store) == []
    assert store.submit(frozen, authority=submit, now=cutoff) == forecast_digest(frozen)


@pytest.mark.parametrize("fault", ["partial", "extra", "duplicate", "hash", "cutoff", "future"])
def test_resolution_requires_exact_complete_chronological_sample(book, fault):
    store, submit, resolve, score = book
    frozen = forecast()
    store.submit(frozen, authority=submit, now=CUTOFF)
    resolved = outcomes(frozen)
    items = resolved.outcomes
    changes = {}
    if fault == "partial":
        changes["outcomes"] = items[:1]
    elif fault == "extra":
        changes["outcomes"] = (*items, ResolvedOutcome(case_id="c", outcome=1,
                                                       resolved_at=RESOLVED_AT))
    elif fault == "duplicate":
        changes["outcomes"] = (items[0], items[0])
    elif fault == "hash":
        changes["forecast_sha256"] = "b" * 64
    elif fault == "cutoff":
        changes["outcomes"] = (items[0].model_copy(update={"resolved_at": CUTOFF}), items[1])
    else:
        changes["outcomes"] = (items[0].model_copy(update={
            "resolved_at": RESOLVED_AT + timedelta(microseconds=1)}), items[1])
    invalid = resolved.model_copy(update=changes)
    before = rows(store)
    with pytest.raises(ForecastBookDenied):
        store.resolve(invalid, authority=resolve, now=RESOLVED_AT)
    with pytest.raises(ForecastBookDenied):
        store.score("tenant", "mission", authority=score)
    assert rows(store) == before


@pytest.mark.parametrize("column", ["forecast", "forecast_sha256", "outcomes", "outcomes_sha256"])
def test_stored_corruption_fails_closed_without_repair(book, column):
    store, submit, resolve, score = book
    frozen = forecast()
    store.submit(frozen, authority=submit, now=CUTOFF)
    store.resolve(outcomes(frozen), authority=resolve, now=RESOLVED_AT)
    with store.config.connect() as db:
        db.execute(sql.SQL("UPDATE {} SET {}=%s WHERE tenant=%s AND mission=%s")
                   .format(sql.Identifier(store.schema, "forecast_books"), sql.Identifier(column)),
                   (("0" * 64 if column.endswith("_sha256") else "corrupted"),
                    "tenant", "mission"))
    before = rows(store)
    with pytest.raises(ForecastBookDenied):
        store.score("tenant", "mission", authority=score)
    assert rows(store) == before


def test_unowned_schema_is_rejected_without_application_table(pg_config):
    schema = "genesis_" + uuid4().hex
    with pg_config.connect() as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    with pytest.raises(PostgresScopeError):
        PostgresForecastBook(pg_config, schema=schema,
                             submission_authority=SubmissionAuthority(),
                             resolution_authority=ResolutionAuthority(),
                             scoring_authority=ScoringAuthority())
    with pg_config.connect() as db:
        tables = db.execute("SELECT tablename FROM pg_tables WHERE schemaname=%s",
                            (schema,)).fetchall()
        assert tables == []


def test_resolution_storage_failure_rolls_back_without_replacing_forecast(book):
    store, submit, resolve, score = book
    frozen = forecast()
    store.submit(frozen, authority=submit, now=CUTOFF)
    before = rows(store)
    function = sql.Identifier(store.schema, "reject_resolution")
    table = sql.Identifier(store.schema, "forecast_books")
    with store.config.connect() as db:
        db.execute(sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS "
                           "$$ BEGIN RAISE EXCEPTION 'synthetic resolution failure'; END $$")
                   .format(function))
        db.execute(sql.SQL("CREATE TRIGGER reject_resolution BEFORE UPDATE ON {} "
                           "FOR EACH ROW EXECUTE FUNCTION {}()")
                   .format(table, function))
    try:
        with pytest.raises(PostgresUnavailable):
            store.resolve(outcomes(frozen), authority=resolve, now=RESOLVED_AT)
    finally:
        with store.config.connect() as db:
            db.execute(sql.SQL("DROP TRIGGER reject_resolution ON {}").format(table))
    assert rows(store) == before
    with pytest.raises(ForecastBookDenied):
        store.score("tenant", "mission", authority=score)
    store.resolve(outcomes(frozen), authority=resolve, now=RESOLVED_AT)
    assert store.score("tenant", "mission", authority=score).certification == "HELD"


@pytest.mark.parametrize("column", ["forecast", "outcomes"])
def test_oversized_stored_payload_is_rejected_without_repair(book, column):
    from zero_day.postgres_forecast_book import MAX_BUNDLE_BYTES

    store, submit, resolve, score = book
    frozen = forecast()
    store.submit(frozen, authority=submit, now=CUTOFF)
    store.resolve(outcomes(frozen), authority=resolve, now=RESOLVED_AT)
    with store.config.connect() as db:
        db.execute(sql.SQL("UPDATE {} SET {}=%s WHERE tenant=%s AND mission=%s")
                   .format(sql.Identifier(store.schema, "forecast_books"), sql.Identifier(column)),
                   ("x" * (MAX_BUNDLE_BYTES + 1), "tenant", "mission"))
    with pytest.raises(ForecastBookDenied):
        store.score("tenant", "mission", authority=score)
    with store.config.connect() as db:
        retained_length = db.execute(
            sql.SQL("SELECT octet_length({}) FROM {} WHERE tenant=%s AND mission=%s")
            .format(sql.Identifier(column), sql.Identifier(store.schema, "forecast_books")),
            ("tenant", "mission"),
        ).fetchone()
    assert retained_length == (MAX_BUNDLE_BYTES + 1,)


@pytest.mark.parametrize("field", ["tenant_id", "mission_id"])
def test_rehashed_forecast_cannot_cross_stored_scope(book, field):
    from zero_day.ledger import canonical

    store, submit, _, _ = book
    frozen = forecast()
    store.submit(frozen, authority=submit, now=CUTOFF)
    misplaced = frozen.model_copy(update={field: "other"})
    encoded = canonical(misplaced.model_dump(mode="json"))
    with store.config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET forecast=%s,forecast_sha256=%s "
                    "WHERE tenant=%s AND mission=%s")
            .format(sql.Identifier(store.schema, "forecast_books")),
            (encoded, forecast_digest(misplaced), "tenant", "mission"),
        )
    before = rows(store)
    with pytest.raises(ForecastBookDenied):
        store.frozen("tenant", "mission", authority=submit)
    assert rows(store) == before


def test_rehashed_resolution_still_requires_frozen_forecast_binding(book):
    from zero_day.forecast_book import outcome_digest
    from zero_day.ledger import canonical

    store, submit, resolve, score = book
    frozen = forecast()
    store.submit(frozen, authority=submit, now=CUTOFF)
    store.resolve(outcomes(frozen), authority=resolve, now=RESOLVED_AT)
    mismatched = outcomes(frozen).model_copy(update={"forecast_sha256": "b" * 64})
    with store.config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET outcomes=%s,outcomes_sha256=%s "
                    "WHERE tenant=%s AND mission=%s")
            .format(sql.Identifier(store.schema, "forecast_books")),
            (canonical(mismatched.model_dump(mode="json")), outcome_digest(mismatched),
             "tenant", "mission"),
        )
    before = rows(store)
    with pytest.raises(ForecastBookDenied):
        store.score("tenant", "mission", authority=score)
    assert rows(store) == before


def test_frozen_projection_does_not_transfer_outcome_columns(book):
    from contextlib import contextmanager

    store, submit, resolve, score = book
    frozen = forecast()
    store.submit(frozen, authority=submit, now=CUTOFF)
    store.resolve(outcomes(frozen), authority=resolve, now=RESOLVED_AT)
    actual_config = store.config
    with actual_config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET outcomes=%s WHERE tenant=%s AND mission=%s")
            .format(sql.Identifier(store.schema, "forecast_books")),
            ("corrupted resolution", "tenant", "mission"),
        )
    statements = []

    class TracedConnection:
        def __init__(self, db):
            self.db = db

        def execute(self, query, parameters=()):
            statements.append(query if isinstance(query, str) else query.as_string(self.db))
            return self.db.execute(query, parameters)

    class TracedConfig:
        @contextmanager
        def connect(self):
            with actual_config.connect() as db:
                yield TracedConnection(db)

    store.config = TracedConfig()
    assert store.frozen("tenant", "mission", authority=submit) == frozen
    assert statements and all("outcomes" not in statement.lower() for statement in statements)
    with pytest.raises(ForecastBookDenied):
        store.score("tenant", "mission", authority=score)


def test_second_granularity_offsets_roundtrip_without_changing_instants(book):
    from zero_day.forecast_book import outcome_digest

    store, submit, resolve, score = book
    offset = timezone(timedelta(seconds=29))
    utc_bundle = forecast()
    offset_bundle = FrozenForecastBundle.model_validate({
        **utc_bundle.model_dump(),
        "cutoff": CUTOFF.astimezone(offset),
        "forecast_at": FROZEN_AT.astimezone(offset),
    })
    assert forecast_digest(offset_bundle) == forecast_digest(utc_bundle)
    assert offset_bundle.cutoff.tzinfo is UTC
    assert offset_bundle.forecast_at.tzinfo is UTC
    digest = store.submit(offset_bundle, authority=submit, now=CUTOFF.astimezone(offset))
    roundtrip = store.frozen("tenant", "mission", authority=submit)
    assert roundtrip == utc_bundle
    assert roundtrip.cutoff == CUTOFF and roundtrip.forecast_at == FROZEN_AT
    assert digest == forecast_digest(utc_bundle)
    with pytest.raises(ForecastBookDenied):
        store.submit(offset_bundle, authority=submit,
                     now=(CUTOFF + timedelta(microseconds=1)).astimezone(offset))
    offset_outcomes = OutcomeBundle(
        tenant_id="tenant", mission_id="mission", forecast_sha256=digest,
        outcomes=(ResolvedOutcome(case_id="a", outcome=1,
                                  resolved_at=RESOLVED_AT.astimezone(offset)),
                  ResolvedOutcome(case_id="b", outcome=0,
                                  resolved_at=RESOLVED_AT.astimezone(offset))),
    )
    utc_outcomes = outcomes(utc_bundle)
    assert outcome_digest(offset_outcomes) == outcome_digest(utc_outcomes)
    assert all(item.resolved_at.tzinfo is UTC for item in offset_outcomes.outcomes)
    for early in (CUTOFF, RESOLVED_AT - timedelta(microseconds=1)):
        with pytest.raises(ForecastBookDenied):
            store.resolve(offset_outcomes, authority=resolve, now=early.astimezone(offset))
    resolved_digest = store.resolve(offset_outcomes, authority=resolve,
                                    now=RESOLVED_AT.astimezone(offset))
    receipt = store.score("tenant", "mission", authority=score)
    assert resolved_digest == outcome_digest(utc_outcomes)
    assert receipt.forecast_sha256 == forecast_digest(utc_bundle)
    assert receipt.outcomes_sha256 == outcome_digest(utc_outcomes)
    assert receipt.certification == "HELD"


@pytest.mark.parametrize("column", ["forecast", "outcomes"])
def test_rehashed_legacy_format_is_rejected_without_repair(book, column):
    import hashlib
    import json

    from zero_day.ledger import canonical

    store, submit, resolve, score = book
    frozen = forecast()
    store.submit(frozen, authority=submit, now=CUTOFF)
    store.resolve(outcomes(frozen), authority=resolve, now=RESOLVED_AT)
    original = rows(store)[0]
    value = json.loads(original[2 if column == "forecast" else 4])
    assert value["format_version"] == 2
    value["format_version"] = 1
    encoded = canonical(value)
    digest = hashlib.sha256(encoded.encode()).hexdigest()
    with store.config.connect() as db:
        db.execute(
            sql.SQL("UPDATE {} SET {}=%s,{}=%s WHERE tenant=%s AND mission=%s")
            .format(sql.Identifier(store.schema, "forecast_books"),
                    sql.Identifier(column), sql.Identifier(column + "_sha256")),
            (encoded, digest, "tenant", "mission"),
        )
    before = rows(store)
    with pytest.raises(ForecastBookDenied):
        store.score("tenant", "mission", authority=score)
    if column == "forecast":
        with pytest.raises(ForecastBookDenied):
            store.frozen("tenant", "mission", authority=submit)
    assert rows(store) == before


@pytest.mark.parametrize("operation", ["submit", "resolve"])
def test_trigger_suppressed_write_cannot_report_acknowledgement(book, operation):
    store, submit, resolve, _ = book
    frozen = forecast()
    if operation == "resolve":
        store.submit(frozen, authority=submit, now=CUTOFF)
    before = rows(store)
    function = sql.Identifier(store.schema, "suppress_forecast_write")
    table = sql.Identifier(store.schema, "forecast_books")
    event = sql.SQL("INSERT" if operation == "submit" else "UPDATE")
    with store.config.connect() as db:
        db.execute(sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS "
                           "$$ BEGIN RETURN NULL; END $$").format(function))
        db.execute(sql.SQL("CREATE TRIGGER suppress_write BEFORE {} ON {} "
                           "FOR EACH ROW EXECUTE FUNCTION {}()")
                   .format(event, table, function))
    try:
        with pytest.raises(ForecastBookDenied):
            if operation == "submit":
                store.submit(frozen, authority=submit, now=CUTOFF)
            else:
                store.resolve(outcomes(frozen), authority=resolve, now=RESOLVED_AT)
    finally:
        with store.config.connect() as db:
            db.execute(sql.SQL("DROP TRIGGER suppress_write ON {}").format(table))
    assert rows(store) == before
    if operation == "submit":
        assert store.submit(frozen, authority=submit, now=CUTOFF) == forecast_digest(frozen)
    else:
        assert store.resolve(outcomes(frozen), authority=resolve, now=RESOLVED_AT)


def test_after_insert_deletion_cannot_report_acknowledgement(book):
    store, submit, _, _ = book
    frozen = forecast()
    before = rows(store)
    function = sql.Identifier(store.schema, "delete_new_forecast")
    table = sql.Identifier(store.schema, "forecast_books")
    with store.config.connect() as db:
        db.execute(sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS "
                           "$$ BEGIN DELETE FROM {} WHERE tenant=NEW.tenant "
                           "AND mission=NEW.mission; RETURN NEW; END $$")
                   .format(function, table))
        db.execute(sql.SQL("CREATE TRIGGER delete_new AFTER INSERT ON {} "
                           "FOR EACH ROW EXECUTE FUNCTION {}()")
                   .format(table, function))
    try:
        with pytest.raises(ForecastBookDenied):
            store.submit(frozen, authority=submit, now=CUTOFF)
    finally:
        with store.config.connect() as db:
            db.execute(sql.SQL("DROP TRIGGER delete_new ON {}").format(table))
    assert rows(store) == before


def test_before_update_resolution_rewrite_rolls_back_instead_of_acknowledging(book):
    from zero_day.forecast_book import outcome_digest
    from zero_day.ledger import canonical

    store, submit, resolve, _ = book
    frozen = forecast()
    store.submit(frozen, authority=submit, now=CUTOFF)
    requested = outcomes(frozen)
    altered = requested.model_copy(update={"outcomes": (
        ResolvedOutcome(case_id="a", outcome=0, resolved_at=RESOLVED_AT),
        ResolvedOutcome(case_id="b", outcome=0, resolved_at=RESOLVED_AT),
    )})
    before = rows(store)
    function = sql.Identifier(store.schema, "rewrite_resolution")
    table = sql.Identifier(store.schema, "forecast_books")
    with store.config.connect() as db:
        db.execute(sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS "
                           "$$ BEGIN NEW.outcomes := {}; NEW.outcomes_sha256 := {}; "
                           "RETURN NEW; END $$")
                   .format(function, sql.Literal(canonical(altered.model_dump(mode="json"))),
                           sql.Literal(outcome_digest(altered))))
        db.execute(sql.SQL("CREATE TRIGGER rewrite_resolution BEFORE UPDATE ON {} "
                           "FOR EACH ROW EXECUTE FUNCTION {}()")
                   .format(table, function))
    try:
        with pytest.raises(ForecastBookDenied):
            store.resolve(requested, authority=resolve, now=RESOLVED_AT)
    finally:
        with store.config.connect() as db:
            db.execute(sql.SQL("DROP TRIGGER rewrite_resolution ON {}").format(table))
    assert rows(store) == before


def test_negative_second_offset_resolutions_keep_exact_cutoff_order(book):
    from zero_day.forecast_book import outcome_digest

    store, submit, resolve, score = book
    offset = timezone(-timedelta(seconds=29))
    utc_bundle = forecast()
    offset_bundle = FrozenForecastBundle.model_validate({
        **utc_bundle.model_dump(), "cutoff": CUTOFF.astimezone(offset),
        "forecast_at": FROZEN_AT.astimezone(offset),
    })
    assert forecast_digest(offset_bundle) == forecast_digest(utc_bundle)
    store.submit(offset_bundle, authority=submit, now=CUTOFF.astimezone(offset))
    invalid = OutcomeBundle(
        tenant_id="tenant", mission_id="mission", forecast_sha256=forecast_digest(utc_bundle),
        outcomes=tuple(ResolvedOutcome(case_id=case, outcome=value,
            resolved_at=(CUTOFF - timedelta(microseconds=1)).astimezone(offset))
            for case, value in (("a", 1), ("b", 0))),
    )
    now = CUTOFF + timedelta(microseconds=2)
    with pytest.raises(ForecastBookDenied):
        store.resolve(invalid, authority=resolve, now=now.astimezone(offset))
    exact_postcutoff = CUTOFF + timedelta(microseconds=1)
    valid = OutcomeBundle(
        tenant_id="tenant", mission_id="mission", forecast_sha256=forecast_digest(utc_bundle),
        outcomes=tuple(ResolvedOutcome(case_id=case, outcome=value,
            resolved_at=exact_postcutoff.astimezone(offset))
            for case, value in (("a", 1), ("b", 0))),
    )
    assert all(item.resolved_at == exact_postcutoff for item in valid.outcomes)
    digest = store.resolve(valid, authority=resolve, now=now.astimezone(offset))
    assert digest == outcome_digest(valid)
    assert store.score("tenant", "mission", authority=score).outcomes_sha256 == digest


def test_deferred_insert_deletion_is_checked_before_acknowledgement(book):
    store, submit, _, _ = book
    frozen = forecast()
    before = rows(store)
    function = sql.Identifier(store.schema, "delete_deferred_forecast")
    table = sql.Identifier(store.schema, "forecast_books")
    with store.config.connect() as db:
        db.execute(sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS "
                           "$$ BEGIN DELETE FROM {} WHERE tenant=NEW.tenant "
                           "AND mission=NEW.mission; RETURN NEW; END $$")
                   .format(function, table))
        db.execute(sql.SQL("CREATE CONSTRAINT TRIGGER delete_deferred AFTER INSERT ON {} "
                           "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION {}()")
                   .format(table, function))
    try:
        with pytest.raises(ForecastBookDenied):
            store.submit(frozen, authority=submit, now=CUTOFF)
    finally:
        with store.config.connect() as db:
            db.execute(sql.SQL("DROP TRIGGER delete_deferred ON {}").format(table))
    assert rows(store) == before
    assert store.submit(frozen, authority=submit, now=CUTOFF) == forecast_digest(frozen)
