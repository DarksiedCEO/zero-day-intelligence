"""Durable gate public behavior and transaction fault cases on an owned synthetic lab."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from zero_day.durable_source_gate import AdmissionMissing, DurableSourceGate, _encode
from zero_day.evidence import EvidenceAuthority, EvidenceDenied
from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    ForecastBookConflict,
    ForecastBookDenied,
    ForecastBookMissing,
    FrozenForecastBundle,
    OutcomeBundle,
    ResolutionAuthority,
    ResolvedOutcome,
    ScoringAuthority,
    SubmissionAuthority,
)
from zero_day.postgres import PostgresScopeError, PostgresUnavailable
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.source_gate import ObservationRef, SourceGate, SourceGateDenied, SourceManifest
from zero_day.source_import import SourceImporter

NOW = datetime(2026, 11, 29, 15, 0, 0, 789123, tzinfo=UTC)
RAW = (
    b'{"format_version":1,"synthetic":true,"statement":"x","value":0.8,"baseline_probability":0.5}'
)


@pytest.fixture
def lab(pg_config):
    schema = "genesis_" + uuid4().hex
    ea, sa, ra = EvidenceAuthority(), SubmissionAuthority(), ResolutionAuthority()
    evidence = PostgresEvidenceLedger(pg_config, schema=schema, authority=ea)
    book = PostgresForecastBook(
        pg_config,
        schema=schema,
        submission_authority=sa,
        resolution_authority=ra,
        scoring_authority=ScoringAuthority(),
    )

    def opened(clock=lambda: NOW, gate_type=DurableSourceGate):
        return gate_type(
            evidence, book, evidence_authority=ea, submission_authority=sa, clock=clock
        )

    gate = opened()
    binding = SourceImporter(evidence, clock=lambda: NOW).import_bound_bytes(
        "source", "t", "obs", RAW, hashlib.sha256(RAW).hexdigest(), authority=ea
    )
    manifest = SourceManifest(refs=(ObservationRef.from_binding(gate.scope, binding),))
    sample = (CaseProbability(case_id="one", probability=0.5),)
    bundle = FrozenForecastBundle(
        tenant_id="t",
        mission_id="m",
        forecast_at=NOW,
        cutoff=NOW + timedelta(minutes=1),
        baseline_name="half",
        baseline=sample,
        candidates=(CandidateForecast(candidate_id="h", predictions=sample),),
        dataset_sha256=manifest.sha256(),
    )
    return SimpleNamespace(
        gate=gate,
        opened=opened,
        evidence=evidence,
        book=book,
        sa=sa,
        ea=ea,
        ra=ra,
        bundle=bundle,
        manifest=manifest,
        config=pg_config,
        schema=schema,
    )


def test_lost_reply_recovers_exact_receipt_after_reopen_resolution_and_retraction(lab, monkeypatch):
    connect = type(lab.config).connect

    @contextmanager
    def lost(config):
        with connect(config) as db:
            yield db
        raise psycopg.OperationalError("connection lost after commit")

    with monkeypatch.context() as patch:
        patch.setattr(type(lab.config), "connect", lost)
        with pytest.raises(PostgresUnavailable):
            lab.gate.submit(lab.bundle, lab.manifest)
    gate = lab.opened(clock=lambda: pytest.fail("historical or current resampled clock"))
    saved = gate.historical("t", "m")
    assert saved.forecast == lab.bundle
    assert saved.receipt.manifest == lab.manifest and saved.receipt.admitted_at == NOW
    assert saved.admission_sha256 == _encode(saved.receipt)[1]
    assert saved.receipt.certification == "HELD"
    assert gate.verify_current("t", "m").admission == saved
    with pytest.raises(ForecastBookConflict):
        gate.submit(lab.bundle, lab.manifest)
    lab.evidence.add_raw("other", "t", b"unrelated", authority=lab.ea)
    current = gate.verify_current("t", "m")
    assert (
        current.admission == saved
        and current.current_head_seq == saved.receipt.evidence_head_seq + 1
    )
    resolved = lab.bundle.cutoff + timedelta(seconds=1)
    lab.book.resolve(
        OutcomeBundle(
            tenant_id="t",
            mission_id="m",
            forecast_sha256=saved.receipt.forecast_sha256,
            outcomes=(ResolvedOutcome(case_id="one", outcome=1, resolved_at=resolved),),
        ),
        authority=lab.ra,
        now=resolved,
    )
    lab.evidence.retract("source", "t", authority=lab.ea)
    assert gate.historical("t", "m") == saved
    with pytest.raises(EvidenceDenied):
        gate.verify_current("t", "m")
    with pytest.raises(AdmissionMissing):
        gate.historical("other", "m")


def test_one_semantic_replay_and_two_integrity_checks_share_backend(lab, monkeypatch):
    calls = []
    verified, replay = lab.evidence._verified_rows, lab.evidence._replay

    def checked(db, tenant):
        calls.append(("bytes", db.info.backend_pid))
        return verified(db, tenant)

    def applied(tenant, rows):
        calls.append(("semantic", None))
        return replay(tenant, rows)

    monkeypatch.setattr(lab.evidence, "_verified_rows", checked)
    monkeypatch.setattr(lab.evidence, "_replay", applied)
    lab.gate.submit(lab.bundle, lab.manifest)
    assert [k for k, _ in calls] == ["bytes", "semantic", "bytes"]
    assert calls[0] == calls[-1]


@pytest.mark.parametrize("ephemeral", [True, False])
def test_no_backfill_or_admission_from_existing_forecast(lab, ephemeral):
    if ephemeral:
        lab.opened(gate_type=SourceGate).submit(lab.bundle, lab.manifest)
    else:
        assert lab.book.submit(lab.bundle, authority=lab.sa, now=NOW) == lab.book.submit(
            lab.bundle, authority=lab.sa, now=NOW
        )
    with pytest.raises(AdmissionMissing):
        lab.opened().historical("t", "m")
    with pytest.raises(ForecastBookConflict):
        lab.gate.submit(lab.bundle, lab.manifest)


def test_concurrent_same_identity_one_admission(lab):
    def submit(name):
        try:
            return lab.gate.submit(
                lab.bundle.model_copy(update={"baseline_name": name}), lab.manifest
            )
        except ForecastBookConflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        decisions = list(pool.map(submit, ("h1", "h2")))
    assert decisions.count(None) == 1
    assert lab.gate.historical("t", "m") in decisions


@pytest.mark.parametrize("verb", ["UPDATE", "DELETE", "TRUNCATE"])
def test_normal_dml_cannot_change_admissions(lab, verb):
    decision = lab.gate.submit(lab.bundle, lab.manifest)
    statements = {
        "UPDATE": "UPDATE {} SET version=version",
        "DELETE": "DELETE FROM {}",
        "TRUNCATE": "TRUNCATE {}",
    }
    with pytest.raises(psycopg.Error), lab.config.connect() as db:
        db.execute(sql.SQL(statements[verb]).format(lab.gate._table))
    assert lab.gate.historical("t", "m") == decision


@pytest.mark.parametrize("change", ["column", "guard", "check", "foreign_key"])
def test_reopen_rejects_modified_installed_shape(lab, change):
    with lab.config.connect() as db:
        if change == "column":
            db.execute(sql.SQL("ALTER TABLE {} ADD COLUMN unexpected int").format(lab.gate._table))
        elif change == "guard":
            db.execute(sql.SQL("ALTER TABLE {} DISABLE TRIGGER immutable").format(lab.gate._table))
        else:
            name = db.execute(
                "SELECT conname FROM pg_constraint WHERE conrelid=to_regclass(%s) "
                "AND contype=%s ORDER BY oid LIMIT 1",
                (lab.schema + ".source_admissions_v1", "c" if change == "check" else "f"),
            ).fetchone()[0]
            db.execute(
                sql.SQL("ALTER TABLE {} DROP CONSTRAINT {}").format(
                    lab.gate._table, sql.Identifier(name)
                )
            )
    with pytest.raises(PostgresScopeError):
        lab.opened()


@pytest.mark.parametrize(
    "fault",
    ["table_grant", "column_grant", "default", "force_rls", "many_columns", "many_checks"],
)
def test_reopen_rejects_admission_catalog_drift_without_repair(lab, fault):
    table = lab.gate._table
    with lab.config.connect() as db:
        if fault == "table_grant":
            db.execute(sql.SQL("GRANT SELECT ON {} TO PUBLIC").format(table))
        elif fault == "column_grant":
            db.execute(sql.SQL("GRANT SELECT (tenant) ON {} TO PUBLIC").format(table))
        elif fault == "default":
            db.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN tenant SET DEFAULT 'x'").format(table))
        elif fault == "force_rls":
            db.execute(sql.SQL("ALTER TABLE {} FORCE ROW LEVEL SECURITY").format(table))
        elif fault == "many_columns":
            for number in range(16):
                db.execute(
                    sql.SQL("ALTER TABLE {} ADD COLUMN {} text").format(
                        table, sql.Identifier("injected_" + str(number))
                    )
                )
        else:
            for number in range(16):
                db.execute(
                    sql.SQL("ALTER TABLE {} ADD CONSTRAINT {} CHECK(length(tenant)>0)").format(
                        table, sql.Identifier("injected_" + str(number))
                    )
                )
    with pytest.raises(PostgresScopeError, match="admission"):
        lab.opened()
    with lab.config.connect() as db:
        relation = db.execute(
            "SELECT to_regclass(%s)", (lab.schema + ".source_admissions_v1",)
        ).fetchone()
        assert relation is not None and relation[0] is not None


def test_reopen_rejection_preserves_existing_admission(lab):
    decision = lab.gate.submit(lab.bundle, lab.manifest)
    with lab.config.connect() as db:
        db.execute(sql.SQL("GRANT SELECT (tenant) ON {} TO PUBLIC").format(lab.gate._table))
    with pytest.raises(PostgresScopeError, match="admission"):
        lab.opened()
    assert lab.gate.historical("t", "m") == decision


@pytest.mark.parametrize("drift", ["guard_columns", "extra_unique_index", "extra_plain_index"])
def test_reopen_checks_guard_coverage_and_exact_primary_index(lab, drift):
    with lab.config.connect() as db:
        if drift == "guard_columns":
            db.execute(sql.SQL("DROP TRIGGER immutable ON {}").format(lab.gate._table))
            db.execute(
                sql.SQL(
                    "CREATE TRIGGER immutable BEFORE UPDATE OF version OR DELETE OR TRUNCATE "
                    "ON {} FOR EACH STATEMENT EXECUTE FUNCTION {}()"
                ).format(
                    lab.gate._table, sql.Identifier(lab.schema, "source_admissions_v1_immutable")
                )
            )
        elif drift == "extra_unique_index":
            db.execute(
                sql.SQL("CREATE UNIQUE INDEX one_per_tenant ON {} (tenant)").format(lab.gate._table)
            )
        else:
            db.execute(
                sql.SQL("CREATE INDEX extra_mission ON {} (mission)").format(lab.gate._table)
            )
    with pytest.raises(PostgresScopeError, match="write guard|table shape"):
        lab.opened()


def test_canonical_reopen_accepts_multiple_missions_for_one_tenant(lab, monkeypatch):
    import zero_day.durable_source_gate as durable

    monkeypatch.setattr(durable, "MAX_ADMISSIONS", 2)
    reopened = lab.opened()
    first = reopened.submit(lab.bundle, lab.manifest)
    # Same-length mission IDs, identical evidence head and identical clock instant.
    exact_total = 2 * len(_encode(first.receipt)[0].encode())
    monkeypatch.setattr(durable, "MAX_TENANT_BYTES", exact_total)
    another = lab.bundle.model_copy(update={"mission_id": "n"})
    second = reopened.submit(another, lab.manifest)
    assert len(_encode(first.receipt)[0]) + len(_encode(second.receipt)[0]) == exact_total
    assert first == reopened.historical("t", "m")
    assert second == reopened.historical("t", "n")


@pytest.mark.parametrize(
    "fault", ["suppress", "late_source", "late_resolution", "changed_receipt", "bad_forecast"]
)
def test_no_receipt_or_forecast_survives_write_side_effect(lab, fault):
    source = lab.evidence.table
    book = lab.book.table
    actions = {
        "suppress": sql.SQL("RETURN NULL;"),
        "late_source": sql.SQL(
            "UPDATE {} SET result=replace(result,'source','sourcx') "
            "WHERE tenant=NEW.tenant AND seq=1; RETURN NEW;"
        ).format(source),
        "late_resolution": sql.SQL(
            "UPDATE {} SET outcomes='[]', outcomes_sha256=repeat('0',64) "
            "WHERE tenant=NEW.tenant AND mission=NEW.mission; RETURN NEW;"
        ).format(book),
        "changed_receipt": sql.SQL("NEW.digest := repeat('0',64); RETURN NEW;"),
        "bad_forecast": sql.SQL(
            "UPDATE {} SET forecast_sha256=repeat('0',64) "
            "WHERE tenant=NEW.tenant AND mission=NEW.mission; RETURN NEW;"
        ).format(book),
    }
    before = fault in ("suppress", "changed_receipt")
    with lab.config.connect() as db:
        fn = sql.Identifier(lab.schema, "fixture_effect")
        db.execute(
            sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS {}").format(
                fn, sql.Literal("BEGIN " + actions[fault].as_string(db) + " END;")
            )
        )
        trigger = (
            "CREATE TRIGGER fixture BEFORE INSERT ON {} FOR EACH ROW EXECUTE FUNCTION {}()"
            if before
            else (
                "CREATE CONSTRAINT TRIGGER fixture AFTER INSERT ON {} "
                "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION {}()"
            )
        )
        db.execute(sql.SQL(trigger).format(lab.gate._table, fn))
    with pytest.raises((ForecastBookDenied, SourceGateDenied, EvidenceDenied)):
        lab.gate.submit(lab.bundle, lab.manifest)
    with pytest.raises(ForecastBookMissing):
        lab.book.frozen("t", "m", authority=lab.sa)
    with pytest.raises(AdmissionMissing):
        lab.gate.historical("t", "m")
    assert lab.evidence.get("source", "t").version == 3


def test_committed_legacy_forecast_cannot_receive_an_extra_admission_during_insert(lab):
    legacy = lab.bundle.model_copy(update={"mission_id": "legacy"})
    legacy_digest = lab.book.submit(legacy, authority=lab.sa, now=NOW)
    from zero_day.source_gate import GuardedForecastReceipt

    with lab.config.connect() as db:
        seq, head = db.execute(
            sql.SQL("SELECT last_seq,last_hash FROM {} WHERE tenant='t'").format(
                lab.evidence.head_table
            )
        ).fetchone()
        extra = GuardedForecastReceipt(
            scope=lab.gate.scope,
            tenant_id="t",
            mission_id="legacy",
            manifest=lab.manifest,
            manifest_sha256=lab.manifest.sha256(),
            forecast_sha256=legacy_digest,
            evidence_head_seq=seq,
            evidence_head_sha256=head,
            admitted_at=NOW,
        )
        encoded, digest = _encode(extra)
        fn = sql.Identifier(lab.schema, "extra_fixture")
        body = (
            sql.SQL("BEGIN INSERT INTO {} VALUES ('t','legacy',1,{},{}); RETURN NEW; END;")
            .format(lab.gate._table, sql.Literal(encoded), sql.Literal(digest))
            .as_string(db)
        )
        db.execute(
            sql.SQL("CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS {}").format(
                fn, sql.Literal(body)
            )
        )
        db.execute(
            sql.SQL(
                "CREATE TRIGGER extra AFTER INSERT ON {} FOR EACH ROW "
                "WHEN (NEW.mission='m') EXECUTE FUNCTION {}()"
            ).format(lab.gate._table, fn)
        )
    with pytest.raises(SourceGateDenied, match="inventory"):
        lab.gate.submit(lab.bundle, lab.manifest)
    for mission in ("m", "legacy"):
        with pytest.raises(AdmissionMissing):
            lab.gate.historical("t", mission)
    assert lab.book.frozen("t", "legacy", authority=lab.sa) == legacy


def test_wrong_current_anchor_denies_even_when_current_refs_remain_live(lab, monkeypatch):
    decision = lab.gate.submit(lab.bundle, lab.manifest)
    wrong = decision.receipt.model_copy(update={"evidence_head_sha256": "f" * 64})
    substitute = decision.model_copy(
        update={"receipt": wrong, "admission_sha256": _encode(wrong)[1]}
    )
    monkeypatch.setattr(lab.gate, "_read_pair", lambda *args: substitute)
    with pytest.raises(SourceGateDenied, match="anchor"):
        lab.gate.verify_current("t", "m")


def test_tenant_byte_capacity_rolls_back_new_forecast_and_preserves_prior_receipt(lab, monkeypatch):
    import zero_day.durable_source_gate as durable

    first = lab.gate.submit(lab.bundle, lab.manifest)
    monkeypatch.setattr(durable, "MAX_TENANT_BYTES", len(_encode(first.receipt)[0]))
    second = lab.bundle.model_copy(update={"mission_id": "n"})
    with pytest.raises(SourceGateDenied, match="capacity"):
        lab.gate.submit(second, lab.manifest)
    assert lab.gate.historical("t", "m") == first
    with pytest.raises(ForecastBookMissing):
        lab.book.frozen("t", "n", authority=lab.sa)


@pytest.mark.parametrize("first", ["retract", "freeze"])
def test_durable_freeze_and_retraction_both_serial_orders(lab, monkeypatch, first):
    import threading
    import time

    other_token = EvidenceAuthority()
    retractor = PostgresEvidenceLedger(lab.config, schema=lab.schema, authority=other_token)
    first_locked, second_attempt, release = threading.Event(), threading.Event(), threading.Event()
    pids = {}

    def observe(name, evidence):
        original = evidence._lock_tenant

        def lock(db, tenant):
            first_call = name not in pids
            if first_call:
                pids[name] = db.info.backend_pid
                if first != name:
                    second_attempt.set()
            original(db, tenant)
            if first_call and name == first:
                first_locked.set()
                assert release.wait(10)

        monkeypatch.setattr(evidence, "_lock_tenant", lock)

    observe("retract", retractor)
    observe("freeze", lab.evidence)
    actions = {
        "retract": lambda: retractor.retract("source", "t", authority=other_token),
        "freeze": lambda: lab.gate.submit(lab.bundle, lab.manifest),
    }
    second = "retract" if first == "freeze" else "freeze"
    with lab.config.connect() as observer, ThreadPoolExecutor(max_workers=2) as pool:
        try:
            initial = pool.submit(actions[first])
            assert first_locked.wait(5)
            following = pool.submit(actions[second])
            assert second_attempt.wait(5)
            until = time.monotonic() + 3
            while time.monotonic() < until:
                if (
                    pids[first]
                    in observer.execute("SELECT pg_blocking_pids(%s)", (pids[second],)).fetchone()[
                        0
                    ]
                ):
                    break
                time.sleep(0.01)
            else:
                pytest.fail("second backend never waited for first")
        finally:
            release.set()
        result = initial.result(timeout=10)
        if first == "freeze":
            following.result(timeout=10)
            assert lab.gate.historical("t", "m") == result
            with pytest.raises(EvidenceDenied):
                lab.gate.verify_current("t", "m")
        else:
            with pytest.raises(EvidenceDenied):
                following.result(timeout=10)
            with pytest.raises(AdmissionMissing):
                lab.gate.historical("t", "m")


def test_rejects_prior_receipt_substitution_with_same_row_count_and_lengths(lab, monkeypatch):
    prior = lab.gate.submit(lab.bundle, lab.manifest)
    changed = prior.receipt.model_copy(update={"evidence_head_sha256": "f" * 64})
    encoded, digest = _encode(changed)
    assert len(encoded) == len(_encode(prior.receipt)[0])
    original = lab.gate._rows

    def read(db, tenant, mission=None, *, reserve_bytes=0):
        rows, total = original(db, tenant, mission, reserve_bytes=reserve_bytes)
        if "n" in rows:
            rows["m"] = digest, changed
        return rows, total

    monkeypatch.setattr(lab.gate, "_rows", read)
    with pytest.raises(SourceGateDenied, match="inventory"):
        lab.gate.submit(lab.bundle.model_copy(update={"mission_id": "n"}), lab.manifest)
    assert lab.gate.historical("t", "m") == prior
    with pytest.raises(AdmissionMissing):
        lab.gate.historical("t", "n")
    with pytest.raises(ForecastBookMissing):
        lab.book.frozen("t", "n", authority=lab.sa)


def test_concurrent_additive_install_over_populated_forecast_book(lab):
    schema = "genesis_" + uuid4().hex
    ea, sa = EvidenceAuthority(), SubmissionAuthority()
    evidence = PostgresEvidenceLedger(lab.config, schema=schema, authority=ea)
    book = PostgresForecastBook(
        lab.config,
        schema=schema,
        submission_authority=sa,
        resolution_authority=ResolutionAuthority(),
        scoring_authority=ScoringAuthority(),
    )
    initial = book.submit(lab.bundle, authority=sa, now=NOW)
    with lab.config.connect() as db:
        assert db.execute(
            "SELECT to_regclass(%s)", (schema + ".source_admissions_v1",)
        ).fetchone() == (None,)

    def opened(_):
        return DurableSourceGate(
            evidence, book, evidence_authority=ea, submission_authority=sa, clock=lambda: NOW
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        gates = list(pool.map(opened, range(2)))
    for gate in gates:
        with pytest.raises(AdmissionMissing):
            gate.historical("t", "m")
    assert book.submit(lab.bundle, authority=sa, now=NOW) == initial
