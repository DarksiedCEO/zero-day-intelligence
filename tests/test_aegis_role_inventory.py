"""Static AEGIS grant inventory must never imply reviewer activation."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest


def load():
    tools = Path(__file__).resolve().parents[1] / "tools"
    sys.path.insert(0, str(tools))
    spec = importlib.util.spec_from_file_location(
        "aegis_role_inventory", tools / "aegis_role_inventory.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class FakeReader:
    def __init__(self, module):
        self.module = module
        self.bodies = {
            "crew/agents/" + role + ".md": (
                f"---\nname: {role}\ntools: Read, Grep, Glob, Bash\n---\n# {role}\n"
            ).encode()
            for role in module.ROLES
        }
        self.tree = module.AEGIS_TREE
        self.omit = None
        self.extra = None

    def git(self, *arguments):
        if arguments == ("cat-file", "-t", self.module.AEGIS_COMMIT):
            return b"commit\n"
        if arguments == ("rev-parse", self.module.AEGIS_COMMIT + "^{tree}"):
            return (self.tree + "\n").encode()
        if arguments == ("rev-parse", self.module.AEGIS_COMMIT + ":crew/agents"):
            return (self.module.ROSTER_TREE + "\n").encode()
        if arguments == ("ls-tree", "-rz", self.module.AEGIS_COMMIT, "--", "crew/agents"):
            paths = sorted(set(self.bodies) - ({self.omit} if self.omit else set()))
            if self.extra:
                paths.append(self.extra)
            return b"".join(
                b"100644 blob " + b"0" * 40 + b"\t" + path.encode() + b"\0"
                for path in paths
            )
        raise AssertionError(arguments)

    def blob(self, revision, path):
        assert revision == self.module.AEGIS_COMMIT
        return self.bodies[path]


def synthetic_reader(module, monkeypatch):
    reader = FakeReader(module)
    expected = {path: module.digest(body) for path, body in reader.bodies.items()}
    monkeypatch.setattr(module, "ROSTER_SHA256", module.digest(module.canonical(expected).encode()))
    return reader


def test_exact_synthetic_roster_records_per_role_hash_and_grants(monkeypatch):
    module = load()
    reader = synthetic_reader(module, monkeypatch)
    roles = module._roster(reader)
    assert len(roles) == 22
    assert sum(role["name"].startswith("rt-") for role in roles) == 12
    assert all(role["tools"] == ["Read", "Grep", "Glob", "Bash"] for role in roles)
    assert all(role["sha256"] == module.digest(reader.bodies[role["path"]]) for role in roles)


@pytest.mark.parametrize("fault", ["tree", "missing", "extra", "body", "tools", "name"])
def test_roster_change_or_malformed_definition_fails_closed(monkeypatch, fault):
    module = load()
    reader = synthetic_reader(module, monkeypatch)
    target = sorted(reader.bodies)[0]
    if fault == "tree":
        reader.tree = "0" * 40
    elif fault == "missing":
        reader.omit = target
    elif fault == "extra":
        reader.extra = "crew/agents/unregistered.md"
    elif fault == "body":
        reader.bodies[target] += b"changed\n"
    elif fault == "tools":
        reader.bodies[target] = reader.bodies[target].replace(
            b"Read, Grep, Glob, Bash", b"Read, Bash, Bash"
        )
    else:
        reader.bodies[target] = reader.bodies[target].replace(
            f"name: {Path(target).stem}".encode(), b"name: somebody_else"
        )
    with pytest.raises(ValueError):
        module._roster(reader)


def test_settings_observation_is_sanitized_and_never_promotion(tmp_path, monkeypatch):
    module = load()
    reader = synthetic_reader(module, monkeypatch)
    monkeypatch.setattr(module, "_PinnedReader", lambda _path: reader)
    settings = tmp_path / "settings.json"
    decoy_path = "/private/hidden/answer-key"
    settings.write_text(json.dumps({
        "permissions": {"allow": ["Read(*)", "Bash(*)"], "deny": ["Bash(rm *)"]},
        "disableAllHooks": False,
        "hooks": {"PreToolUse": [{"matcher": "*", "hooks": [
            {"type": "command", "command": "python aegis_protect.py " + decoy_path}
        ]}]},
    }))
    result = module.inventory(tmp_path, settings)
    assert result["definition_count"] == 22 and result["red_team_count"] == 12
    assert result["roles_with_bash"] == 22
    assert result["reviewer_activation"] == "UNVERIFIED"
    assert result["qualification"] == "HELD"
    assert result["certification"] == "NOT_CERTIFIED"
    assert result["model_invocations"] == 0
    assert result["settings"]["pretooluse_wildcard"] is True
    assert result["settings"]["aegis_protect_referenced"] is True
    assert result["settings"]["bash_allow_count"] == 1
    assert decoy_path not in json.dumps(result)
    assert module.inventory(tmp_path)["settings"] == {"state": "NOT_SUPPLIED"}


@pytest.mark.parametrize("raw", [
    '{"permissions": {}, "permissions": {}}',
    '{"disableAllHooks": "false"}',
    '{"hooks": {"PreToolUse": [{"matcher": "*", "hooks": "bad"}]}}',
    '{"permissions": {"allow": [5]}}',
])
def test_invalid_or_ambiguous_settings_remain_held(tmp_path, monkeypatch, raw):
    module = load()
    reader = synthetic_reader(module, monkeypatch)
    monkeypatch.setattr(module, "_PinnedReader", lambda _path: reader)
    settings = tmp_path / "settings.json"
    settings.write_text(raw)
    result = module.inventory(tmp_path, settings)
    assert result["settings"]["state"] == "INVALID_OR_UNREADABLE"
    assert result["reviewer_activation"] == "UNVERIFIED"
    assert result["qualification"] == "HELD"


def test_settings_symlink_swap_at_open_cannot_read_decoy(tmp_path, monkeypatch):
    module = load()
    reader = synthetic_reader(module, monkeypatch)
    monkeypatch.setattr(module, "_PinnedReader", lambda _path: reader)
    settings = tmp_path / "settings.json"
    settings.write_text("{}")
    decoy = tmp_path / "decoy.json"
    marker = "private-decoy-marker"
    decoy.write_text('{"marker":"' + marker + '"}')
    original_open = module.os.open

    def swapped_open(path, flags, *args, **kwargs):
        if path == settings.name and "dir_fd" in kwargs:
            settings.unlink()
            settings.symlink_to(decoy)
        return original_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(module.os, "open", swapped_open)
    result = module.inventory(tmp_path, settings)
    assert result["settings"]["state"] == "INVALID_OR_UNREADABLE"
    assert marker not in json.dumps(result)
    assert result["reviewer_activation"] == "UNVERIFIED"


def test_settings_hardlink_and_oversized_file_are_held(tmp_path, monkeypatch):
    module = load()
    reader = synthetic_reader(module, monkeypatch)
    monkeypatch.setattr(module, "_PinnedReader", lambda _path: reader)
    settings = tmp_path / "settings.json"
    settings.write_text("{}")
    linked = tmp_path / "linked.json"
    linked.hardlink_to(settings)
    assert module.inventory(tmp_path, settings)["settings"]["state"] == "INVALID_OR_UNREADABLE"
    linked.unlink()
    settings.write_bytes(b" " * (module.MAX_SETTINGS_BYTES + 1))
    assert module.inventory(tmp_path, settings)["settings"]["state"] == "INVALID_OR_UNREADABLE"


def test_cli_writes_only_fresh_local_held_record(tmp_path, monkeypatch):
    module = load()
    reader = synthetic_reader(module, monkeypatch)
    monkeypatch.setattr(module, "_PinnedReader", lambda _path: reader)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "_local_source", lambda: {"commit": "a" * 40, "tree": "b" * 40})
    (tmp_path / "artifacts").mkdir()
    output = tmp_path / "artifacts" / "inventory.json"
    args = ["--aegis-source", str(tmp_path), "--output", str(output)]
    assert module.main(args) == 0
    saved = json.loads(output.read_text())
    assert saved["reviewer_activation"] == "UNVERIFIED"
    assert saved["settings"] == {"state": "NOT_SUPPLIED"}
    with pytest.raises(SystemExit):
        module.main(args)


def test_cli_rejects_symlinked_output_parent_and_settings(tmp_path, monkeypatch):
    module = load()
    reader = synthetic_reader(module, monkeypatch)
    monkeypatch.setattr(module, "_PinnedReader", lambda _path: reader)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "_local_source", lambda: {"commit": "a" * 40, "tree": "b" * 40})
    (tmp_path / "artifacts").mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / "artifacts" / "alias").symlink_to(outside, target_is_directory=True)
    with pytest.raises(SystemExit):
        module.main([
            "--aegis-source", str(tmp_path),
            "--output", str(tmp_path / "artifacts" / "alias" / "inventory.json"),
        ])
    assert not (outside / "inventory.json").exists()
    actual = tmp_path / "settings.json"
    actual.write_text("{}")
    alias = tmp_path / "settings-alias.json"
    alias.symlink_to(actual)
    assert module.inventory(tmp_path, alias)["settings"]["state"] == "INVALID_OR_UNREADABLE"


def test_cli_rejects_source_change_before_publication(tmp_path, monkeypatch):
    module = load()
    reader = synthetic_reader(module, monkeypatch)
    monkeypatch.setattr(module, "_PinnedReader", lambda _path: reader)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    (tmp_path / "artifacts").mkdir()
    identities = iter([
        {"commit": "a" * 40, "tree": "b" * 40},
        {"commit": "c" * 40, "tree": "d" * 40},
    ])
    monkeypatch.setattr(module, "_local_source", lambda: next(identities))
    output = tmp_path / "artifacts" / "inventory.json"
    assert module.main(["--aegis-source", str(tmp_path), "--output", str(output)]) == 1
    assert not output.exists()


def test_exclusive_output_refuses_leaf_symlink_swapped_after_preflight(tmp_path, monkeypatch):
    module = load()
    reader = synthetic_reader(module, monkeypatch)
    monkeypatch.setattr(module, "_PinnedReader", lambda _path: reader)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "_local_source", lambda: {"commit": "a" * 40, "tree": "b" * 40})
    (tmp_path / "artifacts").mkdir()
    output = tmp_path / "artifacts" / "inventory.json"
    outside = tmp_path / "outside.json"
    outside.write_text("untouched")
    original_open = module.os.open

    def swapped_open(path, flags, *args, **kwargs):
        if path == output.name and flags & module.os.O_CREAT:
            output.symlink_to(outside)
        return original_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(module.os, "open", swapped_open)
    assert module.main(["--aegis-source", str(tmp_path), "--output", str(output)]) == 1
    assert outside.read_text() == "untouched"
