"""Check both retained full native unit profiles at the reviewer symlink-control source pin."""

from __future__ import annotations

import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "71acb78b2fb3355b71e27db45665a57afd423bfb"
TREE = "18ba88b7b870c2ec2152d4b974b15e7aa9d4b148"
NAMES = {"unit312.xml", "unit314.xml"}


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    actual = subprocess.run(  # noqa: S603 -- fixed Git identity check
        ["/usr/bin/git", "--no-optional-locks", "rev-parse", COMMIT + "^{tree}"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip()
    require(
        manifest["commit"] == COMMIT and manifest["tree"] == TREE
        and set(manifest["files"]) == NAMES and actual == TREE,
        "source identity differs",
    )
    for name in sorted(NAMES):
        body = (HERE / name).read_bytes()
        claim = manifest["files"][name]
        require(
            0 < len(body) == claim["bytes"] <= 250_000
            and hashlib.sha256(body).hexdigest() == claim["sha256"]
            and b"<!DOCTYPE" not in body and b"<!ENTITY" not in body,
            "JUnit bytes differ or are unsafe",
        )
        root = ET.fromstring(body)  # noqa: S314 -- bounded, hashed, no DTD/entities
        cases = list(root.iter("testcase"))
        require(
            len(cases) == 1452
            and all(str(case.get("classname")).startswith("tests.") for case in cases)
            and not list(root.iter("failure"))
            and not list(root.iter("error"))
            and not list(root.iter("skipped")),
            "full native unit profile did not pass",
        )
    return {
        "state": "VERIFIED_SAME_TEAM", "commit": COMMIT,
        "python_312_passed": 1452, "python_314_passed": 1452,
        "certification": "HELD",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
