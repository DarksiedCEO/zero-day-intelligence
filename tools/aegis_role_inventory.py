"""Read-only AEGIS definition and local grant inventory; never reviewer activation."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path
from typing import TypedDict

from reviewer_transport import (
    AEGIS_COMMIT,
    AEGIS_TREE,
    ROLES,
    ROSTER_SHA256,
    ROSTER_TREE,
    _PinnedReader,
    canonical,
    digest,
)

ROOT = Path(__file__).resolve().parents[1]
MAX_SETTINGS_BYTES = 131_072


class Definition(TypedDict):
    name: str
    path: str
    sha256: str
    tools: list[str]


def _canonical_directory(path: Path) -> Path:
    path = Path(path).absolute()
    if (
        not path.is_dir()
        or path.resolve(strict=True) != path
        or any(part.is_symlink() for part in (path, *path.parents))
    ):
        raise ValueError("regular canonical AEGIS source directory required")
    return path


def _definition(path: str, body: bytes) -> Definition:
    if not 0 < len(body) <= 32768:
        raise ValueError("bounded AEGIS definition required")
    lines = body.decode("utf-8", errors="strict").splitlines()
    if len(lines) < 4 or lines[0] != "---":
        raise ValueError("AEGIS definition front matter required")
    try:
        end = lines.index("---", 1)
    except ValueError as exc:
        raise ValueError("AEGIS definition front matter is unclosed") from exc
    header = lines[1:end]
    names = [line.removeprefix("name: ") for line in header if line.startswith("name: ")]
    grants = [line.removeprefix("tools: ") for line in header if line.startswith("tools: ")]
    expected = Path(path).stem
    if names != [expected] or len(grants) != 1:
        raise ValueError("AEGIS definition name or tools declaration differs")
    tools = tuple(token.strip() for token in grants[0].split(","))
    if (
        not tools or any(not item or not item.isascii() for item in tools)
        or len(set(tools)) != len(tools)
    ):
        raise ValueError("ambiguous AEGIS tool grants")
    return {"name": expected, "path": path, "sha256": digest(body), "tools": list(tools)}


def _roster(reader: _PinnedReader) -> list[Definition]:
    if (
        reader.git("cat-file", "-t", AEGIS_COMMIT).strip() != b"commit"
        or reader.git("rev-parse", AEGIS_COMMIT + "^{tree}").decode().strip() != AEGIS_TREE
        or reader.git("rev-parse", AEGIS_COMMIT + ":crew/agents").decode().strip() != ROSTER_TREE
    ):
        raise ValueError("canonical AEGIS source pin mismatch")
    entries = reader.git("ls-tree", "-rz", AEGIS_COMMIT, "--", "crew/agents")
    expected = {"crew/agents/" + name + ".md" for name in ROLES}
    observed: dict[str, str] = {}
    definitions: list[Definition] = []
    for entry in entries.rstrip(b"\0").split(b"\0"):
        if not entry:
            raise ValueError("empty AEGIS roster entry")
        header, encoded_path = entry.split(b"\t", 1)
        mode, kind, _oid = header.split()
        path = encoded_path.decode("ascii", errors="strict")
        if mode != b"100644" or kind != b"blob" or path not in expected or path in observed:
            raise ValueError("unexpected AEGIS definition entry")
        body = reader.blob(AEGIS_COMMIT, path)
        observed[path] = digest(body)
        definitions.append(_definition(path, body))
    if len(observed) != 22 or digest(canonical(observed).encode()) != ROSTER_SHA256:
        raise ValueError("canonical AEGIS definition roster differs")
    if sum(item["name"].startswith("rt-") for item in definitions) != 12:
        raise ValueError("AEGIS Red Team roster differs")
    return sorted(definitions, key=lambda item: str(item["name"]))


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate settings key")
        result[key] = value
    return result


def _read_settings_no_follow(path: Path) -> bytes:
    """Read one regular bounded file without following any path component."""
    path = Path(path).absolute()
    if ".." in path.parts:
        raise ValueError("canonical settings path required")
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open("/", directory_flags)
    try:
        for part in path.parent.parts[1:]:
            child = os.open(part, directory_flags, dir_fd=directory)
            os.close(directory)
            directory = child
        leaf = os.open(
            path.name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=directory,
        )
        try:
            before = os.fstat(leaf)
            if (
                not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or not 0 <= before.st_size <= MAX_SETTINGS_BYTES
            ):
                raise ValueError("regular bounded settings file required")
            data = bytearray()
            while len(data) <= MAX_SETTINGS_BYTES:
                chunk = os.read(leaf, min(65536, MAX_SETTINGS_BYTES + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
            after = os.fstat(leaf)
            if (
                len(data) != before.st_size
                or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
            ):
                raise ValueError("settings file changed during bounded read")
            return bytes(data)
        finally:
            os.close(leaf)
    finally:
        os.close(directory)


def _settings(path: Path | None) -> dict[str, object]:
    if path is None:
        return {"state": "NOT_SUPPLIED"}
    try:
        raw = _read_settings_no_follow(path)
        value = json.loads(raw, object_pairs_hook=_unique_pairs)
        if type(value) is not dict:
            raise ValueError("settings object required")
        permissions = value.get("permissions", {})
        hooks = value.get("hooks", {})
        disabled = value.get("disableAllHooks", False)
        if type(permissions) is not dict or type(hooks) is not dict or type(disabled) is not bool:
            raise ValueError("settings grant or hook shape differs")
        allow = permissions.get("allow", [])
        deny = permissions.get("deny", [])
        pre = hooks.get("PreToolUse", [])
        if (
            type(allow) is not list or type(deny) is not list or type(pre) is not list
            or any(type(item) is not str for item in [*allow, *deny])
        ):
            raise ValueError("settings grant or hook shape differs")
        matchers: list[str] = []
        commands: list[str] = []
        for item in pre:
            if type(item) is not dict or type(item.get("matcher")) is not str:
                raise ValueError("PreToolUse hook shape differs")
            matchers.append(item["matcher"])
            tasks = item.get("hooks", [])
            if type(tasks) is not list:
                raise ValueError("PreToolUse command shape differs")
            for task in tasks:
                if type(task) is not dict or type(task.get("command")) is not str:
                    raise ValueError("PreToolUse command shape differs")
                commands.append(task["command"])
        return {
            "state": "OBSERVED_UNTRUSTED_CONFIG",
            "file_sha256": digest(raw),
            "disable_all_hooks": disabled,
            "pretooluse_wildcard": "*" in matchers,
            "pretooluse_entries": len(pre),
            "aegis_protect_referenced": any("aegis_protect.py" in item for item in commands),
            "bash_allow_count": sum(item.startswith("Bash") for item in allow),
            "bash_deny_count": sum(item.startswith("Bash") for item in deny),
            "read_allow_count": sum(item.startswith("Read") for item in allow),
            "read_deny_count": sum(item.startswith("Read") for item in deny),
        }
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        return {"state": "INVALID_OR_UNREADABLE", "error_class": type(exc).__name__}


def inventory(aegis_source: Path, settings: Path | None = None) -> dict[str, object]:
    source = _canonical_directory(aegis_source)
    definitions = _roster(_PinnedReader(source))
    grants = _settings(settings)
    return {
        "format_version": 1,
        "execution_kind": "STATIC_PINNED_GIT_OBJECT_INVENTORY",
        "aegis_commit": AEGIS_COMMIT,
        "aegis_tree": AEGIS_TREE,
        "roster_tree": ROSTER_TREE,
        "roster_sha256": ROSTER_SHA256,
        "definitions": definitions,
        "definition_count": 22,
        "red_team_count": 12,
        "roles_with_bash": sum("Bash" in item["tools"] for item in definitions),
        "roles_with_read": sum("Read" in item["tools"] for item in definitions),
        "settings": grants,
        "reviewer_activation": "UNVERIFIED",
        "qualification": "HELD",
        "certification": "NOT_CERTIFIED",
        "model_invocations": 0,
        "limitations": [
            "Static grants and hooks do not establish effective reviewer permissions.",
            "Protected answer custody, independent runtime and signer were not inspected.",
            "No AEGIS specialist was dispatched.",
        ],
    }


def _local_source() -> dict[str, str]:
    """Bind this builder tool to one clean local commit without running hooks."""
    reader = _PinnedReader(ROOT)
    if reader.git("status", "--porcelain", "--untracked-files=all").strip():
        raise ValueError("local inventory subject is not a clean commit")
    commit = reader.git("rev-parse", "HEAD").decode().strip()
    tree = reader.git("rev-parse", "HEAD^{tree}").decode().strip()
    tool_blob = reader.git("rev-parse", "HEAD:tools/aegis_role_inventory.py").decode().strip()
    actual_blob = reader.git("hash-object", "--", "tools/aegis_role_inventory.py").decode().strip()
    if (
        len(commit) != 40 or len(tree) != 40 or len(tool_blob) != 40
        or any(
            char not in "0123456789abcdef"
            for item in (commit, tree, tool_blob) for char in item
        )
        or actual_blob != tool_blob
    ):
        raise ValueError("local inventory tool differs from clean Git identity")
    return {
        "commit": commit,
        "tree": tree,
        "tool_blob": tool_blob,
        "tool_sha256": digest(Path(__file__).read_bytes()),
    }


def _write_fresh(output: Path, body: bytes) -> None:
    """Create one new file through no-follow directory descriptors."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open("/", flags)
    try:
        for part in output.parent.parts[1:]:
            child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child
        leaf = os.open(
            output.name,
            os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
            0o600,
            dir_fd=directory,
        )
        with os.fdopen(leaf, "wb") as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(directory)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aegis-source", required=True, type=Path)
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    output = args.output.absolute()
    artifacts = ROOT / "artifacts"
    if (
        output.exists() or output.is_symlink()
        or ".." in args.output.parts
        or not output.parent.is_dir()
        or output.parent.resolve(strict=True) != output.parent
        or any(part.is_symlink() for part in (output.parent, *output.parent.parents))
        or not artifacts.is_dir() or artifacts.resolve(strict=True) != artifacts
        or not output.is_relative_to(artifacts)
    ):
        parser.error("fresh output under worktree artifacts required")
    try:
        before = _local_source()
        result = inventory(args.aegis_source, args.settings)
        if _local_source() != before:
            raise ValueError("local source changed during inventory")
        result["local_source"] = before
        body = (json.dumps(result, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode()
        _write_fresh(output, body)
    except (OSError, ValueError) as exc:
        print(f"HELD: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print("AEGIS static roster recorded; reviewer activation UNVERIFIED; qualification HELD.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
