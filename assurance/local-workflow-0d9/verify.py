"""Check retained local workflow records; this is same-team builder evidence."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "0d9d261940bc548ec799d1165e12588814ae60cc"
TREE = "70646821638816dcea405601211b30f38d08984c"
FILES = {"verifiers.json", "negative.json", "negative-restricted.json",
         "negative-reused.json", "negative-module-reused.json"}


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def git(*arguments: str) -> bytes:
    return subprocess.run(  # noqa: S603 -- fixed local Git objects
        ["/usr/bin/git", "--no-optional-locks", *arguments],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    require(
        manifest["commit"] == COMMIT and manifest["tree"] == TREE
        and set(manifest["files"]) == FILES
        and git("rev-parse", COMMIT + "^{tree}").decode().strip() == TREE,
        "source identity differs",
    )
    for name, claim in manifest["files"].items():
        body = (HERE / name).read_bytes()
        require(
            0 < len(body) == claim["bytes"] <= 100_000
            and hashlib.sha256(body).hexdigest() == claim["sha256"],
            "record bytes differ",
        )
    workflow = git("show", COMMIT + ":.github/workflows/laboratory.yml").decode()
    expected = re.findall(
        r"^\s*- run: uv run --frozen --no-editable python "
        r"(assurance/[^ ]+/(?:verify|negative)\.py)$",
        workflow, re.M,
    )
    record = json.loads((HERE / "verifiers.json").read_bytes())
    checks = record["checks"]
    require(
        record["source_commit"] == COMMIT
        and record["source_tree"] == TREE
        and record["expected"] == 73
        and len(expected) == len(set(expected)) == 73
        and [item["path"] for item in checks] == expected
        and all(item["exit_code"] == 0 for item in checks),
        "local verifier record differs",
    )
    negative = json.loads((HERE / "negative.json").read_bytes())
    require(
        negative["outcome"] == "NO_DISCOVERY"
        and negative["certification"] == "HELD"
        and negative["synthetic"] is True,
        "negative control disposition differs",
    )
    for name in ("negative-restricted.json", "negative-reused.json",
                 "negative-module-reused.json"):
        held = json.loads((HERE / name).read_bytes())
        require(held["outcome"] == "HELD"
                and held["reason"] == "sandbox_unavailable"
                and held["certification"] == "HELD"
                and held["synthetic"] is True,
                "failed local replay attempt differs")
    return {
        "state": "VERIFIED_SAME_TEAM", "commit": COMMIT,
        "local_verifiers_passed": 73, "negative_outcome": "NO_DISCOVERY",
        "certification": "HELD",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
