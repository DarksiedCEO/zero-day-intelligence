"""Closed public synthetic document admission."""

import hashlib
import json
import traceback
from datetime import datetime, timedelta, tzinfo

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from zero_day.source_import import SourceImportDenied, parse_source


class _HostileTimezone(tzinfo):
    def utcoffset(self, value: datetime | None) -> timedelta | None:
        raise RuntimeError("SENSITIVE_CLOCK_MARKER")

    def dst(self, value: datetime | None) -> timedelta | None:
        return None

    def tzname(self, value: datetime | None) -> str | None:
        return None


@pytest.mark.parametrize("fault", ["callback", "timezone"])
def test_import_clock_denial_hides_caller_exception(fault: str) -> None:
    from zero_day.source_import import SourceImporter

    class Ledger:
        def validate_authority(self, authority: object) -> None:
            pass

    importer = object.__new__(SourceImporter)
    importer._ledger = Ledger()
    importer._last_time = None

    def callback() -> datetime:
        raise RuntimeError("SENSITIVE_CLOCK_MARKER")

    importer._clock = (
        callback if fault == "callback"
        else lambda: datetime(2026, 11, 29, tzinfo=_HostileTimezone())
    )
    raw = source()
    with pytest.raises(SourceImportDenied) as captured:
        importer._prepare(
            "record", "tenant", "observation", raw, hashlib.sha256(raw).hexdigest(),
            authority=object(),
        )
    assert str(captured.value) in {
        "trusted clock unavailable", "invalid import contract or trusted clock",
    }
    assert captured.value.__cause__ is None
    assert "SENSITIVE_CLOCK_MARKER" not in "".join(traceback.format_exception(captured.value))


def source(**changes):
    value = dict(
        format_version=1,
        synthetic=True,
        statement="naïve forecast",
        value=0.6,
        baseline_probability=0.5,
    )
    value.update(changes)
    return json.dumps(value, ensure_ascii=False).encode()


def test_exact_bytes():
    raw = source()
    parsed = parse_source(raw, hashlib.sha256(raw).hexdigest())
    assert parsed.statement == "naïve forecast"
    assert parsed.value == 0.6


@settings(max_examples=500, deadline=None)
@given(
    operation=st.sampled_from(("replace", "insert", "delete")),
    position=st.integers(min_value=0, max_value=65535),
    payload=st.binary(min_size=1, max_size=8),
)
def test_mutated_public_document_has_only_admit_or_deny_outcomes(
    operation: str, position: int, payload: bytes
) -> None:
    raw = source()
    index = position % len(raw)
    if operation == "replace":
        raw = raw[:index] + payload + raw[index + 1:]
    elif operation == "insert":
        raw = raw[:index] + payload + raw[index:]
    else:
        raw = raw[:index] + raw[index + 1:]
    try:
        admitted = parse_source(raw, hashlib.sha256(raw).hexdigest())
    except SourceImportDenied:
        return
    assert 0 <= admitted.value <= 1
    assert 0 <= admitted.baseline_probability <= 1
    assert 1 <= len(admitted.statement) <= 4096


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"\xff",
        b"{}",
        b'{"a":1,"a":2}',
        b"NaN",
        b"[" * 1000,
        source(value=True),
        source(format_version=True),
        source(synthetic=1),
        source(value=float("nan")),
        source(value=2),
        source(baseline_probability="0.5"),
        source(observed_at="2000-01-01"),
        source(statement="x" * 4097),
        source().replace("naïve forecast".encode(), b"\\ud800"),
        b" " * 65537,
    ],
)
def test_bad_source(raw):
    with pytest.raises(SourceImportDenied):
        parse_source(raw, hashlib.sha256(raw).hexdigest())


def test_hash_mismatch():
    with pytest.raises(SourceImportDenied):
        parse_source(source(), "0" * 64)


@pytest.mark.parametrize("value", [0, 1, 0.0, 1.0])
def test_numeric_endpoints(value):
    raw = source(value=value, baseline_probability=value)
    assert parse_source(raw, hashlib.sha256(raw).hexdigest()).value == value


def test_exact_cap_and_whitespace_change():
    raw = source()
    padded = raw + b" " * (65536 - len(raw))
    assert parse_source(padded, hashlib.sha256(padded).hexdigest()).value == 0.6
    with pytest.raises(SourceImportDenied):
        parse_source(padded, hashlib.sha256(raw).hexdigest())


@pytest.mark.parametrize(
    "raw",
    [
        source(baseline_probability=True),
        source(format_version=1.0),
        source(synthetic="true"),
        source(value=None),
        source(value=[]),
        source(value={}),
        source(baseline_probability=-0.1),
        source().replace(b"0.6", b"1e999"),
        source().replace(b"0.6", b"Infinity"),
        source().replace(b"0.6", b"-Infinity"),
        source().replace(b'"format_version": 1', b'"format_version": 1,"format_version":1'),
    ],
)
def test_more_hostile_documents(raw):
    with pytest.raises(SourceImportDenied):
        parse_source(raw, hashlib.sha256(raw).hexdigest())


@pytest.mark.parametrize("field", ["value", "baseline_probability"])
@pytest.mark.parametrize(
    "token",
    [
        "1.00000000000000000000000000000000001",
        "-1e-9999",
        "1e9999999999999999999999999999999",
        "9" * 5000,
    ],
)
def test_exact_probability_domain_before_rounding(field, token):
    original = b"0.6" if field == "value" else b"0.5"
    raw = source().replace(original, token.encode())
    with pytest.raises(SourceImportDenied):
        parse_source(raw, hashlib.sha256(raw).hexdigest())


@pytest.mark.parametrize(
    "raw", [b'{"x":{}}', b'{"x":[]}', b'{"x":' + b"[" * 32760 + b"0" + b"]" * 32760 + b"}"]
)
def test_nested_containers_denied_before_decoder(raw, monkeypatch):
    import zero_day.source_import as importer

    def forbidden(*args, **kwargs):
        pytest.fail("nested container reached recursive decoder")

    monkeypatch.setattr(importer.json, "loads", forbidden)
    raw += b" " * (65536 - len(raw))
    with pytest.raises(SourceImportDenied):
        parse_source(raw, hashlib.sha256(raw).hexdigest())


def test_flat_guard_preserves_escaped_brackets_quotes_and_multibyte():
    raw = source(statement='naïve [quoted] {text} "a\\b"')
    parsed = parse_source(raw, hashlib.sha256(raw).hexdigest())
    assert parsed.statement == 'naïve [quoted] {text} "a\\b"'


@pytest.mark.parametrize("field", ["value", "baseline_probability"])
@pytest.mark.parametrize(
    "token,rounded", [("0.999999999999999999999999999999", 1.0), ("1e-9999", 0.0)]
)
def test_exact_inside_probability_converts_after_validation(field, token, rounded):
    original = b"0.6" if field == "value" else b"0.5"
    raw = source().replace(original, token.encode())
    parsed = parse_source(raw, hashlib.sha256(raw).hexdigest())
    assert getattr(parsed, field) == rounded
