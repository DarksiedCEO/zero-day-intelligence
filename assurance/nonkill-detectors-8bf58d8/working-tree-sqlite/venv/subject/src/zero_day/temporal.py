"""Exact UTC instant ordering over the complete aware datetime range."""

from datetime import datetime, timedelta
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime


def lossless_json_datetime(value: datetime) -> datetime:
    """Admit only offsets represented exactly by the legacy JSON serializer.

    Ordering itself supports every aware instant, including UTC overflow. Keeping
    minute offsets preserves that supported range without truncating seconds.
    Consumers needing second offsets can normalize to representable UTC first.
    """
    offset = value.utcoffset()
    if offset is None or offset % timedelta(minutes=1):
        raise ValueError("timestamp offset must be whole minutes for lossless JSON")
    return value


type LosslessAwareDatetime = Annotated[AwareDatetime, AfterValidator(lossless_json_datetime)]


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
