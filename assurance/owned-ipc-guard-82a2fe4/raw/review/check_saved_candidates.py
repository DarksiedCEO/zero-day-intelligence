"""Recheck only saved laboratory evidence and inventory. No IPC or process discovery."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import stat
from zoneinfo import ZoneInfo

root = Path.cwd()
art = root / "artifacts"
case = art / "ipc-leak-investigation"
report = json.loads((case / "candidate-proof.json").read_text())
inv = (case / "ipcs.stdout.log").read_bytes()
assert hashlib.sha256(inv).hexdigest() == report["ipc_inventory_sha256"]
lines = inv.decode().splitlines()

def read_proof(path, expected):
    assert path.resolve(strict=True) == path and path.is_relative_to(art)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        st = os.fstat(f.fileno())
        assert stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid == os.geteuid()
        assert not st.st_mode & 0o022
        data = f.read(65537)
        assert len(data) <= 65536 and hashlib.sha256(data).hexdigest() == expected
        return data

seen = set()
for c in report["owned_exact_forced_orphan_candidates"]:
    s = c["segment"]
    data = Path(c["data_dir"])
    run = Path(c["owned_run"])
    assert run == data.parent and data.name == "data" and run.is_relative_to(art)
    assert data.resolve(strict=True) == data and data.is_dir()
    paths = [run / ".genesis-postgres-lab.json", run / "lifecycle.json", data / "postmaster.pid"]
    proofs = c["proof_sha256"]
    assert {str(p.relative_to(root)) for p in paths} == set(proofs)
    mark, life, pidfile = [read_proof(p, proofs[str(p.relative_to(root))]) for p in paths]
    marker = json.loads(mark)
    lifecycle = json.loads(life)
    p = pidfile.decode().splitlines()
    assert p[1] == marker["data_dir"] == str(data)
    assert marker["kind"] == "zero-day-postgres-lab" and marker["lab_id"] == lifecycle["lab_id"] == c["lab_id"]
    assert lifecycle["stopped"] is True
    pid = int(p[0])
    assert (int(p[2]), pid) == (c["postmaster_start_epoch"], c["postmaster_pid"])
    assert tuple(map(int, p[6].split())) == (s["key"], s["id"])
    processes = [proc for proc in lifecycle["processes"] if proc.get("pid")==pid]
    assert processes == [c["retained_process_record"]]
    proc = processes[0]
    assert proc["parent_owned"] is proc["started"] is proc["reaped"] is proc["shutdown"]["forced"] is True
    assert proc["returncode"] == -9 and proc["argv"][1:] == ["-D", str(data)]
    assert s["raw"] in lines
    fields = s["raw"].split()
    assert (int(fields[1]),int(fields[2],16),int(fields[8]),int(fields[9]),int(fields[10])) == (s["id"],s["key"],0,56,pid)
    assert fields[4] == fields[6] == "andrelove"
    wallclock = datetime.fromtimestamp(int(p[2]), ZoneInfo("America/Los_Angeles")).strftime("%H:%M:%S")
    assert fields[-1].rjust(8,'0') == wallclock
    assert s["id"] not in seen
    seen.add(s["id"])
    print("saved candidate",s["id"],"retained files rechecked; data inode equals recorded IPC key:",data.stat().st_ino==s["key"])
assert len(seen) == 16
