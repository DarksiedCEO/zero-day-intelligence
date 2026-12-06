"""Recheck the source-bound local replay and installed wheel identity."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "0dcf15a7a095124c76e5b82a6373a0768a4fd2a7"
TREE = "66eed657c8e7f3da889f23ad62589b5d4d7f8c08"
FILES = {"312/summary.json", "312/negative.json", "314/summary.json",
         "314/negative.json"}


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
    require(len(expected) == len(set(expected)) == 85, "workflow inventory differs")
    paths = [name.decode().split("/")[-1] for name in git(
        "ls-tree", "-r", "--name-only", "-z", COMMIT, "--", "src/zero_day"
    ).split(b"\0") if name.endswith(b".py")]
    source_hashes = {
        name: hashlib.sha256(git("show", COMMIT + ":src/zero_day/" + name)).hexdigest()
        for name in paths
    }
    require(len(source_hashes) == len(paths) >= 29, "source inventory differs")
    for abi in ("312", "314"):
        summary = json.loads(bodies[f"{abi}/summary.json"])
        negative = json.loads(bodies[f"{abi}/negative.json"])
        checks = summary["checks"]
        command = summary["negative"]
        installed = summary["installed"]
        lane = ".venv" if abi == "312" else ".venv314"
        require(installed["editable"] is False
                and installed["files"] == source_hashes
                and installed["package"].endswith(
                    f"/{lane}/lib/python3.{abi[-2:]}/site-packages/zero_day"
                )
                and installed["executable"] == summary["python"]
                and len(installed["executable_sha256"]) == 64,
                "installed wheel identity differs")
        require(summary["state"] == "PASS_BUILDER_ONLY"
                and summary["source_commit"] == COMMIT
                and summary["source_tree"] == TREE
                and summary["expected_verifiers"] == 85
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
                .endswith(f"local-replay-0dcf15a-{abi}/negative.sqlite")
                and negative["mission_id"] == "synthetic-negative"
                and negative["outcome"] == "NO_DISCOVERY"
                and negative["certification"] == "HELD"
                and negative["qualification"] == "UNQUALIFIED_LABORATORY"
                and negative["synthetic"] is True,
                "local replay result differs")
    return {"state": "VERIFIED_SAME_TEAM", "commit": COMMIT,
            "python312_verifiers": 85, "python314_verifiers": 85,
            "negative_outcomes": 2,
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
