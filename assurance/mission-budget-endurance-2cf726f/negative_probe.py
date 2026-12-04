"""Prove the packet verifier rejects damage and a coherent missing receipt."""

import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("endurance_packet_verifier", HERE / "verify.py")
if spec is None or spec.loader is None:
    raise RuntimeError("verifier module unavailable")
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
    with tempfile.TemporaryDirectory(prefix="genesis-endurance-negative-") as temp:
        folder = Path(temp)
        shutil.copy2(HERE / "manifest.json", folder / "manifest.json")
        shutil.copy2(HERE / "raw.zip", folder / "raw.zip")
        verifier.HERE = folder  # type: ignore[attr-defined]
        with (folder / "raw.zip").open("ab") as stream:
            stream.write(b"damage")
        if not denied():
            raise RuntimeError("changed archive passed")

        original = json.loads((HERE / "manifest.json").read_bytes())
        removed = "outer-long/original-session.json"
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
            raise RuntimeError("missing original completion receipt passed")
    print("2/2 packet damage controls rejected")


if __name__ == "__main__":
    main()
