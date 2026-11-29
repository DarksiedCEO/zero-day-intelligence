"""Real temporary Git checkouts bind trusted native helper source bytes."""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = "tools/owned_sysv_shm.c"


def execute(root, *arguments):
    return subprocess.run(  # noqa: S603 -- fixed local Git/Python commands, no shell
        list(arguments), cwd=root, capture_output=True, text=True, timeout=30
    )


def git(root, *arguments):
    result = execute(root, "/usr/bin/git", *arguments)
    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.fixture
def checkout(tmp_path):
    for directory in ("src", "tools"):
        shutil.copytree(
            ROOT / directory,
            tmp_path / directory,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    for directory in ("tests", "integration"):
        (tmp_path / directory).mkdir()
    for filename in ("pyproject.toml", "uv.lock"):
        shutil.copyfile(ROOT / filename, tmp_path / filename)
    (tmp_path / ".gitignore").write_text("__pycache__/\nartifacts/\n")
    (tmp_path / NATIVE).write_text(
        "/* public trusted fixture */\nint fixture(void) { return 0; }\n"
    )
    (tmp_path / "tools/owned_fixture.h").write_text("/* public header fixture */\n")
    git(tmp_path, "init")
    git(tmp_path, "add", ".")
    git(
        tmp_path,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-m",
        "native inventory fixture",
    )
    return tmp_path


def python(root, program):
    return execute(
        root,
        sys.executable,
        "-I",
        "-B",
        "-c",
        "import sys; sys.path.insert(0, 'tools'); " + program,
    )


def test_soak_native_blob_hash_and_dirty_or_hidden_tampering_denied(checkout):
    program = "import json,soak_laboratory as s; print(json.dumps(s.fingerprint()))"
    result = python(checkout, program)
    assert result.returncode == 0, result.stderr
    pin = json.loads(result.stdout)
    assert pin["files"][NATIVE] == hashlib.sha256((checkout / NATIVE).read_bytes()).hexdigest()
    assert "tools/owned_fixture.h" in pin["files"]
    assert {p for p in pin["files"] if p.endswith(".py")} == {
        str(p.relative_to(checkout))
        for folder in ("src", "tools")
        for p in (checkout / folder).rglob("*.py")
    }
    (checkout / NATIVE).write_text("/* changed native authority code */\n")
    dirty = python(checkout, program)
    assert dirty.returncode != 0 and "pinned clean inputs required" in dirty.stderr
    git(checkout, "update-index", "--assume-unchanged", NATIVE)
    assert not git(checkout, "status", "--porcelain").strip()
    hidden = python(checkout, program)
    assert hidden.returncode != 0 and "pinned Git blob" in hidden.stderr


def test_soak_native_change_after_pin_denied(checkout):
    result = python(
        checkout,
        "import pathlib,soak_laboratory as s; p=s.fingerprint(); "
        "pathlib.Path('tools/owned_sysv_shm.c').write_text('changed'); s.unchanged(p)",
    )
    assert result.returncode != 0 and "source changed during soak" in result.stderr


@pytest.mark.parametrize("module", ["mutation_check", "postgres_mutation_check"])
def test_mutation_native_inventory_and_committed_blob_binding(checkout, module):
    program = (
        f"import json,pathlib,{module} as m; "
        "root=pathlib.Path.cwd(); files=m.source_files(root); "
        "hashes={str(p.relative_to(root)):m.digest(p) for p in files}; "
        "m.pinned_subject(root,hashes); print(json.dumps(hashes))"
    )
    result = python(checkout, program)
    assert result.returncode == 0, result.stderr
    hashes = json.loads(result.stdout)
    assert hashes[NATIVE] == hashlib.sha256((checkout / NATIVE).read_bytes()).hexdigest()
    assert "tools/owned_fixture.h" in hashes
    assert {p for p in hashes if p.endswith(".py")} == {
        str(p.relative_to(checkout))
        for folder in ("src", "tests", "tools", "integration")
        for p in (checkout / folder).rglob("*.py")
    }
    (checkout / NATIVE).write_text("/* dirty */\n")
    dirty = python(checkout, program)
    assert dirty.returncode != 0 and "uncommitted inputs" in dirty.stderr
    git(checkout, "update-index", "--assume-unchanged", NATIVE)
    assert not git(checkout, "status", "--porcelain").strip()
    hidden = python(checkout, program)
    assert hidden.returncode != 0 and "pinned Git tree" in hidden.stderr


def test_environment_manifest_hashes_native_and_reports_changed_bytes(checkout):
    output = checkout / "artifacts/environment.json"
    result = execute(
        checkout,
        sys.executable,
        "-I",
        "-B",
        "tools/environment_manifest.py",
        "--output",
        str(output),
    )
    assert result.returncode == 0, result.stderr
    first = json.loads(output.read_text())
    assert first["files"][NATIVE] == hashlib.sha256((checkout / NATIVE).read_bytes()).hexdigest()
    assert "tools/owned_fixture.h" in first["files"]
    (checkout / NATIVE).write_text("/* changed */\n")
    changed = execute(
        checkout,
        sys.executable,
        "-I",
        "-B",
        "tools/environment_manifest.py",
        "--output",
        str(output),
    )
    assert changed.returncode == 0, changed.stderr
    second = json.loads(output.read_text())
    assert second["files"][NATIVE] != first["files"][NATIVE]
    assert NATIVE in second["working_tree_status"]
