"""Source-bound inventory of primitive code paths, not execution or qualification proof.

The inventory is deliberately conservative: an entry only says which path is
declared in the installed source. It never launches a worker, grants a
capability, or asserts that a sandbox or specialist is operational.
"""

from __future__ import annotations

import ast
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from zero_day.registry import PrimitiveName, primitive_registry, registry_digest
from zero_day.specialist_qualification import definition_digest

_SOURCE_ROOT = Path(__file__).resolve().parent

ExecutionKind = Literal["ISOLATED_WORKER_PATH", "AUTHORITY_IN_PROCESS_PATH"]
PathState = Literal["DECLARED", "UNKNOWN"]


@dataclass(frozen=True)
class _PathSpec:
    name: PrimitiveName
    source: str
    owner: str | None
    entrypoint: str
    required_call: str
    kind: ExecutionKind


_PATHS: tuple[_PathSpec, ...] = (
    _PathSpec("Scout", "isolated_scout.py", "IsolatedScout", "select", "sandbox.run",
              "ISOLATED_WORKER_PATH"),
    _PathSpec("Synthesizer", "isolated_synthesis.py", "IsolatedSynthesizer",
              "_synthesize", "sandbox.run", "ISOLATED_WORKER_PATH"),
    _PathSpec("Experimenter", "primitives.py", None, "experiment", "evaluate",
              "AUTHORITY_IN_PROCESS_PATH"),
    _PathSpec("Adversary", "isolated_adversary.py", "IsolatedAdversary", "challenge",
              "sandbox.run", "ISOLATED_WORKER_PATH"),
    _PathSpec("Arbiter", "primitives.py", None, "arbitrate", "adversary",
              "AUTHORITY_IN_PROCESS_PATH"),
)

_CONTROLLERS = (
    "controller.py", "source_controller.py", "source_completion.py", "phased_controller.py"
)

# Expected direct call expressions, not claims that the surrounding branch ran.
# An absent entry is intentionally UNKNOWN rather than inferred from another
# controller or from a replay validator.
_CONTROLLER_CALLS: dict[tuple[PrimitiveName, str], str] = {
    ("Scout", "controller.py"): "scout",
    ("Scout", "source_controller.py"): "IsolatedScout.select",
    ("Scout", "phased_controller.py"): "IsolatedScout.select",
    ("Synthesizer", "controller.py"): "IsolatedSynthesizer.synthesize",
    ("Synthesizer", "source_controller.py"): "IsolatedSynthesizer._synthesize",
    ("Synthesizer", "phased_controller.py"): "IsolatedSynthesizer.synthesize",
    ("Experimenter", "controller.py"): "experiment",
    ("Adversary", "controller.py"): "IsolatedAdversary.challenge",
    ("Adversary", "source_completion.py"): "IsolatedAdversary.challenge",
    ("Adversary", "phased_controller.py"): "IsolatedAdversary.challenge",
    ("Arbiter", "controller.py"): "arbitrate",
    ("Arbiter", "source_completion.py"): "arbitrate",
    ("Arbiter", "phased_controller.py"): "arbitrate",
}


@dataclass(frozen=True)
class ControllerSiteRecord:
    controller: str
    expected_call: str | None
    source_sha256: str | None
    path_state: PathState
    execution_kind: ExecutionKind | None


@dataclass(frozen=True)
class PrimitivePathRecord:
    """A wrapper path observation; controller sites may use a different kind."""

    name: PrimitiveName
    definition_sha256: str
    registry_sha256: str
    source: str
    source_sha256: str | None
    owner: str | None
    entrypoint: str
    execution_kind: ExecutionKind
    path_state: PathState
    controller_sites: tuple[ControllerSiteRecord, ...]
    qualification: Literal["UNQUALIFIED_LABORATORY"] = "UNQUALIFIED_LABORATORY"
    activation: Literal["UNVERIFIED"] = "UNVERIFIED"
    certification: Literal["HELD"] = "HELD"


class DispatchInventoryUnavailable(ValueError):
    """The exact five-role registry cannot be established."""


def _call_name(node: ast.Call) -> str | None:
    value = node.func
    if isinstance(value, ast.Name):
        return value.id
    if (
        isinstance(value, ast.Attribute)
        and isinstance(value.value, ast.Attribute)
        and isinstance(value.value.value, ast.Name)
        and value.value.value.id == "self"
    ):
        return value.value.attr + "." + value.attr
    return None


def _declares_path(tree: ast.Module, spec: _PathSpec) -> bool:
    scope: tuple[ast.stmt, ...] = tuple(tree.body)
    if spec.owner is not None:
        classes = [
            node for node in scope
            if isinstance(node, ast.ClassDef) and node.name == spec.owner
        ]
        if len(classes) != 1:
            return False
        scope = tuple(classes[0].body)
    functions = [
        node for node in scope
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == spec.entrypoint
    ]
    if len(functions) != 1:
        return False
    return any(
        isinstance(node, ast.Call) and _call_name(node) == spec.required_call
        for node in ast.walk(functions[0])
    )


def _source_state(spec: _PathSpec) -> tuple[PathState, str | None]:
    try:
        source = (_SOURCE_ROOT / spec.source).read_bytes()
        parsed = ast.parse(source, filename=spec.source)
    except (OSError, SyntaxError, ValueError):
        return "UNKNOWN", None
    if not _declares_path(parsed, spec):
        return "UNKNOWN", hashlib.sha256(source).hexdigest()
    return "DECLARED", hashlib.sha256(source).hexdigest()


def _controller_calls(tree: ast.Module) -> set[str]:
    """Normalize only direct calls and constructor-owned method calls."""
    constructors = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id in {"IsolatedScout", "IsolatedSynthesizer", "IsolatedAdversary"}
    }
    names: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name):
            names.add(func.id)
        elif isinstance(func, ast.Attribute):
            owner = func.value
            if isinstance(owner, ast.Call) and isinstance(owner.func, ast.Name):
                if owner.func.id in constructors:
                    names.add(owner.func.id + "." + func.attr)
            elif isinstance(owner, ast.Name) and owner.id == "service":
                if "IsolatedSynthesizer" in constructors:
                    names.add("IsolatedSynthesizer." + func.attr)
    return names


def _controller_sites(name: PrimitiveName) -> tuple[ControllerSiteRecord, ...]:
    result: list[ControllerSiteRecord] = []
    for controller in _CONTROLLERS:
        expected = _CONTROLLER_CALLS.get((name, controller))
        try:
            source = (_SOURCE_ROOT / controller).read_bytes()
            parsed = ast.parse(source, filename=controller)
        except (OSError, SyntaxError, ValueError):
            result.append(ControllerSiteRecord(controller, expected, None, "UNKNOWN", None))
            continue
        calls = _controller_calls(parsed)
        state: PathState = "DECLARED" if expected is not None and expected in calls else "UNKNOWN"
        kind: ExecutionKind | None = None
        if state == "DECLARED":
            kind = (
                "ISOLATED_WORKER_PATH" if expected is not None and expected.startswith("Isolated")
                else "AUTHORITY_IN_PROCESS_PATH"
            )
        result.append(
            ControllerSiteRecord(
                controller, expected, hashlib.sha256(source).hexdigest(), state, kind
            )
        )
    return tuple(result)


def primitive_dispatch_inventory() -> tuple[PrimitivePathRecord, ...]:
    """Describe five declared source paths, never successful dispatches.

    Missing, malformed, or changed implementation source yields UNKNOWN for
    that path. A missing or noncanonical registry aborts the whole inventory.
    Static syntax observations must not be used as runtime activation proof.
    """
    try:
        definitions = primitive_registry()
        digest = registry_digest()
        by_name = {item.name: item for item in definitions}
    except (OSError, ValueError, TypeError) as exc:
        raise DispatchInventoryUnavailable("primitive registry unavailable") from exc
    if (
        len(definitions) != len(_PATHS) or len(by_name) != len(_PATHS)
        or tuple(item.name for item in definitions) != tuple(spec.name for spec in _PATHS)
    ):
        raise DispatchInventoryUnavailable("exact five-role registry required")
    result: list[PrimitivePathRecord] = []
    for spec in _PATHS:
        state, source_sha256 = _source_state(spec)
        result.append(
            PrimitivePathRecord(
                name=spec.name,
                definition_sha256=definition_digest(by_name[spec.name]),
                registry_sha256=digest,
                source=spec.source,
                source_sha256=source_sha256,
                owner=spec.owner,
                entrypoint=spec.entrypoint,
                execution_kind=spec.kind,
                path_state=state,
                controller_sites=_controller_sites(spec.name),
            )
        )
    return tuple(result)
