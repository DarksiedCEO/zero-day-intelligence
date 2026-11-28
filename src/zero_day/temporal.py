"""Exact UTC instant ordering over the complete aware datetime range."""

from datetime import datetime, timedelta


def instant_microseconds(value: datetime) -> int:
    """Return an integer timeline coordinate without constructing a UTC datetime."""
    if not isinstance(value, datetime):
        raise ValueError("aware datetime required")
    offset = value.utcoffset()
    if offset is None:
        raise ValueError("aware datetime required")
    local = (
        ((value.toordinal() * 24 + value.hour) * 60 + value.minute) * 60 + value.second
    ) * 1_000_000 + value.microsecond
    return local - offset // timedelta(microseconds=1)
