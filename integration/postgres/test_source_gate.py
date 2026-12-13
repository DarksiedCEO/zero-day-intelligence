"""Guarded submission using a fresh fixture database and explicit synchronization."""

import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from psycopg import sql

from zero_day.evidence import EvidenceAuthority, EvidenceDenied
from zero_day.forecast_book import (
    CandidateForecast,
    CaseProbability,
    ForecastBookConflict,
    ForecastBookDenied,
    ForecastBookMissing,
    FrozenForecastBundle,
    ResolutionAuthority,
    ScoringAuthority,
    SubmissionAuthority,
    forecast_digest,
)
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.source_gate import ObservationRef, SourceGate, SourceGateDenied, SourceManifest
from zero_day.source_import import SourceImporter

NOW = datetime(2026, 11, 29, 15, 0, 0, 123456, tzinfo=UTC)
RAW = (
    b'{"format_version":1,"synthetic":true,"statement":"public",'
    b'"value":0.8,"baseline_probability":0.5}'
)


@pytest.fixture
def case(pg_config):
    schema = "genesis_" + uuid4().hex
    ea, sa = EvidenceAuthority(), SubmissionAuthority()
    evidence = PostgresEvidenceLedger(pg_config, schema=schema, authority=ea)
    book = PostgresForecastBook(
        pg_config,
        schema=schema,
        submission_authority=sa,
        resolution_authority=ResolutionAuthority(),
        scoring_authority=ScoringAuthority(),
    )
    clock = [NOW]
    gate = SourceGate(
        evidence, book, evidence_authority=ea, submission_authority=sa, clock=lambda: clock[0]
    )
    importer = SourceImporter(evidence, clock=lambda: NOW)
    refs = []
    for identity in ("a", "b"):
        receipt = importer.import_bound_bytes(
            identity, "t", identity, RAW, hashlib.sha256(RAW).hexdigest(), authority=ea
        )
        refs.append(ObservationRef.from_binding(gate.scope, receipt))
    manifest = SourceManifest(refs=tuple(refs))
    baseline = (CaseProbability(case_id="test-case", probability=0.5),)
    bundle = FrozenForecastBundle(
        tenant_id="t",
        mission_id="m",
        forecast_at=NOW,
        cutoff=NOW + timedelta(minutes=1),
        baseline_name="public",
        baseline=baseline,
        candidates=(CandidateForecast(candidate_id="h", predictions=baseline),),
        dataset_sha256=manifest.sha256(),
    )
    return SimpleNamespace(
        evidence=evidence,
        book=book,
        ea=ea,
        sa=sa,
        clock=clock,
        gate=gate,
        manifest=manifest,
        bundle=bundle,
        config=pg_config,
        schema=schema,
    )


def missing(case):
    with pytest.raises(ForecastBookMissing):
        case.book.frozen("t", "m", authority=case.sa)


def test_guarded_freeze_uses_one_connection_and_one_tenant_replay(case, monkeypatch):
    calls = []
    old_evidence = case.evidence._load

    def evidence(db, tenant):
        calls.append(("evidence", db.info.backend_pid))
        return old_evidence(db, tenant)

    monkeypatch.setattr(case.evidence, "_load", evidence)
    old_book = case.book._load

    def book(db, *args, **kwargs):
        assert kwargs["include_outcomes"] is False
        calls.append(("book", db.info.backend_pid))
        return old_book(db, *args, **kwargs)

    monkeypatch.setattr(case.book, "_load", book)
    result = case.gate.submit(case.bundle, case.manifest)
    assert calls[0][0] == "evidence" and sum(op == "evidence" for op, _ in calls) == 1
    assert len({pid for _, pid in calls}) == 1 and any(op == "book" for op, _ in calls)
    assert result.manifest == case.manifest and result.manifest_sha256 == case.bundle.dataset_sha256
    assert result.admitted_at == NOW and result.evidence_head_seq == 8
    with case.config.connect() as db:
        head = db.execute(
            sql.SQL("SELECT last_seq,last_hash FROM {} WHERE tenant=%s").format(
                case.evidence.head_table
            ),
            ("t",),
        ).fetchone()
    assert head == (result.evidence_head_seq, result.evidence_head_sha256)
    assert result.forecast_sha256 == forecast_digest(case.bundle)
    assert result.certification == "HELD" and result.qualification == "UNQUALIFIED_LABORATORY"
    assert case.book.frozen("t", "m", authority=case.sa) == case.bundle
    with pytest.raises(ForecastBookConflict):
        case.gate.submit(case.bundle, case.manifest)


@pytest.mark.parametrize(
    "field",
    ["record_id", "source_sha256", "observation_sha256", "binding_sha256", "observation_id"],
)
def test_forged_reference_with_recomputed_manifest_never_submits(case, field):
    updated = case.manifest.refs[-1].model_copy(
        update={field: "z" if field.endswith("_id") else "0" * 64}
    )
    forged = SourceManifest(refs=(case.manifest.refs[0], updated))
    bundle = case.bundle.model_copy(update={"dataset_sha256": forged.sha256()})
    with pytest.raises((EvidenceDenied, SourceGateDenied)):
        case.gate.submit(bundle, forged)
    missing(case)


def test_refuse_existing_unguarded_forecast_and_preserve_public_submit_idempotency(case):
    assert case.book.submit(case.bundle, authority=case.sa, now=NOW) == forecast_digest(case.bundle)
    assert case.book.submit(case.bundle, authority=case.sa, now=NOW) == forecast_digest(case.bundle)
    with pytest.raises(ForecastBookConflict):
        case.gate.submit(case.bundle, case.manifest)


@pytest.mark.parametrize("field", ["tenant_id", "dataset_sha256", "forecast_at"])
def test_bundle_scope_digest_and_availability(case, field):
    changed = {
        "tenant_id": "other",
        "dataset_sha256": "f" * 64,
        "forecast_at": NOW - timedelta(microseconds=1),
    }
    with pytest.raises(SourceGateDenied):
        case.gate.submit(case.bundle.model_copy(update={field: changed[field]}), case.manifest)
    missing(case)


def test_clock_is_sampled_after_book_and_evidence_locks(case, monkeypatch):
    old = case.book._load

    def after_lock(*args, **kwargs):
        existing = old(*args, **kwargs)
        case.clock[0] = case.bundle.cutoff + timedelta(microseconds=1)
        return existing

    monkeypatch.setattr(case.book, "_load", after_lock)
    with pytest.raises(ForecastBookDenied):
        case.gate.submit(case.bundle, case.manifest)
    missing(case)


def test_book_ack_fault_rolls_back_actual_write(case, monkeypatch):
    original = case.book._submit

    def wrong(*args, **kwargs):
        original(*args, **kwargs)
        return "0" * 64

    monkeypatch.setattr(case.book, "_submit", wrong)
    with pytest.raises(SourceGateDenied):
        case.gate.submit(case.bundle, case.manifest)
    missing(case)


@pytest.mark.parametrize("first", ["retraction", "freeze"])
def test_real_transactions_order_retraction_and_freeze(case, monkeypatch, first):
    other_auth = EvidenceAuthority()
    retractor = PostgresEvidenceLedger(case.config, schema=case.schema, authority=other_auth)
    actors = {"freeze": case.evidence, "retraction": retractor}
    first_locked, second_at_lock, release = threading.Event(), threading.Event(), threading.Event()
    pids = {}

    def arrange(name):
        original = actors[name]._load

        def observed(db, tenant):
            is_first_call = name not in pids
            if is_first_call:
                pids[name] = db.info.backend_pid
                if name != first:
                    second_at_lock.set()
            loaded = original(db, tenant)
            if is_first_call and name == first:
                first_locked.set()
                assert release.wait(2)
            return loaded

        monkeypatch.setattr(actors[name], "_load", observed)

    arrange("retraction")
    arrange("freeze")
    calls = {
        "freeze": lambda: case.gate.submit(case.bundle, case.manifest),
        "retraction": lambda: retractor.retract("a", "t", authority=other_auth),
    }
    second = "freeze" if first == "retraction" else "retraction"
    with case.config.connect() as observer, ThreadPoolExecutor(max_workers=2) as pool:
        try:
            initial = pool.submit(calls[first])
            assert first_locked.wait(2)
            following = pool.submit(calls[second])
            assert second_at_lock.wait(2)
            end = time.monotonic() + 0.8
            while time.monotonic() < end:
                blockers = observer.execute(
                    "SELECT pg_blocking_pids(%s)", (pids[second],)
                ).fetchone()[0]
                if pids[first] in blockers:
                    break
                time.sleep(0.005)
            else:
                pytest.fail("second backend did not demonstrably wait on first")
        finally:
            release.set()
        initial.result(timeout=5)
        if first == "retraction":
            with pytest.raises(EvidenceDenied):
                following.result(timeout=5)
            missing(case)
        else:
            following.result(timeout=5)
            assert case.book.frozen("t", "m", authority=case.sa) == case.bundle
            with pytest.raises(EvidenceDenied):
                case.gate.submit(case.bundle, case.manifest)


@pytest.mark.parametrize(
    "fault", ["evidence_role", "submission_role", "schema", "config", "manifest_scope"]
)
def test_unauthorized_or_misconfigured_gate_precedes_connection_and_clock(case, monkeypatch, fault):
    from dataclasses import replace

    def forbidden(*args, **kwargs):
        pytest.fail("invalid owner, role or request reached storage or clock")

    monkeypatch.setattr(type(case.config), "connect", forbidden)
    if fault == "schema":
        monkeypatch.setattr(case.book, "schema", "genesis_different")
    if fault == "config":
        port = 2 if case.config.port != 2 else 3
        monkeypatch.setattr(case.book, "config", replace(case.config, port=port))
    if fault != "manifest_scope":
        expected = {
            "schema": SourceGateDenied,
            "config": SourceGateDenied,
            "evidence_role": EvidenceDenied,
            "submission_role": ForecastBookDenied,
        }[fault]
        with pytest.raises(expected):
            SourceGate(
                case.evidence,
                case.book,
                evidence_authority=EvidenceAuthority() if fault == "evidence_role" else case.ea,
                submission_authority=SubmissionAuthority()
                if fault == "submission_role"
                else case.sa,
                clock=forbidden,
            )
        return
    scope = case.gate.scope.model_copy(update={"lab_id": "different"})
    wrong = SourceManifest(
        refs=tuple(r.model_copy(update={"scope": scope}) for r in case.manifest.refs)
    )
    with pytest.raises(SourceGateDenied):
        case.gate.submit(case.bundle.model_copy(update={"dataset_sha256": wrong.sha256()}), wrong)


@pytest.mark.parametrize("clock", [lambda: datetime(2026, 11, 29), lambda: None])
def test_bad_clock_leaves_no_forecast(case, clock):
    gate = SourceGate(
        case.evidence,
        case.book,
        evidence_authority=case.ea,
        submission_authority=case.sa,
        clock=clock,
    )
    with pytest.raises(SourceGateDenied):
        gate.submit(case.bundle, case.manifest)
    missing(case)


def test_identifier_boundary_matches_owned_server_and_rejects_both_overlength_names(pg_config):
    from zero_day.postgres import PostgresLedger, PostgresScopeError

    # Different tests can share a fresh server: use a unique 63-byte legal name.
    valid = "genesis_" + uuid4().hex + "a" * 23
    assert len(valid.encode("ascii")) == 63
    with pg_config.connect() as db:
        assert int(db.execute("SHOW max_identifier_length").fetchone()[0]) == 63
    PostgresLedger(pg_config, schema=valid)
    for name in (valid + "x", valid + "y"):
        with pytest.raises(PostgresScopeError):
            PostgresLedger(pg_config, schema=name)
    with pg_config.connect() as db:
        row = db.execute(
            "SELECT nspname::text FROM pg_namespace WHERE nspname::text=%s", (valid,)
        ).fetchone()
    assert row == (valid,)


def test_sibling_database_ref_refused_with_identical_logical_binding(case):
    from dataclasses import replace

    db_name = "genesis_lab_gate_" + uuid4().hex
    sibling = replace(case.config, database=db_name)
    with case.config.connect() as admin:
        admin.autocommit = True
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name)))
    try:
        sibling_evidence = PostgresEvidenceLedger(sibling, schema=case.schema, authority=case.ea)
        sibling_book = PostgresForecastBook(
            sibling,
            schema=case.schema,
            submission_authority=case.sa,
            resolution_authority=ResolutionAuthority(),
            scoring_authority=ScoringAuthority(),
        )
        sibling_gate = SourceGate(
            sibling_evidence,
            sibling_book,
            evidence_authority=case.ea,
            submission_authority=case.sa,
            clock=lambda: NOW,
        )
        importer = SourceImporter(sibling_evidence, clock=lambda: NOW)
        refs = []
        for name in ("a", "b"):
            bound = importer.import_bound_bytes(
                name, "t", name, RAW, hashlib.sha256(RAW).hexdigest(), authority=case.ea
            )
            assert bound == case.evidence.historical_binding(name, "t", authority=case.ea)
            refs.append(ObservationRef.from_binding(sibling_gate.scope, bound))
        local = SourceManifest(refs=tuple(refs))
        case.evidence.retract("a", "t", authority=case.ea)
        with pytest.raises(SourceGateDenied):
            sibling_gate.submit(case.bundle, case.manifest)
        with pytest.raises(ForecastBookMissing):
            sibling_book.frozen("t", "m", authority=case.sa)
        accepted = sibling_gate.submit(
            case.bundle.model_copy(update={"dataset_sha256": local.sha256()}), local
        )
        assert accepted.scope.database == db_name
        assert accepted.manifest_sha256 != case.manifest.sha256()
    finally:
        with case.config.connect() as admin:
            admin.autocommit = True
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(db_name)))


def test_final_actual_insert_before_canonical_lookup_cannot_receive_guarded_receipt(
    case, monkeypatch
):
    original = case.book._submit

    def insert_before_final_lookup(bundle, *, authority, now, connection, require_fresh=False):
        assert connection is not None and require_fresh is True
        # A real matching row now exists on the still-uncommitted transaction.
        original(bundle, authority=authority, now=now, connection=connection)
        return original(
            bundle, authority=authority, now=now, connection=connection, require_fresh=require_fresh
        )

    monkeypatch.setattr(case.book, "_submit", insert_before_final_lookup)
    with pytest.raises(ForecastBookConflict):
        case.gate.submit(case.bundle, case.manifest)
    missing(case)


def test_expired_source_ref_is_refused_at_exact_boundary(case):
    original = case.evidence.historical_binding("a", "t", authority=case.ea)
    assert case.evidence.verify_current_binding("t", original, authority=case.ea) == original

    # Expiry time is sampled by a trusted ledger, independently of the gate clock.
    expirer = PostgresEvidenceLedger(
        case.config, schema=case.schema, authority=case.ea, clock=lambda: case.clock[0]
    )
    assert expirer.expire("a", "t", NOW, authority=case.ea).state.value == "STALE"

    with pytest.raises(EvidenceDenied):
        case.gate.submit(case.bundle, case.manifest)
    missing(case)
