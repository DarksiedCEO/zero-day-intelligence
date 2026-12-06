"""Recheck the two successful local replay records and the failed first launch."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "dee092428e73349073483dc6cf21f2cdc27763b5"
TREE = "ec092096cd1ac1a376d77f631c3750901d952051"
FAILED_COMMIT = "cf83208ed54ac409443cb88d51216973fa5d1083"
FILES = {"312/summary.json", "312/negative.json", "314/summary.json",
         "314/negative.json", "failed/summary.json"}


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def git(*args: str) -> bytes:
    return subprocess.run(  # noqa: S603 -- fixed local Git object inspection
        ["/usr/bin/git", "--no-optional-locks", *args], cwd=ROOT,
        capture_output=True, check=True,
    ).stdout


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    require(manifest["commit"] == COMMIT and manifest["tree"] == TREE
            and manifest["failed_commit"] == FAILED_COMMIT
            and git("rev-parse", COMMIT + "^{tree}").decode().strip() == TREE
            and set(manifest["files"]) == FILES, "source identity differs")
    raw = (HERE / "raw.zip").read_bytes()
    require(len(raw) == manifest["archive_bytes"] <= 300_000
            and hashlib.sha256(raw).hexdigest() == manifest["archive_sha256"],
            "archive changed")
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        names = archive.namelist()
        require(len(names) == len(FILES) and set(names) == FILES,
                "raw inventory differs")
        bodies = {}
        for name in names:
            info = archive.getinfo(name)
            require(info.file_size <= 150_000, "raw member exceeds capacity")
            body = archive.read(info)
            claim = manifest["files"][name]
            require(len(body) == claim["bytes"]
                    and hashlib.sha256(body).hexdigest() == claim["sha256"],
                    "raw member changed")
            bodies[name] = body
    workflow = git("show", COMMIT + ":.github/workflows/laboratory.yml").decode()
    expected = re.findall(
        r"^\s*- run: uv run --frozen --no-editable python "
        r"(assurance/[^ ]+/(?:verify|negative)\.py)$", workflow, re.M,
    )
    require(len(expected) == len(set(expected)) == 75, "workflow inventory differs")
    for abi in ("312", "314"):
        summary = json.loads(bodies[f"{abi}/summary.json"])
        negative = json.loads(bodies[f"{abi}/negative.json"])
        checks = summary["checks"]
        command = summary["negative"]
        require(summary["state"] == "PASS_BUILDER_ONLY"
                and summary["source_commit"] == COMMIT
                and summary["source_tree"] == TREE
                and summary["expected_verifiers"] == 75
                and summary["certification"] == "HELD"
                and [item["path"] for item in checks] == expected
                and all(item["returncode"] == 0 and item["timed_out"] is False
                        and item["output_within_limit"] is True for item in checks)
                and command["returncode"] == 0
                and command["timed_out"] is False
                and command["output_within_limit"] is True
                and command["argv"][0].endswith(
                    ".venv/bin/python" if abi == "312" else ".venv314/bin/python"
                )
                and command["argv"][command["argv"].index("--database") + 1]
                .endswith(f"replay-dee0924-native-{abi}/negative.sqlite")
                and negative["mission_id"] == "synthetic-negative"
                and negative["outcome"] == "NO_DISCOVERY"
                and negative["certification"] == "HELD"
                and negative["qualification"] == "UNQUALIFIED_LABORATORY"
                and negative["synthetic"] is True,
                "local replay result differs")
    failed = json.loads(bodies["failed/summary.json"])
    require(failed["source_commit"] == FAILED_COMMIT
            and failed["state"] == "FAILED"
            and failed["error_type"] == "ReplayDenied"
            and len(failed["checks"]) == 3
            and failed["checks"][-1]["returncode"] == 1
            and failed["negative"] is None,
            "failed first launch was hidden or altered")
    return {"state": "VERIFIED_SAME_TEAM", "commit": COMMIT,
            "python312_verifiers": 75, "python314_verifiers": 75,
            "negative_outcomes": 2, "failed_launches_retained": 1,
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
