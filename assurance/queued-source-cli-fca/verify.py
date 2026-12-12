"""Verify retained, unsigned queued synthetic laboratory receipts locally."""

import hashlib
import json
import os
import stat
import subprocess
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "fca1aeb1320fd8bb7c32bcbeac9ed798fe84eb07"
EXPECTED = {f"{abi}/{name}" for abi in ("312", "314") for name in (
    "summary.json", "cycles.jsonl", "heartbeat.json", "server/lifecycle.json"
)}
LIMITS = {
    "summary.json": 128 * 1024,
    "cycles.jsonl": 1024 * 1024,
    "heartbeat.json": 4096,
    "server/lifecycle.json": 64 * 1024,
}


def read_regular(path: Path, limit: int) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > limit:
            raise ValueError("unsafe or oversized receipt")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(limit + 1)
        after = os.fstat(fd)
        route = os.stat(path, follow_symlinks=False)
        if (len(data) != before.st_size or not os.path.samestat(after, before)
                or not os.path.samestat(route, before)
                or after.st_size != before.st_size or after.st_mtime_ns != before.st_mtime_ns
                or route.st_size != before.st_size or route.st_mtime_ns != before.st_mtime_ns):
            raise ValueError("receipt changed during read")
        return data
    finally:
        os.close(fd)


@lru_cache(maxsize=1)
def source_paths() -> tuple[str, ...]:
    result = subprocess.run(  # noqa: S603 -- fixed local Git with pinned commit
        ["/usr/bin/git", "ls-tree", "-r", "--name-only", COMMIT,
         "tools", "src/zero_day"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    paths = [line for line in result.stdout.splitlines() if line.endswith(".py")]
    if (len(paths) != 53 or len(paths) != len(set(paths))
            or any(not path.startswith(("tools/", "src/zero_day/"))
                   or ".." in Path(path).parts for path in paths)):
        raise ValueError("pinned Python source inventory differs")
    return tuple(paths)


def verify_source_file(path: str, candidate: Path | None = None) -> None:
    if path not in source_paths():
        raise ValueError("source path outside pinned inventory")
    expected = subprocess.run(  # noqa: S603 -- fixed local Git with inventory path
        ["/usr/bin/git", "show", f"{COMMIT}:{path}"], cwd=ROOT,
        capture_output=True, check=True,
    ).stdout
    actual = read_regular(candidate if candidate is not None else ROOT / path, 1024 * 1024)
    if hashlib.sha256(actual).digest() != hashlib.sha256(expected).digest():
        raise ValueError("local auditor or dependency differs from producer pin")


def verify_local_inventory(root: Path = ROOT) -> None:
    actual = {
        str(path.relative_to(root))
        for directory in (root / "tools", root / "src/zero_day")
        for path in directory.rglob("*.py")
    }
    if actual != set(source_paths()):
        raise ValueError("local Python source inventory differs from producer pin")


def verify() -> dict[str, object]:
    manifest = json.loads(read_regular(HERE / "manifest.json", 16 * 1024))
    commit, tree = manifest["commit"], manifest["tree"]
    if not all(len(v) == 40 and all(c in "0123456789abcdef" for c in v)
               for v in (commit, tree)):
        raise ValueError("invalid source pin")
    actual_tree = subprocess.run(  # noqa: S603 -- fixed Git with validated pin
        ["/usr/bin/git", "rev-parse", f"{commit}^{{tree}}"], cwd=ROOT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    if commit != COMMIT or actual_tree != tree or set(manifest["files"]) != EXPECTED:
        raise ValueError("pin or inventory differs")
    verify_local_inventory()
    for path in source_paths():
        verify_source_file(path)
    for name, expected in manifest["files"].items():
        path = HERE / "raw" / name
        data = read_regular(path, LIMITS[name.split("/", 1)[1]])
        if len(data) != expected["bytes"] or hashlib.sha256(data).hexdigest() != expected["sha256"]:
            raise ValueError("raw receipt changed")
    checks = 0
    for interpreter in (".venv", ".venv314"):
        for producer in ("312", "314"):
            result = subprocess.run(  # noqa: S603 -- fixed local tools and validated pin
                [str(ROOT / interpreter / "bin/python"),
                 str(ROOT / "tools/audit_source_laboratory.py"),
                 "--bundle", str(HERE / "raw" / producer),
                 "--expected-commit", commit, "--expected-tree", tree],
                cwd=ROOT, capture_output=True, text=True, timeout=45, check=True,
            )
            report = json.loads(result.stdout)
            if (report["state"] != "CONSISTENT" or report["commit"] != commit
                    or report["tree"] != tree or report["cycles"] != 2
                    or report["resolved_cases"] != 48):
                raise ValueError("queued audit differed")
            checks += 1
    return {"state": "VERIFIED_SAME_TEAM", "commit": commit,
            "cross_interpreter_audits": checks, "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
