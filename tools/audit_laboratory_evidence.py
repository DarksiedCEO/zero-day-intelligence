"""Read-only laboratory artifact consistency checks; never executes recorded commands.

An untrusted producer or mutable host owner can forge all inputs. CONSISTENT is
not execution truth, independent reproduction, a signature, or certification.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import os
import posixpath
import re
import selectors
import stat
import subprocess
import time
import unicodedata
from pathlib import Path, PurePosixPath
from typing import Any
from xml.etree import ElementTree as ET

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_FILES = 4096
MAX_AUDIT_SECONDS = 60
MAX_XML_ELEMENTS = 100000
PYTEST_BOOTSTRAP = (
    "import sys; sys.path.insert(0, sys.argv.pop(1)); import pytest; "
    "raise SystemExit(pytest.main(sys.argv[1:]))"
)
HEX40 = re.compile(r"[0-9a-f]{40}\Z", re.ASCII)
HEX64 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
LIMITATIONS = [
    "Artifact consistency does not prove recorded commands ran.",
    "An untrusted producer or mutable host owner can forge the entire bundle.",
    "No signatures, independent identities, production approval or AEGIS verdict are established.",
    "Local Git configuration/executable are trusted; original AEGIS counts are separate.",
]


class AuditError(ValueError):
    """A bounded consistency check failed, without exposing file contents."""


def require(condition: object) -> None:
    if not condition:
        raise AuditError("inconsistent laboratory evidence")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_path(value: object) -> str:
    if type(value) is not str:
        raise AuditError("inconsistent laboratory evidence")
    require(0 < len(value) <= 2048)
    require("\\" not in value and "\x00" not in value)
    require(unicodedata.normalize("NFC", value) == value)
    path = PurePosixPath(value)
    require(path.parts and not path.is_absolute() and str(path) == value)
    require(all(part not in (".", "..") and len(part) <= 255 for part in path.parts))
    return value


def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def finite_number(value: str) -> float:
    result = float(value)
    require(math.isfinite(result))
    return result


def invalid_constant(_value: str) -> None:
    raise AuditError("nonfinite JSON value")


def parse_json(data: bytes) -> Any:
    try:
        require(b"\x00" not in data)
        return json.loads(
            data.decode("utf-8"),
            object_pairs_hook=object_pairs,
            parse_constant=invalid_constant,
            parse_float=finite_number,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise AuditError("invalid structured evidence") from None


def hexadecimal(value: object, pattern: re.Pattern[str] = HEX64) -> str:
    if type(value) is not str:
        raise AuditError("inconsistent laboratory evidence")
    require(pattern.fullmatch(value) is not None)
    return value


def integer(value: object, minimum: int = 0) -> int:
    if type(value) is not int:
        raise AuditError("inconsistent laboratory evidence")
    require(value >= minimum)
    return value


def command(value: object) -> None:
    if type(value) is not list:
        raise AuditError("inconsistent laboratory evidence")
    require(1 <= len(value) <= 256)
    require(
        all(type(part) is str and 0 < len(part) <= 32768 and "\x00" not in part for part in value)
    )


def junit_argument(arguments: list[str]) -> tuple[str, list[str]]:
    """Extract one explicit output; command strings remain inert data."""
    outputs: list[str] = []
    remaining: list[str] = []
    index = 0
    while index < len(arguments):
        item = arguments[index]
        if item == "--junitxml":
            index += 1
            require(index < len(arguments))
            outputs.append(arguments[index])
        elif item.startswith("--junitxml="):
            outputs.append(item.split("=", 1)[1])
        else:
            remaining.append(item)
        index += 1
    require(len(outputs) == 1 and outputs[0] and "\\" not in outputs[0])
    return posixpath.normpath(outputs[0]), remaining


def python_tests(arguments: list[str], name: str) -> None:
    command(arguments)
    minor = "3.12" if name == "python312" else "3.14"
    require(PurePosixPath(arguments[0]).name in {"python", "python3", "python" + minor})
    require(arguments[1:3] == ["-m", "pytest"])
    output, remainder = junit_argument(arguments[3:])
    require(PurePosixPath(output).name == name + ".xml")
    require([item for item in remainder if item != "-q"] == ["tests", "integration/postgres"])
    require(remainder.count("-q") <= 1)


def mutation_command(
    arguments: list[str],
    lane: str,
    name: str,
    phase: str,
    expected_path: str,
    selection: str,
    output_root: str,
    execution_cwd: str,
    project_root: str,
    server_run: str | None,
) -> tuple[str, str]:
    command(arguments)
    require(PurePosixPath(arguments[0]).name in {"python", "python3", "python3.12", "python3.14"})
    require(
        arguments[1:3] == ["-I", "-c"] and len(arguments) >= 12 and arguments[3] == PYTEST_BOOTSTRAP
    )
    directory = posixpath.join(output_root, name, phase)
    require(posixpath.normpath(arguments[4]) == directory)
    require(arguments[5:9] == ["-q", "-p", "mutation_exception_plugin", "-c"])
    config = posixpath.normpath(arguments[9])
    require(config.startswith("/") and PurePosixPath(config).name == "pyproject.toml")
    snapshot = posixpath.dirname(config)
    recorded = arguments[10].split("::")
    require(recorded[1:] == selection.split("::")[1:] and "\\" not in recorded[0])
    filename = posixpath.normpath(recorded[0])
    require(
        arguments[11].startswith("--junitxml=")
        and posixpath.normpath(arguments[11].split("=", 1)[1]) == directory + "/junit.xml"
    )
    if lane == "core-mutations":
        require(len(arguments) == 12 and execution_cwd == snapshot and filename == expected_path)
    else:
        require(
            len(arguments) == 13
            and execution_cwd == project_root
            and filename == posixpath.join(snapshot, expected_path)
        )
        require(arguments[12].startswith("--genesis-pg-config="))
        admitted = posixpath.normpath(arguments[12].split("=", 1)[1])
        require(server_run is not None and admitted == server_run + "/connection.json")
    return config, execution_cwd


def producer_module(body: bytes) -> ast.Module:
    module = ast.parse(body.decode("utf-8"))
    require(sum(1 for _ in ast.walk(module)) <= MAX_XML_ELEMENTS)
    return module


def producer_literal(module: ast.Module, name: str, *, default: object) -> object:
    declarations = [
        node
        for node in ast.walk(module)
        if isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Store)
    ]
    if not declarations:
        return default
    require(len(declarations) == 1)
    for statement in module.body:
        if isinstance(statement, ast.Assign) and declarations[0] in statement.targets:
            require(len(statement.targets) == 1)
            if not isinstance(statement.value, ast.Constant):
                raise AuditError("nonliteral producer declaration")
            return statement.value.value
    raise AuditError("nonliteral producer declaration")


def lifecycle_version(body: bytes) -> int:
    """Historical producers omit the version. The supported declaration is literal 2."""
    absent = object()
    version = producer_literal(producer_module(body), "LIFECYCLE_VERSION", default=absent)
    if version is absent:
        return 1
    require(type(version) is int and version == 2)
    return 2


def postgres_manifest(manifest: dict[str, Any], producer: bytes) -> None:
    """Check recorded digests and the pinned v2 producer's literal release guard."""
    module = producer_module(producer)
    release_hash = producer_literal(module, "SOURCE_SHA256", default=None)
    require(hexadecimal(manifest["sha256"]) == hexadecimal(release_hash))
    version = manifest["version"]
    require(type(version) is str and re.fullmatch(r"[0-9]{1,3}\.[0-9]{1,3}", version))
    validators = [
        node
        for node in module.body
        if isinstance(node, ast.FunctionDef) and node.name == "validate_server_binaries"
    ]
    require(len(validators) == 1)
    # A changed guard requires explicit auditor support. Compare ASTs so whitespace
    # and quote style do not affect release binding. Never evaluate the producer.
    guard = (
        f"if manifest['sha256'] != SOURCE_SHA256 or manifest['version'] != {version!r}:\n"
        "    raise ValueError"
    )
    expected = ast.dump(ast.parse(guard).body[0])
    statements = [
        statement
        for top in validators[0].body
        for statement in (top.body if isinstance(top, ast.Try) else [top])
    ]
    require(sum(ast.dump(node) == expected for node in statements if isinstance(node, ast.If)) == 1)
    digests = manifest["binaries_sha256"]
    require(type(digests) is dict)
    for name in ("postgres", "initdb", "pg_ctl", "psql"):
        hexadecimal(digests[name])
    require(hexadecimal(manifest["server_binary_sha256"]) == digests["postgres"])


def postgres_lifecycle(mutation_report: dict[str, Any], server_run: str, version: int = 1) -> None:
    """Compare the complete current owned-server lifecycle, without executing it."""
    lifecycle = mutation_report["lifecycle"]
    require(lifecycle["server_started"] is True and lifecycle["stopped"] is True)
    entries = lifecycle["commands"]
    require(type(lifecycle.get("lifecycle_version", 1)) is int)
    require(lifecycle.get("lifecycle_version", 1) == version)
    names = (
        ("initdb", "start", "create-database", "stop")
        if version == 1
        else ("initdb", "create-database")
    )
    require(type(entries) is list and len(entries) == len(names))
    require([entry["name"] for entry in entries] == list(names))
    executable = PurePosixPath(mutation_report["server_manifest"]["server_binary"])
    require(executable.is_absolute() and executable.name == "postgres")
    binary = str(executable.parent)
    alias = lifecycle["socket_alias"]
    require(
        type(alias) is str
        and re.fullmatch(r"/private/tmp/genesis-pg-[A-Za-z0-9_-]+/socket", alias, re.ASCII)
        is not None
    )
    require(lifecycle["socket_target"] == server_run + "/socket")
    data = server_run + "/data"
    expected = [
        [
            binary + "/initdb",
            "-D",
            data,
            "-U",
            "genesis_lab",
            "--auth-local=trust",
            "--auth-host=reject",
            "--no-locale",
            "--encoding=UTF8",
        ],
        [
            binary + "/pg_ctl",
            "-D",
            data,
            "-l",
            server_run + "/server.log",
            "-w",
            "-t",
            "20",
            "start",
        ],
        [
            binary + "/psql",
            "-X",
            "-w",
            "-h",
            alias,
            "-p",
            "57439",
            "-U",
            "genesis_lab",
            "-d",
            "postgres",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
        ],
        [binary + "/pg_ctl", "-D", data, "-m", "fast", "-w", "-t", "20", "stop"],
    ]
    if version == 2:
        require(lifecycle["faults"] == [])
        expected = [expected[0], expected[2]]
        processes = lifecycle["processes"]
        require(type(processes) is list and 1 <= len(processes) <= 100)
        pids = set()
        for process in processes:
            require(process["argv"] == [str(executable), "-D", data])
            pid = process["pid"]
            require(type(pid) is int and pid > 1 and pid not in pids)
            pids.add(pid)
            for field in ("parent_owned", "started", "ready", "reaped"):
                require(process[field] is True)
            require(type(process["returncode"]) is int and process["returncode"] == 0)
            shutdown = process["shutdown"]
            require(shutdown["method"] == "Popen.send_signal")
            require(type(shutdown["signal"]) is int and shutdown["signal"] == 2)
            require(shutdown["attempted"] is True and shutdown["forced"] is False)
            attempts = process["readiness_attempts"]
            require(type(attempts) is list and 1 <= len(attempts) <= 200)
            for attempt_index, attempt in enumerate(attempts):
                command(attempt["argv"])
                require(attempt["argv"] == expected[1] + ["SELECT 1"])
                code = attempt["exit_code"]
                require(type(code) is int)
                require(code == 0 if attempt_index == len(attempts) - 1 else code != 0)
    for index, entry in enumerate(entries):
        command(entry["argv"])
        require(type(entry["exit_code"]) is int and entry["exit_code"] == 0)
        arguments = entry["argv"]
        if index == (2 if version == 1 else 1):
            require(
                len(arguments) == len(expected[index]) + 1 and arguments[:-1] == expected[index]
            )
            require(
                re.fullmatch(r'CREATE DATABASE "genesis_lab_[0-9a-f]{32}"', arguments[-1], re.ASCII)
                is not None
            )
        else:
            require(arguments == expected[index])


def mutation_roster(body: bytes) -> tuple[list[dict[str, str]], int]:
    """Read only closed literal constructor tuples; never evaluate source code."""
    module = ast.parse(body.decode("utf-8"))
    require(sum(1 for _ in ast.walk(module)) <= MAX_XML_ELEMENTS)
    roster: list[dict[str, str]] = []
    allowed_stores: set[int] = set()
    initial = 0
    for statement in module.body:
        target = None
        if isinstance(statement, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "MUTATIONS" for t in statement.targets
        ):
            require(not roster and len(statement.targets) == 1)
            target = statement.targets[0]
        elif (
            isinstance(statement, ast.AugAssign)
            and isinstance(statement.target, ast.Name)
            and statement.target.id == "MUTATIONS"
        ):
            require(roster and isinstance(statement.op, ast.Add))
            target = statement.target
        if target is None:
            continue
        allowed_stores.add(id(target))
        if not isinstance(statement, (ast.Assign, ast.AugAssign)):
            raise AuditError("inconsistent laboratory evidence")
        if not isinstance(statement.value, ast.Tuple):
            raise AuditError("inconsistent laboratory evidence")
        require(bool(statement.value.elts))
        for entry in statement.value.elts:
            if not isinstance(entry, ast.Call):
                raise AuditError("inconsistent laboratory evidence")
            require(
                isinstance(entry.func, ast.Name)
                and entry.func.id == "Mutation"
                and len(entry.args) == 5
                and not entry.keywords
            )
            literal_args: list[str] = []
            for arg in entry.args:
                if not isinstance(arg, ast.Constant) or type(arg.value) is not str:
                    raise AuditError("inconsistent laboratory evidence")
                literal_args.append(arg.value)
            roster.append(
                dict(
                    zip(
                        ("name", "path", "old", "new", "test"),
                        literal_args,
                        strict=True,
                    )
                )
            )
        if not initial:
            initial = len(roster)
    for node in ast.walk(module):
        if (
            isinstance(node, ast.Name)
            and node.id == "MUTATIONS"
            and isinstance(node.ctx, ast.Store)
        ):
            require(id(node) in allowed_stores)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "MUTATIONS"
        ):
            require(False)
    require(1 <= len(roster) <= 256 and len({m["name"] for m in roster}) == len(roster))
    return roster, initial


def mutation_invocation(arguments: list[str], lane: str, interpreter: str) -> tuple[str, str]:
    command(arguments)
    tool = (
        "tools/mutation_check.py"
        if lane == "core-mutations"
        else "tools/postgres_mutation_check.py"
    )
    require(len(arguments) == 4 and arguments[:3] == [interpreter, tool, "--output"])
    output = posixpath.normpath(arguments[3])
    require(output.startswith("/") and PurePosixPath(output).name == lane)
    path = PurePosixPath(interpreter)
    require(path.is_absolute() and len(path.parents) >= 3)
    return output, str(path.parents[2])


class Reader:
    """Descriptor-relative no-follow reads; metadata, blobs and output stay bounded."""

    def __init__(self, root: Path):
        self.root = root
        self.total = 0
        self.deadline = time.monotonic() + MAX_AUDIT_SECONDS
        self.cache: dict[str, bytes] = {}
        self.blobs: dict[tuple[str, str], bytes] = {}

    def count(self, data: bytes) -> bytes:
        require(len(data) <= MAX_FILE_BYTES)
        self.total += len(data)
        require(self.total <= MAX_TOTAL_BYTES)
        return data

    def file(self, relative: str) -> bytes:
        require(time.monotonic() < self.deadline)
        name = safe_path(relative)
        if name in self.cache:
            return self.cache[name]
        parts = PurePosixPath(name).parts
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for part in parts[:-1]:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd)
                fd = child
            leaf = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            try:
                before = os.fstat(leaf)
                require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1)
                require(0 <= before.st_size <= MAX_FILE_BYTES)
                with os.fdopen(leaf, "rb", closefd=False) as stream:
                    data = stream.read(MAX_FILE_BYTES + 1)
                after = os.fstat(leaf)
                require(
                    (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
                    == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
                )
                require(len(data) == before.st_size)
            finally:
                os.close(leaf)
        finally:
            os.close(fd)
        self.cache[name] = self.count(data)
        return data

    def git(self, *arguments: str) -> bytes:
        # No argument comes from a recorded command. Object IDs/paths are separately
        # validated and all commands are fixed read-only Git operations.
        require(time.monotonic() < self.deadline)
        process = subprocess.Popen(  # noqa: S603 -- fixed executable/argv; no subject execution
            [
                "/usr/bin/git",
                "--no-optional-locks",
                "-c",
                "core.fsmonitor=false",
                "-c",
                "core.pager=cat",
                *arguments,
            ],
            cwd=self.root,
            env={
                "PATH": "/usr/bin:/bin",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_OPTIONAL_LOCKS": "0",
                "GIT_NO_LAZY_FETCH": "1",
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        deadline = min(self.deadline, time.monotonic() + 10)
        streams = (process.stdout, process.stderr)
        collected = [bytearray(), bytearray()]
        try:
            with selectors.DefaultSelector() as selector:
                for index, stream in enumerate(streams):
                    if stream is None:
                        raise AuditError("inconsistent laboratory evidence")
                    os.set_blocking(stream.fileno(), False)
                    selector.register(stream, selectors.EVENT_READ, index)
                while selector.get_map():
                    remaining = deadline - time.monotonic()
                    require(remaining > 0)
                    for key, _events in selector.select(min(remaining, 0.1)):
                        chunk = os.read(key.fd, 65536)
                        if not chunk:
                            selector.unregister(key.fileobj)
                            continue
                        collected[key.data].extend(chunk)
                        require(len(collected[key.data]) <= MAX_FILE_BYTES)
            require(process.wait(timeout=max(0.001, deadline - time.monotonic())) == 0)
            return bytes(collected[0])
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            for stream in streams:
                if stream is not None:
                    stream.close()

    def blob(self, revision: str, name: str) -> bytes:
        key = (hexadecimal(revision, HEX40), safe_path(name))
        if key not in self.blobs:
            target = f"{key[0]}:{key[1]}"
            size = self.git("cat-file", "-s", target).strip()
            require(size.isdigit() and int(size) <= MAX_FILE_BYTES)
            body = self.git("cat-file", "blob", target)
            require(len(body) == int(size))
            self.blobs[key] = self.count(body)
        return self.blobs[key]


def source_hashes(
    reader: Reader, revision: str, values: object, *, include_config: bool = False
) -> None:
    if type(values) is not dict:
        raise AuditError("inconsistent laboratory evidence")
    require(1 <= len(values) <= MAX_FILES)
    listed = reader.git(
        "ls-tree",
        "-r",
        "--name-only",
        "-z",
        revision,
        "--",
        "src",
        "tests",
        "tools",
        "integration",
        "pyproject.toml",
        "uv.lock",
    )
    expected = {
        safe_path(name.decode())
        for name in listed.split(b"\x00")
        if name
        and (
            name.endswith(b".py")
            or name.startswith(b"tools/") and name.endswith((b".c", b".h"))
            or include_config and name in {b"pyproject.toml", b"uv.lock"}
        )
    }
    require(set(values) == expected)
    for name, expected in values.items():
        name = safe_path(name)
        require(
            PurePosixPath(name).parts[0] in {"src", "tests", "tools", "integration"}
            or name in {"pyproject.toml", "uv.lock"}
        )
        require(digest(reader.blob(revision, name)) == hexadecimal(expected))


def junit(data: bytes) -> tuple[dict[str, int], list[tuple[str, str]], int]:
    require(b"\x00" not in data)
    text = data.decode("utf-8")
    require("<!doctype" not in text.lower() and "<!entity" not in text.lower())
    require(text.count("<") <= MAX_XML_ELEMENTS)
    document = ET.fromstring(text)  # noqa: S314 -- bounded UTF8; DTD/entities forbidden above
    require(document.tag in {"testsuites", "testsuite"})
    stack = [(document, 0)]
    while stack:
        element, depth = stack.pop()
        require(depth <= 64)
        stack.extend((child, depth + 1) for child in element)
    cases = list(document.iter("testcase"))
    require(1 <= len(cases) <= 100000)
    counts = {
        "total": len(cases),
        "failures": len(list(document.iter("failure"))),
        "errors": len(list(document.iter("error"))),
        "skips": len(list(document.iter("skipped"))),
    }
    identities = [(c.attrib.get("classname", ""), c.attrib.get("name", "")) for c in cases]
    require(all(name for _, name in identities) and len(set(identities)) == len(identities))
    for case in cases:
        require(sum(len(case.findall(tag)) for tag in ("failure", "error", "skipped")) <= 1)
    for field, tag in (("failures", "failure"), ("errors", "error"), ("skips", "skipped")):
        require(sum(len(case.findall(tag)) for case in cases) == counts[field])
    for suite in document.iter():
        if suite.tag not in {"testsuites", "testsuite"}:
            continue
        subtree = list(suite.iter("testcase"))
        for attribute, tag in (
            ("tests", "testcase"),
            ("failures", "failure"),
            ("errors", "error"),
            ("skipped", "skipped"),
        ):
            if attribute in suite.attrib:
                declared = suite.attrib[attribute]
                require(re.fullmatch(r"[0-9]+", declared, re.ASCII) is not None)
                observed = len(subtree) if tag == "testcase" else len(list(suite.iter(tag)))
                require(int(declared) == observed)
    return counts, sorted(identities), counts["failures"]


def audit(repository: Path, bundle: Path) -> dict[str, Any]:
    """Check an already committed bundle, never the truthfulness of its producer."""
    report: dict[str, Any] = {
        "state": "INCONSISTENT",
        "code_commit": None,
        "code_tree": None,
        "checks": [],
        "limitations": LIMITATIONS.copy(),
    }
    stage = "repository"
    try:
        root = repository.absolute()
        require(root == root.resolve(strict=True) and root == Path.cwd().resolve())
        for parent in (root, *root.parents):
            require(not parent.is_symlink())
        prefix = safe_path(str(bundle))
        require(
            PurePosixPath(prefix).parts[0] == "assurance" and len(PurePosixPath(prefix).parts) >= 2
        )
        reader = Reader(root)
        require(reader.git("rev-parse", "--show-toplevel").decode().strip() == str(root))
        head = hexadecimal(reader.git("rev-parse", "HEAD").decode().strip(), HEX40)
        tracked = reader.git("ls-tree", "-r", "--name-only", "-z", head, "--", prefix)
        tracked_paths = {safe_path(v.decode()) for v in tracked.split(b"\x00") if v}
        require(1 < len(tracked_paths) <= MAX_FILES + 1)
        stage = "inventory"
        inventory_name = prefix + "/SHA256.json"
        inventory_body = reader.file(inventory_name)
        require(reader.blob(head, inventory_name) == inventory_body)
        inventory = parse_json(inventory_body)
        require(type(inventory) is dict and 1 <= len(inventory) <= MAX_FILES)
        aliases: set[str] = set()
        expected_paths = {inventory_name}
        for relative, expected in inventory.items():
            relative = safe_path(relative)
            alias = unicodedata.normalize("NFC", relative).casefold()
            require(alias not in aliases and relative != "SHA256.json")
            aliases.add(alias)
            full = prefix + "/" + relative
            require(full in tracked_paths)
            body = reader.file(full)
            require(digest(body) == hexadecimal(expected) and reader.blob(head, full) == body)
            expected_paths.add(full)
        require(expected_paths == tracked_paths)
        report["checks"].append({"name": stage, "files": len(inventory)})

        def read(name: str) -> bytes:
            require(name in inventory)
            return reader.file(prefix + "/" + name)

        def structured(name: str) -> Any:
            return parse_json(read(name))

        stage = "subject"
        verification = structured("verification.json")
        revision = hexadecimal(verification["code_commit"], HEX40)
        tree = hexadecimal(verification["code_tree"], HEX40)
        require(reader.git("cat-file", "-t", revision).strip() == b"commit")
        require(reader.git("rev-parse", revision + "^{tree}").decode().strip() == tree)
        require(verification["git_clean_after"] is True)
        report.update(code_commit=revision, code_tree=tree)
        commands = verification["commands"]
        require(type(commands) is dict and 1 <= len(commands) <= 128)
        for value in commands.values():
            command(value["argv"])
            require(type(value["exit_code"]) is int and value["exit_code"] == 0)
        report["checks"].append({"name": stage, "commands": len(commands)})
        stage = "test_results"
        identities = []
        require(commands["python312"]["argv"][0] != commands["python314"]["argv"][0])
        for name in ("python312", "python314"):
            python_tests(commands[name]["argv"], name)
            counts, cases, _ = junit(read(name + ".xml"))
            require(counts == commands[name]["tests"])
            require(all(type(v) is int for v in commands[name]["tests"].values()))
            require(counts["failures"] == counts["errors"] == counts["skips"] == 0)
            identities.append(cases)
        require(identities[0] == identities[1])
        report["checks"].append({"name": stage, "cases_per_python": len(identities[0])})
        stage = "environments"
        executables = {}
        for filename, version in (("environment.json", "3.12."), ("environment314.json", "3.14.")):
            environment = structured(filename)
            require(environment["git_head"] == revision and environment["git_tree"] == tree)
            require(environment["working_tree_status"] == "")
            require(
                type(environment["python"]) is str
                and re.match(re.escape(version) + r"[0-9]+(?:\s|$)", environment["python"])
                is not None
            )
            executables[filename] = hexadecimal(environment["executable_sha256"])
            source_hashes(reader, revision, environment["files"])
            require(
                digest(reader.blob(revision, "uv.lock")) == hexadecimal(environment["lock_sha256"])
            )
        require(executables["environment.json"] != executables["environment314.json"])
        report["checks"].append({"name": stage, "environments": 2})
        for lane in ("core-mutations", "postgres-mutations"):
            stage = lane
            mutation_report = structured(lane + "/report.json")
            require("error" not in mutation_report)
            require(mutation_report.get("state", "PASSED") == "PASSED")
            if lane == "postgres-mutations":
                require(mutation_report["state"] == "PASSED")
            identity = mutation_report.get("git_identity")
            if identity is None:
                value = mutation_report["git_base_identity"]
                identity = [value["commit"], value["tree"]]
            require(identity == [revision, tree])
            require(
                hexadecimal(mutation_report["interpreter_binary_sha256"])
                == executables["environment.json"]
            )
            require(mutation_report["interpreter"] == commands["python312"]["argv"][0])
            require(
                mutation_report["source_binding"] == "PINNED_CLEAN"
                and mutation_report["source_unchanged"] is True
            )
            source_hashes(reader, revision, mutation_report["source_hashes"], include_config=True)
            output_root, project_root = mutation_invocation(
                commands[lane]["argv"], lane, mutation_report["interpreter"]
            )
            server_run = None
            if lane == "postgres-mutations":
                server_run = posixpath.normpath(mutation_report["server_run"])
                relative_run = PurePosixPath(server_run).relative_to(output_root).parts
                require(
                    len(relative_run) == 2
                    and relative_run[0] == "server"
                    and re.fullmatch(r"run-[A-Za-z0-9_-]+", relative_run[1], re.ASCII) is not None
                )
            tool_name = (
                "tools/mutation_check.py"
                if lane == "core-mutations"
                else "tools/postgres_mutation_check.py"
            )
            expected_roster, initial_count = mutation_roster(reader.blob(revision, tool_name))
            if lane == "core-mutations":
                require(
                    hexadecimal(mutation_report["tool_sha256"])
                    == digest(reader.blob(revision, tool_name))
                )
            results = mutation_report["results"]
            require(type(results) is list and 1 <= len(results) <= 256)
            require([result["mutation"] for result in results] == expected_roster)
            require(
                integer(mutation_report["total"], 1) == len(expected_roster)
                and integer(mutation_report["killed"], 1) == len(expected_roster)
            )
            if "original_mutations" in mutation_report:
                require(
                    integer(mutation_report["original_mutations"]["total"], 1) == initial_count
                    and integer(mutation_report["original_mutations"]["killed"], 1) == initial_count
                )
            folders = set()
            for item in inventory:
                parts = PurePosixPath(item).parts
                if parts[0] == lane and item != lane + "/report.json":
                    require(len(parts) >= 4)
                    folders.add((parts[1], parts[2]))
            require(
                folders
                == {
                    (entry["name"], phase)
                    for entry in expected_roster
                    for phase in ("baseline", "mutant")
                }
            )
            names: set[str] = set()
            missing_classnames = 0
            for result in results:
                require(result["state"] == "KILLED")
                mutation = result["mutation"]
                name = safe_path(mutation["name"])
                require(len(PurePosixPath(name).parts) == 1 and name not in names)
                names.add(name)
                require(
                    digest(json.dumps(mutation, sort_keys=True).encode())
                    == hexadecimal(result["patch_sha256"])
                )
                source_name = "src/zero_day/" + safe_path(mutation["path"])
                before = reader.blob(revision, source_name)
                old, new = mutation["old"], mutation["new"]
                require(type(old) is str and type(new) is str and old != new)
                require(before.decode().count(old) == 1)
                after = before.decode().replace(old, new, 1).encode()
                require(
                    digest(before) == hexadecimal(result["source_before_sha256"])
                    and digest(after) == hexadecimal(result["source_after_sha256"])
                )
                selection = mutation["test"]
                require(type(selection) is str and "::" in selection and "\\" not in selection)
                test_name = safe_path(posixpath.normpath("tests/" + selection.split("::")[0]))
                require(PurePosixPath(test_name).parts[0] in {"tests", "integration"})
                require(
                    digest(reader.blob(revision, test_name)) == hexadecimal(result["test_sha256"])
                )
                phase_cases = []
                phase_subjects = []
                for phase, code, classification in (
                    ("baseline", 0, "SURVIVED"),
                    ("mutant", 1, "KILLED"),
                ):
                    execution = result[phase]
                    command(execution["command"])
                    phase_subjects.append(
                        mutation_command(
                            execution["command"],
                            lane,
                            name,
                            phase,
                            test_name,
                            selection,
                            output_root,
                            execution["cwd"],
                            project_root,
                            server_run,
                        )
                    )
                    require(execution["command"][0] == mutation_report["interpreter"])
                    require(
                        type(execution["returncode"]) is int
                        and execution["returncode"] == code
                        and execution["classification"] == classification
                    )
                    folder = lane + "/" + name + "/" + phase + "/"
                    for field, filename in (
                        ("junit", "junit.xml"),
                        ("stdout", "stdout.log"),
                        ("stderr", "stderr.log"),
                        ("exception_plugin", "mutation_exception_plugin.py"),
                        ("exception_classes", "junit.classes.json"),
                    ):
                        require(
                            digest(read(folder + filename))
                            == hexadecimal(execution[field + "_sha256"])
                        )
                    counts, cases, failures = junit(read(folder + "junit.xml"))
                    require(counts["errors"] == counts["skips"] == 0)
                    classes = structured(folder + "junit.classes.json")
                    require(type(classes) is list and len(classes) == failures)
                    if phase == "baseline":
                        require(failures == 0 and classes == [])
                    else:
                        require(
                            failures > 0
                            and all(
                                c in {"builtins.AssertionError", "pytest.fail"} for c in classes
                            )
                        )
                    selector = selection.split("::")[-1]
                    expected_class = test_name.removesuffix(".py").replace("/", ".")
                    containers = selection.split("::")[1:-1]
                    if containers:
                        expected_class += "." + ".".join(containers)
                    require(
                        all(
                            case == selector or case.startswith(selector + "[") for _, case in cases
                        )
                    )
                    for classname, _case in cases:
                        if classname:
                            require(classname == expected_class)
                        else:
                            missing_classnames += 1
                    phase_cases.append(cases)
                require(phase_cases[0] == phase_cases[1])
                require(phase_subjects[0] == phase_subjects[1])
            if lane == "postgres-mutations":
                if server_run is None:
                    raise AuditError("inconsistent laboratory evidence")
                producer_path = "tools/postgres_lab.py"
                # A producer absent from old pinned source has the historical protocol.
                lifecycle_protocol_version = 1
                if producer_path in mutation_report["source_hashes"]:
                    producer = reader.blob(revision, producer_path)
                    lifecycle_protocol_version = lifecycle_version(producer)
                    if lifecycle_protocol_version == 2:
                        postgres_manifest(mutation_report["server_manifest"], producer)
                        report["limitations"].append(
                            "PostgreSQL binary digests are producer records. The audit checks "
                            "their consistency without reading the original executable bytes."
                        )
                postgres_lifecycle(mutation_report, server_run, lifecycle_protocol_version)
            if missing_classnames:
                limitation = (
                    "Historical mutation JUnit omits classname: "
                    "source/test-name binding is checked; "
                    "but module/class attribution is unavailable for these cases."
                )
                if limitation not in report["limitations"]:
                    report["limitations"].append(limitation)
            report["checks"].append(
                {
                    "name": stage,
                    "detected": len(results),
                    "missing_classname_cases": missing_classnames,
                }
            )
        report["state"] = "CONSISTENT"
    except (
        AuditError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        SyntaxError,
        AttributeError,
        UnicodeError,
        RecursionError,
        ET.ParseError,
        subprocess.SubprocessError,
    ):
        report["checks"].append({"name": stage, "error": "bounded consistency check failed"})
    return report


def write_output(root: Path, output: Path, body: bytes) -> None:
    """Create a new artifacts-only output using no-follow directory descriptors."""
    absolute = output.absolute()
    relative = absolute.relative_to(root)
    name = safe_path(relative.as_posix())
    parts = PurePosixPath(name).parts
    require(len(parts) >= 2 and parts[0] == "artifacts")
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            try:
                os.mkdir(part, mode=0o700, dir_fd=fd)
            except FileExistsError:
                pass
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        leaf = os.open(
            parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd
        )
        with os.fdopen(leaf, "wb") as stream:
            stream.write(body)
    finally:
        os.close(fd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, type=Path)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    report = audit(args.repository, args.bundle)
    body = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()
    try:
        if args.output is not None:
            require(args.repository.absolute() == Path.cwd().resolve())
            write_output(Path.cwd().resolve(), args.output, body)
        else:
            print(body.decode(), end="")
    except (OSError, ValueError):
        print(json.dumps({"state": "INCONSISTENT", "error": "output scope rejected"}))
        return 1
    return 0 if report["state"] == "CONSISTENT" else 1


if __name__ == "__main__":
    raise SystemExit(main())
