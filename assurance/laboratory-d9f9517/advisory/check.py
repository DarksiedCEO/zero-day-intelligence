"""Pinned, offline reliability checks. Every server and cycle below is a test double."""

import contextlib
import errno
import io
import json
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REVISION = "d9f95171ffc528ac08f29e0a60419f33776e034d"
TREE = "e401ab0be218eee11c7fbc93c8ffd5144be47d30"


def git(*args):
    return subprocess.check_output(["/usr/bin/git", "--no-replace-objects", *args], cwd=ROOT)


def load_tool(name):
    path = f"tools/{name}.py"
    module = types.ModuleType(name)
    module.__file__ = str(ROOT / path)
    sys.modules[name] = module
    exec(compile(git("show", f"{REVISION}:{path}"), module.__file__, "exec"), module.__dict__)
    return module


def finalization(soak, scratch):
    output = scratch / "mock-soak"
    owned = scratch / "mock-owned"
    owned.mkdir()
    (owned / "lifecycle.json").write_text(json.dumps({"lifecycle_version": 2, "stopped": True}))

    @contextlib.contextmanager
    def fake_owned(*args, **kwargs):
        yield types.SimpleNamespace(owned_root=owned)

    stdout = io.StringIO()
    with (
        contextlib.redirect_stdout(stdout),
        patch.object(soak, "fingerprint", return_value={"mock": True}),
        patch.object(soak, "owned_postgres", fake_owned),
        patch.object(soak, "cycle", return_value={"index": 0}),
        patch.object(soak.ReportSink, "finish_heartbeat", side_effect=OSError(errno.EIO, "mock I/O error")),
    ):
        code = soak.main(["--duration-seconds", "30", "--max-cycles", "1", "--seed", "1",
                          "--pg-bin", "unused", "--output", str(output)])
    return {
        "exit": code,
        "on_disk_summary_state": json.loads((output / "summary.json").read_text())["state"],
        "last_stdout_state": json.loads(stdout.getvalue().splitlines()[-1])["state"],
        "heartbeat_metadata_exists": (output / "heartbeat.json").exists(),
    }


def spawn_failure(pg, scratch):
    server = scratch / "mock-postgres"
    alias = scratch / "mock-alias"
    binaries = scratch / "mock-binaries"
    mkdtemp = tempfile.mkdtemp

    def allocate(*, prefix, dir):
        if dir == "/private/tmp":
            alias.mkdir(mode=0o700)
            return str(alias)
        return mkdtemp(prefix=prefix, dir=dir)

    def initdb(argv, **kwargs):
        assert Path(argv[0]).name == "initdb"
        Path(argv[2]).mkdir(mode=0o700)
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    with (
        patch.object(pg, "validate_server_binaries", return_value=binaries),
        patch.object(tempfile, "mkdtemp", allocate),
        patch.object(subprocess, "run", initdb),
        patch.object(subprocess, "Popen", side_effect=OSError(errno.EAGAIN, "mock process limit")),
    ):
        try:
            with pg.owned_postgres_session(binaries, artifact_root=server):
                raise AssertionError("server unexpectedly started")
        except OSError as exc:
            assert exc.errno == errno.EAGAIN
    lifecycle = json.loads(next(server.glob("run-*/lifecycle.json")).read_text())
    return {
        "alias_retained": alias.exists(),
        "server_started": lifecycle["server_started"],
        "stopped": lifecycle["stopped"],
        "faults": lifecycle["faults"],
    }


if __name__ == "__main__":
    assert git("rev-parse", REVISION + "^{tree}").decode().strip() == TREE
    sys.path.insert(0, str(ROOT / "src"))
    # Imports outside the reviewed tool blobs must also match the pinned tree.
    for name in git("ls-tree", "-r", "--name-only", REVISION, "--", "src").decode().splitlines():
        if name.endswith(".py"):
            assert (ROOT / name).read_bytes() == git("show", REVISION + ":" + name)
    pg = load_tool("postgres_lab")
    soak = load_tool("soak_laboratory")
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        result = {
            "commit": REVISION,
            "tree": TREE,
            "scope": "test doubles only",
            "metadata_write_error": finalization(soak, Path(folder)),
            "process_creation_error": spawn_failure(pg, Path(folder)),
        }
    print(json.dumps(result, indent=2))
