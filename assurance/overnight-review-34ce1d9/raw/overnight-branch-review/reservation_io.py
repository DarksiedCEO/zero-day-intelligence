"""Observe the first visible record after a synthetic short storage failure."""
from pathlib import Path
import errno
import json
import sys
import tempfile
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "src")]
import reviewer_capsule as capsule

case = Path(tempfile.mkdtemp(prefix="short-write-", dir=HERE)) / "attempt"
original = capsule.os.write
write_calls = 0

def short_then_error(fd, data):
    global write_calls
    write_calls += 1
    if write_calls == 1:
        return original(fd, data[:1])
    if write_calls == 2:
        raise OSError(errno.ENOSPC, "synthetic disk full")
    return original(fd, data)

with patch.object(capsule.os, "write", short_then_error):
    try:
        capsule.run_capsule(HERE, "public-a", case)
    except OSError as exc:
        if exc.errno != errno.ENOSPC:
            raise
    else:
        raise RuntimeError("storage error unexpectedly succeeded")
print(json.dumps({"python": sys.version.split()[0],
                  "reservation_final_bytes": (case / "reservation.json").read_text(),
                  "failed_stage": json.loads((case / "failure.json").read_bytes())["failed_stage"],
                  "receipt_present": (case / "receipt.json").exists()}, sort_keys=True))
