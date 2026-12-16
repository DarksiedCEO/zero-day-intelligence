"""Failure controls for the hash-pinned hosted PostgreSQL build input."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import tarfile
from pathlib import Path

import pytest


def _bootstrap():
    path = Path(__file__).resolve().parents[1] / "tools/bootstrap_postgres_ci.py"
    spec = importlib.util.spec_from_file_location("bootstrap_postgres_ci_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _archive(path: Path, name: str, *, link: bool = False) -> None:
    with tarfile.open(path, "w:bz2") as out:
        member = tarfile.TarInfo(name)
        if link:
            member.type = tarfile.SYMTYPE
            member.linkname = "../../outside"
            out.addfile(member)
        else:
            data = b"controlled source"
            member.size = len(data)
            out.addfile(member, io.BytesIO(data))


def test_restore_utilities_are_in_pinned_binary_manifest() -> None:
    module = _bootstrap()
    assert {"postgres", "initdb", "pg_ctl", "psql", "pg_dump", "pg_restore"} == set(
        module.BINARIES
    )


def test_source_digest_rejects_modified_archive_before_extraction(tmp_path: Path) -> None:
    module = _bootstrap()
    archive = tmp_path / module.ARCHIVE_NAME
    _archive(archive, "postgresql-18.7/configure")
    with pytest.raises(RuntimeError, match="digest or size mismatch"):
        module.inspect_archive(archive)
    assert not (tmp_path / "postgresql-18.7").exists()


@pytest.mark.parametrize(
    ("member", "link"),
    [
        ("postgresql-18.7/../../outside", False),
        ("postgresql-18.7/poison", True),
    ],
)
def test_signed_but_unsafe_archive_member_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, member: str, link: bool
) -> None:
    module = _bootstrap()
    archive = tmp_path / module.ARCHIVE_NAME
    _archive(archive, member, link=link)
    monkeypatch.setattr(module, "SHA256", hashlib.sha256(archive.read_bytes()).hexdigest())
    with pytest.raises(RuntimeError, match="unsafe PostgreSQL source member"):
        module.inspect_archive(archive)
    assert not (tmp_path / "postgresql-18.7").exists()
