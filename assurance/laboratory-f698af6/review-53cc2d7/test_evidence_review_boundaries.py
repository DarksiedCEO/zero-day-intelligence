"""Offline review regressions for 53cc2d7. No driver or socket access."""
from pathlib import Path
from unittest.mock import Mock

import pytest

from zero_day.contracts import EvidenceState
from zero_day.evidence import EvidenceAuthority, EvidenceLedger, SourceSpan
from zero_day.ledger import canonical
from zero_day.postgres import PostgresConfig, PostgresScopeError
from zero_day.postgres_evidence import (
    EVENT_DIGEST_BYTES,
    MAX_EVENT_BYTES,
    PostgresEvidenceLedger,
)


def retained_store(config):
    authority = EvidenceAuthority()
    store = PostgresEvidenceLedger.__new__(PostgresEvidenceLedger)
    store._PostgresEvidenceLedger__authority = authority
    store.config = config
    return store, authority


@pytest.mark.parametrize("method", ["get", "add_raw"])
def test_scope_error_retains_type(method, monkeypatch):
    config = PostgresConfig(Path("."), Path("."), Path("."), "invalid", "unused", 1, "unused")
    driver = Mock(side_effect=AssertionError("unexpected driver access"))
    monkeypatch.setattr("psycopg.connect", driver)
    store, authority = retained_store(config)
    with pytest.raises(PostgresScopeError):
        config.connect()
    with pytest.raises(PostgresScopeError):
        if method == "get":
            store.get("r", "t")
        else:
            store.add_raw("r", "t", b"text", authority=authority)
    driver.assert_not_called()


def test_in_budget_spans_pass_preflight(monkeypatch):
    store, authority = retained_store(Mock())
    source = b"a" * 1048300
    replay = EvidenceLedger(authority)
    raw = replay.add_raw("r", "t", source, authority=authority)
    replay.transition("r", "t", EvidenceState.PROVENANCE_RESOLVED, authority=authority)
    spans = tuple(
        SourceSpan(source_sha256=raw.source_sha256, start=i, end=len(source),
                   quote=source[i:].decode()) for i in (0, 1)
    )
    target = EvidenceState.SOURCE_REPORTED
    expected = replay.transition("r", "t", target, authority=authority, supporting_spans=spans)
    envelope = dict(version=1, operation="transition", record_id="r", tenant_id="t",
                    target=target.value, supporting_spans=[s.model_dump(mode="json") for s in spans])
    size = (len(canonical(envelope).encode()) + len(canonical(expected.model_dump(mode="json")).encode())
            + EVENT_DIGEST_BYTES)
    assert size == 4194112 < MAX_EVENT_BYTES
    write = Mock(return_value=expected)
    monkeypatch.setattr(store, "_write", write)
    actual = store.transition("r", "t", target, authority=authority, supporting_spans=spans)
    write.assert_called_once()
    assert actual == expected
