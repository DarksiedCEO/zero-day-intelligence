#!/usr/bin/env python3
"""Supplement two AEGIS mutation gaps without changing its pinned source.

Original-harness results remain separate. In particular, a wrong-type authentic
Git object may remain rejected after removing the redundant early type guard.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

PINNED_COMMIT = "7085b69661fb7e83557f74e0a75b74c7ca9e8e6a"
PINNED_TREE = "9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784"
MUTANT_NAMES = ("fs-unisolated-allowed", "object-type-unchecked")
_GIT_COMMANDS: list[dict[str, object]] = []


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(repo: Path, *args: str, strip_output: bool = True) -> str:
    executable = shutil.which("git")
    if executable is None:
        raise RuntimeError("git executable unavailable")
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(
        {
            "GIT_AUTHOR_NAME": "Genesis fixture",
            "GIT_AUTHOR_EMAIL": "fixture@invalid",
            "GIT_COMMITTER_NAME": "Genesis fixture",
            "GIT_COMMITTER_EMAIL": "fixture@invalid",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_NO_REPLACE_OBJECTS": "1",
        }
    )
    command = [executable, "-C", str(repo), *args]
    run = subprocess.run(command, capture_output=True, text=True, timeout=30, env=env)  # noqa: S603
    _GIT_COMMANDS.append(
        {
            "command": command,
            "exit_code": run.returncode,
            "stdout": run.stdout,
            "stderr": run.stderr,
        }
    )
    if run.returncode:
        raise RuntimeError(f"local git command failed with exit {run.returncode}")
    return run.stdout.strip() if strip_output else run.stdout


def _subject(workspace: Path) -> tuple[Path, str]:
    repo = workspace / "subject"
    repo.mkdir(parents=True)
    (repo / "fixture.py").write_text("value = 1\n")
    _git(repo, "init", "-q")
    _git(repo, "add", "fixture.py")
    _git(repo, "commit", "-q", "-m", "public synthetic guard probe")
    return repo, _git(repo, "rev-parse", "HEAD")


def apply_mutation(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError("exact mutation target must occur once")
    return source.replace(old, new, 1)


def load_module(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("aegis_gap_probe", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load explicitly supplied probe module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def probe_filesystem_guard(module: ModuleType, workspace: Path) -> dict[str, object]:
    """Exercise actual validator admission with a controlled unisolated backend.

    The finding list is empty and the replacement backend refuses every run.
    Thus even the deliberately mutated validator cannot execute unsafe code.
    """
    repo, subject_sha = _subject(workspace)
    agents, evidence = workspace / "agents", workspace / "evidence"
    agents.mkdir()
    evidence.mkdir()
    agent = agents / "aegis-source.md"
    agent.write_text(
        "---\nname: aegis-source\ngate: functional\nfinding_ids: fixture\n---\n"
        "Synthetic validator contract fixture; no agent participation claimed.\n"
    )
    digest = sha256(agent)
    output = {
        "agent": "aegis-source",
        "agent_file_sha256": digest,
        "subject_sha": subject_sha,
        "calibration": "UNCALIBRATED",
        "findings": [],
        "gate_records": [
            {
                "name": "functional",
                "state": "INSUFFICIENT_EVIDENCE",
                "required_level": 3,
                "observed_level": 0,
                "subject_sha": subject_sha,
                "producer": "llm",
                "producer_id": f"aegis-source@{digest[:12]}",
                "evidence": [],
            }
        ],
        "unverified": ["synthetic admission control only"],
    }
    brief = {"subject_sha": subject_sha, "clone_path": str(repo), "evidence_dir": str(evidence)}
    (workspace / "brief.json").write_text(json.dumps(brief, indent=2) + "\n")
    (workspace / "finder-fixture.json").write_text(json.dumps(output, indent=2) + "\n")

    class UnisolatedBackend:
        kind = "controlled-no-filesystem-isolation"
        fs_isolated = False
        commands_executed = 0

        def self_test(self) -> tuple[bool, list[str]]:
            return True, ["controlled network-only backend; filesystem intentionally unisolated"]

        def run(self, *_args: object, **_kwargs: object) -> None:
            raise RuntimeError("probe forbids all replay command execution")

    original = module.__dict__["Sandbox"]
    try:
        module.__dict__["Sandbox"] = UnisolatedBackend
        result, code = module.validate(
            json.dumps(output), brief, agents, repo, None, True, 2, False
        )
    finally:
        module.__dict__["Sandbox"] = original
    return {
        "exit_code": code,
        "status": result["status"],
        "filesystem_refusal": any(
            "filesystem is not isolated" in str(reason)
            for reason in result.get("rejected_because", [])
        ),
        "validator_output": result,
        "subject_sha": subject_sha,
        "replay_commands_executed": UnisolatedBackend.commands_executed,
    }


def probe_wrong_object_type(module: ModuleType, workspace: Path) -> dict[str, object]:
    """Supply a real Git blob where Subject.files expects a commit object."""
    repo, _ = _subject(workspace)
    blob = _git(repo, "rev-parse", "HEAD:fixture.py")
    actual_type = _git(repo, "cat-file", "-t", blob)
    subject = module.Subject(repo, blob)
    files = subject.files()
    return {
        "object_sha": blob,
        "object_type": actual_type,
        "expected_type": "commit",
        "rejected": files is None,
        "integrity_error": subject.integrity_error,
        "files_returned": None if files is None else sorted(files),
    }


def assess_results(results: dict[str, dict[str, Any]]) -> dict[str, object]:
    fs = (
        results["base-fs"].get("exit_code") == 3
        and results["base-fs"].get("filesystem_refusal") is True
        and results["mutant-fs"].get("exit_code") == 0
        and results["mutant-fs"].get("status") == "ACCEPTED"
    )
    object_still_rejected = (
        results["base-object"].get("rejected") is True
        and results["mutant-object"].get("rejected") is True
    )
    return {
        "expectations_met": fs and object_still_rejected,
        "fs-unisolated-allowed": "KILLED_BY_SUPPLEMENT" if fs else "INCONCLUSIVE",
        "object-type-unchecked": (
            "EQUIVALENT_BEHAVIOR_OBSERVED"
            if object_still_rejected
            else "UNEXPECTED_ACCEPTANCE_OR_BASE_FAILURE"
        ),
        "original_mutation_totals": "not recomputed or relabeled by this supplement",
    }


def _verified_source(source: Path) -> dict[str, tuple[str, str, str]]:
    if _git(source, "rev-parse", "HEAD") != PINNED_COMMIT:
        raise ValueError("AEGIS source commit does not match the authorized pin")
    if _git(source, "rev-parse", "HEAD^{tree}") != PINNED_TREE:
        raise ValueError("AEGIS source tree does not match the authorized pin")
    paths = ("engine/aegis_findings.py", "tools/mutation_check.py")
    for relative in paths:
        committed = _git(source, "show", f"{PINNED_COMMIT}:{relative}", strip_output=False)
        if (source / relative).read_bytes() != committed.encode():
            raise ValueError(f"AEGIS pinned file differs from committed bytes: {relative}")
    tree = ast.parse((source / "tools/mutation_check.py").read_text())
    definitions = next(
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "MUTANTS" for target in node.targets)
    )
    mutants = ast.literal_eval(definitions)
    selected = {
        name: (relative, old, new) for relative, name, old, new in mutants if name in MUTANT_NAMES
    }
    if set(selected) != set(MUTANT_NAMES):
        raise ValueError("requested exact mutants missing from the pinned harness")
    return selected


def _protect_output(source: Path, output: Path) -> None:
    """Reject canonical source and Git storage aliases before creating output."""
    protected = [source.resolve()]
    for option in ("--absolute-git-dir", "--git-common-dir"):
        location = Path(_git(source, "rev-parse", option))
        protected.append(
            (source / location).resolve() if not location.is_absolute() else location.resolve()
        )
    for root in protected:
        root_key = str(root).casefold()
        output_key = str(output.resolve()).casefold()
        if output_key == root_key or output_key.startswith(root_key + "/"):
            raise ValueError("output lies inside protected source or Git storage")
        for ancestor in (output, *output.parents):
            if ancestor.exists() and ancestor.samefile(root):
                raise ValueError("output aliases protected source or Git storage")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aegis-source", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--probe-kind", choices=("fs", "object"), help=argparse.SUPPRESS)
    parser.add_argument("--module-path", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--workspace", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.probe_kind:
        if args.module_path is None or args.workspace is None:
            parser.error("internal probe needs module path and workspace")
        args.workspace.mkdir(parents=True)
        module = load_module(args.module_path)
        result = (
            probe_filesystem_guard(module, args.workspace)
            if args.probe_kind == "fs"
            else probe_wrong_object_type(module, args.workspace)
        )
        result["git_commands"] = _GIT_COMMANDS
        result["module_sha256"] = sha256(args.module_path)
        print(json.dumps(result, indent=2))
        return 0
    if args.aegis_source is None or args.output_dir is None:
        parser.error("--aegis-source and --output-dir are required")
    source, output = args.aegis_source.resolve(), args.output_dir.resolve()
    _protect_output(source, output)
    mutants = _verified_source(source)
    if output.exists():
        raise ValueError("output directory must be new to preserve earlier evidence")
    output.mkdir(parents=True)
    source_text = (source / "engine/aegis_findings.py").read_text()
    results: dict[str, dict[str, Any]] = {}
    receipts: list[dict[str, object]] = []
    variants = (
        ("base-fs", "fs", None),
        ("mutant-fs", "fs", MUTANT_NAMES[0]),
        ("base-object", "object", None),
        ("mutant-object", "object", MUTANT_NAMES[1]),
    )
    for name, kind, mutant in variants:
        module_path = output / f"{name}.py"
        text = source_text
        if mutant:
            relative, old, new = mutants[mutant]
            if relative != "engine/aegis_findings.py":
                raise ValueError("unexpected mutation target")
            text = apply_mutation(text, old, new)
        module_path.write_text(text)
        command = [
            sys.executable,
            "-I",
            str(Path(__file__).resolve()),
            "--probe-kind",
            kind,
            "--module-path",
            str(module_path),
            "--workspace",
            str(output / name),
        ]
        run = subprocess.run(command, capture_output=True, text=True, timeout=90)  # noqa: S603
        stdout, stderr = output / f"{name}.stdout.json", output / f"{name}.stderr.log"
        stdout.write_text(run.stdout)
        stderr.write_text(run.stderr)
        receipts.append(
            {
                "command": command,
                "exit_code": run.returncode,
                "stdout": str(stdout),
                "stdout_sha256": sha256(stdout),
                "stderr": str(stderr),
                "stderr_sha256": sha256(stderr),
                "module_sha256": sha256(module_path),
            }
        )
        if run.returncode != 0:
            raise RuntimeError(f"probe {name} failed; raw evidence preserved at {output}")
        results[name] = json.loads(run.stdout)
    assessment = assess_results(results)
    report = {
        "aegis_commit": PINNED_COMMIT,
        "aegis_tree": PINNED_TREE,
        "pinned_validator_sha256": sha256(source / "engine/aegis_findings.py"),
        "supplement_sha256": sha256(Path(__file__)),
        "results": results,
        "assessment": assessment,
        "receipts": receipts,
        "source_checks": _GIT_COMMANDS,
        "limits": [
            "Builder-side supplement, not certification.",
            "No specialist invocation or scoring was performed.",
            "Filesystem backend is a controlled stub; no unisolated repro runs.",
            "Wrong-type rejection preserved by hash verification is not labeled a kill.",
        ],
    }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(assessment, indent=2))
    return 0 if assessment["expectations_met"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
