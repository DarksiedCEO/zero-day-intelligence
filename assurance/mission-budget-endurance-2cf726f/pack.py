"""Package complete public synthetic endurance outputs with stable ZIP metadata."""

import hashlib
import json
import stat
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "artifacts" / "mission-budget-endurance-2cf726f"
HERE = Path(__file__).resolve().parent


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    target = HERE / "raw.zip"
    manifest_path = HERE / "manifest.json"
    if target.exists() or manifest_path.exists():
        raise SystemExit("refusing to overwrite endurance packet")
    entries = sorted(path for path in SOURCE.rglob("*") if path.is_file() or path.is_symlink())
    if any(path.is_symlink() or not path.is_file() for path in entries):
        raise ValueError("only regular files may enter the evidence archive")
    files: dict[str, dict[str, int | str]] = {}
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9, allowZip64=False) as archive:
        for path in entries:
            name = path.relative_to(SOURCE).as_posix()
            data = path.read_bytes()
            if not name or name.startswith("/") or ".." in Path(name).parts:
                raise ValueError("unsafe evidence path")
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o444) << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED,
                             compresslevel=9)
            files[name] = {"bytes": len(data), "sha256": sha(data)}
    manifest = {"purpose": "COMPLETE_PUBLIC_SYNTHETIC_BUDGET_ENDURANCE_CAPTURE",
                "qualification": "HELD", "producer_commit":
                "2cf726f16d3fdfd261cf382f48f720b6496fb1a2",
                "auditor_source_sha256":
                "3d7311ae937ca50530baab27db1de485b89922748831bb2e4496b56295b86f90",
                "archive_sha256": sha(target.read_bytes()),
                "archive_bytes": target.stat().st_size,
                "files": files}
    manifest_path.write_text(json.dumps(manifest, sort_keys=True,
                                        separators=(",", ":")) + "\n")
    print(json.dumps({"files": len(files), "archive_bytes": manifest["archive_bytes"],
                      "archive_sha256": manifest["archive_sha256"]}, sort_keys=True))


if __name__ == "__main__":
    main()
