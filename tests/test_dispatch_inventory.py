"""A declared source path is not a qualified or activated specialist."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

import zero_day.dispatch_inventory as inventory
from zero_day.registry import primitive_registry, registry_digest


def test_exact_five_paths_are_declared_without_activation() -> None:
    records = inventory.primitive_dispatch_inventory()
    assert tuple(item.name for item in records) == tuple(
        item.name for item in primitive_registry()
    )
    assert len(records) == 5
    assert tuple(item.execution_kind for item in records) == (
        "ISOLATED_WORKER_PATH", "ISOLATED_WORKER_PATH",
        "AUTHORITY_IN_PROCESS_PATH", "ISOLATED_WORKER_PATH",
        "AUTHORITY_IN_PROCESS_PATH",
    )
    assert all(item.path_state == "DECLARED" for item in records)
    assert all(item.source_sha256 is not None for item in records)
    assert all(item.registry_sha256 == registry_digest() for item in records)
    assert all(item.qualification == "UNQUALIFIED_LABORATORY" for item in records)
    assert all(item.activation == "UNVERIFIED" for item in records)
    assert all(item.certification == "HELD" for item in records)
    declared = {
        item.name: tuple(site.controller for site in item.controller_sites
                         if site.path_state == "DECLARED")
        for item in records
    }
    assert declared == {
        "Scout": ("controller.py", "source_controller.py", "phased_controller.py"),
        "Synthesizer": ("controller.py", "source_controller.py", "phased_controller.py"),
        "Experimenter": ("controller.py",),
        "Adversary": ("controller.py", "source_completion.py", "phased_controller.py"),
        "Arbiter": ("controller.py", "source_completion.py", "phased_controller.py"),
    }
    assert all(len(item.controller_sites) == 4 for item in records)
    scout_sites = records[0].controller_sites
    assert scout_sites[0].execution_kind == "AUTHORITY_IN_PROCESS_PATH"
    assert scout_sites[1].execution_kind == "ISOLATED_WORKER_PATH"
    assert scout_sites[2].execution_kind is None
    assert scout_sites[3].execution_kind == "ISOLATED_WORKER_PATH"
    assert all(
        site.execution_kind is None
        for item in records for site in item.controller_sites if site.path_state == "UNKNOWN"
    )
    with pytest.raises(FrozenInstanceError):
        records[0].activation = "ACTIVE"  # type: ignore[misc]


def test_missing_source_fails_closed_to_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(inventory, "_SOURCE_ROOT", tmp_path)
    records = inventory.primitive_dispatch_inventory()
    assert len(records) == 5
    assert all(item.path_state == "UNKNOWN" and item.source_sha256 is None for item in records)
    assert all(item.activation == "UNVERIFIED" for item in records)
    assert all(
        site.path_state == "UNKNOWN" and site.source_sha256 is None
        for item in records for site in item.controller_sites
    )


def test_removed_isolated_launch_does_not_stay_declared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in {spec.source for spec in inventory._PATHS}:
        (tmp_path / name).write_bytes((inventory._SOURCE_ROOT / name).read_bytes())
    target = tmp_path / "isolated_adversary.py"
    target.write_text(target.read_text().replace("self.sandbox.run(", "self.sandbox.skip("))
    monkeypatch.setattr(inventory, "_SOURCE_ROOT", tmp_path)
    records = inventory.primitive_dispatch_inventory()
    assert [item.name for item in records if item.path_state == "UNKNOWN"] == ["Adversary"]
    assert all(item.activation == "UNVERIFIED" for item in records)


def test_broken_registry_never_returns_an_inventory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inventory, "primitive_registry", lambda: ())
    with pytest.raises(inventory.DispatchInventoryUnavailable):
        inventory.primitive_dispatch_inventory()


def test_removed_controller_call_marks_only_that_site_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in {spec.source for spec in inventory._PATHS} | set(inventory._CONTROLLERS):
        (tmp_path / name).write_bytes((inventory._SOURCE_ROOT / name).read_bytes())
    controller = tmp_path / "source_completion.py"
    original = controller.read_text()
    assert "IsolatedAdversary(self._preparation._sandbox).challenge(" in original
    controller.write_text(
        original.replace(
            "IsolatedAdversary(self._preparation._sandbox).challenge(",
            "IsolatedAdversary(self._preparation._sandbox).skip(",
        )
    )
    monkeypatch.setattr(inventory, "_SOURCE_ROOT", tmp_path)
    records = inventory.primitive_dispatch_inventory()
    adversary = next(item for item in records if item.name == "Adversary")
    assert adversary.path_state == "DECLARED"
    assert tuple(site.path_state for site in adversary.controller_sites) == (
        "DECLARED", "UNKNOWN", "UNKNOWN", "DECLARED"
    )
    assert adversary.activation == "UNVERIFIED"
    assert adversary.controller_sites[2].execution_kind is None
