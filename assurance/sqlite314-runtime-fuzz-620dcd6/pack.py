"""Preserve the failed, healthy and bounded native SQLite 3.14 profiles."""

import hashlib
import json
import stat
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCES = {
    "design": ROOT / "artifacts/sqlite314-runtime-closure-design",
    "healthy": ROOT / "artifacts/sqlite314-runtime-closure-smoke",
    "first-attempt": ROOT / "artifacts/sqlite314-runtime-closure-fuzz",
    "fuzz": ROOT / "artifacts/sqlite314-runtime-closure-fuzz-rebound",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    archive_path = HERE / "raw.zip"
    manifest_path = HERE / "manifest.json"
    if archive_path.exists() or manifest_path.exists():
        raise SystemExit("refusing to overwrite native fuzz packet")
    files: dict[str, dict[str, int | str]] = {}
    with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9, allowZip64=False) as archive:
        for group, source in SOURCES.items():
            entries = sorted(path for path in source.rglob("*")
                             if path.is_file() or path.is_symlink())
            if any(path.is_symlink() or not path.is_file() for path in entries):
                raise ValueError("only regular public evidence files may be archived")
            for path in entries:
                name = group + "/" + path.relative_to(source).as_posix()
                data = path.read_bytes()
                info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o444) << 16
                archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED,
                                 compresslevel=9)
                files[name] = {"bytes": len(data), "sha256": sha(data)}
    manifest = {"purpose": "NATIVE_SQLITE314_EXACT_FILE_PROFILE_FUZZ",
                "qualification": "HELD", "original_default_profile": "BLOCKED",
                "canonical_auditor_commit": "620dcd604e68660bc3c0128afd10805e51fd0d6c",
                "archive_sha256": sha(archive_path.read_bytes()),
                "archive_bytes": archive_path.stat().st_size,
                "files": files}
    manifest_path.write_text(json.dumps(manifest, sort_keys=True,
                                        separators=(",", ":")) + "\n")
    print(json.dumps({"files": len(files), "archive_bytes": manifest["archive_bytes"],
                      "archive_sha256": manifest["archive_sha256"]}, sort_keys=True))


if __name__ == "__main__":
    main()
