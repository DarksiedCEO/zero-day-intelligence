"""Prove the native profile packet rejects corruption and a missing launch."""

import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("sqlite314_native_packet", HERE / "verify.py")
if spec is None or spec.loader is None:
    raise RuntimeError("packet verifier unavailable")
verifier = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = verifier
spec.loader.exec_module(verifier)


def denied() -> bool:
    try:
        verifier.verify()
    except (ValueError, KeyError, zipfile.BadZipFile):
        return True
    return False


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="genesis-sqlite314-negative-") as temp:
        folder = Path(temp)
        for name in ("manifest.json", "raw.zip"):
            shutil.copy2(HERE / name, folder / name)
        verifier.HERE = folder  # type: ignore[attr-defined]
        with (folder / "raw.zip").open("ab") as stream:
            stream.write(b"damage")
        if not denied():
            raise RuntimeError("damaged archive passed")

        original = json.loads((HERE / "manifest.json").read_bytes())
        removed = "fuzz/checks/12.json"
        with zipfile.ZipFile(HERE / "raw.zip") as source, zipfile.ZipFile(
            folder / "rebuilt.zip", "w", compression=zipfile.ZIP_DEFLATED,
            compresslevel=9
        ) as target:
            for entry in source.infolist():
                if entry.filename != removed:
                    target.writestr(entry, source.read(entry))
        (folder / "rebuilt.zip").replace(folder / "raw.zip")
        original["files"].pop(removed)
        original["archive_bytes"] = (folder / "raw.zip").stat().st_size
        original["archive_sha256"] = hashlib.sha256((folder / "raw.zip").read_bytes()).hexdigest()
        (folder / "manifest.json").write_text(
            json.dumps(original, sort_keys=True, separators=(",", ":")) + "\n"
        )
        if not denied():
            raise RuntimeError("missing final sandbox launch passed")
    print("2/2 native profile packet damage controls rejected")


if __name__ == "__main__":
    main()
