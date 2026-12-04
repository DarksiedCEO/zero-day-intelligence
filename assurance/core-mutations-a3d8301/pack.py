"""Preserve the current clean-pin 32-defect core mutation execution."""

import hashlib
import json
import stat
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = ROOT / "artifacts/core-mutations-a3d8301"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    target = HERE / "raw.zip"
    manifest_path = HERE / "manifest.json"
    if target.exists() or manifest_path.exists():
        raise SystemExit("refusing to overwrite mutation packet")
    paths = sorted(path for path in SOURCE.rglob("*")
                   if path.is_file() or path.is_symlink())
    if any(path.is_symlink() or not path.is_file() for path in paths):
        raise ValueError("only regular mutation receipts may be archived")
    files: dict[str, dict[str, str | int]] = {}
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9, allowZip64=False) as archive:
        for path in paths:
            name = path.relative_to(SOURCE).as_posix()
            data = path.read_bytes()
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o444) << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED,
                             compresslevel=9)
            files[name] = {"bytes": len(data), "sha256": sha(data)}
    manifest = {"purpose": "CLEAN_PIN_CORE_MUTATION_CALIBRATION",
                "qualification": "HELD", "commit":
                "a3d830102fd50c687e2b912af17aae0a0e327c15",
                "tree": "a32d18e69502f8e3367ef6510ff757ead9a0a8b3",
                "archive_bytes": target.stat().st_size,
                "archive_sha256": sha(target.read_bytes()), "files": files}
    manifest_path.write_text(json.dumps(manifest, sort_keys=True,
                                        separators=(",", ":")) + "\n")
    print(json.dumps({"files": len(files), "archive_bytes": manifest["archive_bytes"],
                      "archive_sha256": manifest["archive_sha256"]}, sort_keys=True))


if __name__ == "__main__":
    main()
