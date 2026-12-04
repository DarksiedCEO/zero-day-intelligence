"""Show the history verifier rejects damaged bytes and omitted replay proof."""

import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("budget_property_packet", HERE / "verify.py")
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
    with tempfile.TemporaryDirectory(prefix="genesis-property-negative-") as temp:
        folder = Path(temp)
        for name in ("manifest.json", "raw.zip"):
            shutil.copy2(HERE / name, folder / name)
        verifier.HERE = folder  # type: ignore[attr-defined]
        with (folder / "raw.zip").open("ab") as stream:
            stream.write(b"damage")
        if not denied():
            raise RuntimeError("changed archive passed")

        manifest = json.loads((HERE / "manifest.json").read_bytes())
        removed = "replay-620dcd6/verification.json"
        with zipfile.ZipFile(HERE / "raw.zip") as source, zipfile.ZipFile(
            folder / "rebuilt.zip", "w", compression=zipfile.ZIP_DEFLATED,
            compresslevel=9
        ) as target:
            for entry in source.infolist():
                if entry.filename != removed:
                    target.writestr(entry, source.read(entry))
        (folder / "rebuilt.zip").replace(folder / "raw.zip")
        manifest["files"].pop(removed)
        manifest["archive_bytes"] = (folder / "raw.zip").stat().st_size
        manifest["archive_sha256"] = hashlib.sha256((folder / "raw.zip").read_bytes()).hexdigest()
        (folder / "manifest.json").write_text(
            json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n"
        )
        if not denied():
            raise RuntimeError("missing corrected replay proof passed")
    print("2/2 property packet damage controls rejected")


if __name__ == "__main__":
    main()
