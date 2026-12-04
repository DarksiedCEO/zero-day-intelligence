"""Package exact raw receipts from the corrected pinned auditor mutation run."""

import hashlib
import json
import shutil
import stat
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = ROOT / "artifacts" / "mission-budget-audit-mutations-4e936b"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    for name in ("run.py", "catalog.json"):
        if (HERE / name).exists():
            raise SystemExit("refusing to overwrite packet input")
        shutil.copyfile(SOURCE / name, HERE / name)
    archive_path = HERE / "raw.zip"
    manifest_path = HERE / "manifest.json"
    if archive_path.exists() or manifest_path.exists():
        raise SystemExit("refusing to overwrite packet")
    entries = sorted(path for path in (SOURCE / "round-1").rglob("*")
                     if path.is_file() or path.is_symlink())
    if any(path.is_symlink() or not path.is_file() for path in entries):
        raise ValueError("only regular evidence files are allowed")
    files: dict[str, dict[str, int | str]] = {}
    with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9, allowZip64=False) as archive:
        for path in entries:
            name = path.relative_to(SOURCE / "round-1").as_posix()
            data = path.read_bytes()
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o444) << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED,
                             compresslevel=9)
            files[name] = {"bytes": len(data), "sha256": sha(data)}
    manifest = {"purpose": "SAME_TEAM_AUDITOR_MUTATION_CALIBRATION",
                "qualification": "HELD", "archive_sha256": sha(archive_path.read_bytes()),
                "archive_bytes": archive_path.stat().st_size,
                "catalog_sha256": sha((HERE / "catalog.json").read_bytes()),
                "harness_sha256": sha((HERE / "run.py").read_bytes()),
                "files": files}
    manifest_path.write_text(json.dumps(manifest, sort_keys=True,
                                        separators=(",", ":")) + "\n")
    print(json.dumps({"files": len(files), "archive_bytes": manifest["archive_bytes"],
                      "archive_sha256": manifest["archive_sha256"]}, sort_keys=True))


if __name__ == "__main__":
    main()
