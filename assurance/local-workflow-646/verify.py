"""Check retained local workflow records; this is same-team builder evidence."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "646a30f1fbc56e1b077da086d0fe30e9e7842eb6"
TREE = "6a56e4f4ab41cc83534b1ee1ccb5388bc0e6c88d"
FILES = {"verifiers.json", "negative.json"}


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
        record["source_head"] == COMMIT
        and len(expected) == len(set(expected)) == 40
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
    return {
        "state": "VERIFIED_SAME_TEAM", "commit": COMMIT,
        "local_verifiers_passed": 40, "negative_outcome": "NO_DISCOVERY",
        "certification": "HELD",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
