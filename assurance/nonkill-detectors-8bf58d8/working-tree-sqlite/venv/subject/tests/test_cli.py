import json
import subprocess
import sys

import pytest

from zero_day.cli import main


def test_installed_package_entrypoint_imports_without_source_path():
    result = subprocess.run(
        [sys.executable, "-I", "-m", "zero_day", "--help"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "--fixture" in result.stdout


def test_cli_refuses_outside_output_without_running(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["--output", str(tmp_path.parent / "outside.json")]) == 2
    assert not (tmp_path.parent / "outside.json").exists()


def test_cli_unsupported_platform_is_held_not_success(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("zero_day.isolation.sys.platform", "unsupported")
    assert main(["--output", "artifacts/packet.json"]) == 3
    packet = json.loads((tmp_path / "artifacts/packet.json").read_text())
    assert packet["certification"] == "HELD"
    assert packet["reason"] == "sandbox_unavailable"


def test_cli_rejects_unknown_fixture():
    with pytest.raises(SystemExit) as error:
        main(["--fixture", "live"])
    assert error.value.code == 2
