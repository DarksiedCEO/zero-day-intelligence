"""Show that the smoke verifier rejects altered packets and forged ledger bytes."""

import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rejected(packet: Path) -> bool:
    process = subprocess.run(  # noqa: S603 -- fixed local verifier
        [sys.executable, "-I", str(packet / "verify.py")],
        cwd=HERE.parents[1], capture_output=True, text=True, check=False)
    return process.returncode != 0


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="smoke-negative-", dir=HERE.parent) as temp:
        packet = Path(temp) / "packet"
        shutil.copytree(HERE, packet)
        path = packet / "raw" / "positive.json"
        data = bytearray(path.read_bytes())
        data[-2] ^= 1
        path.write_bytes(data)
        if not rejected(packet):
            raise AssertionError("changed JSON packet was accepted")

        shutil.rmtree(packet)
        shutil.copytree(HERE, packet)
        database = packet / "raw" / "positive.sqlite"
        with sqlite3.connect(database) as connection:
            connection.execute("UPDATE events SET payload = ? WHERE seq = 1", ("{}",))
        manifest_path = packet / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["fixtures"]["positive"]["database"]["sha256"] = hashlib.sha256(
            database.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
        if not rejected(packet):
            raise AssertionError("rewrapped ledger mutation was accepted")
    print("2/2 negative controls rejected")


if __name__ == "__main__":
    main()
