"""Check the retained full Python 3.14 native unit JUnit at its Git pin."""

from __future__ import annotations

import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMIT = "e2ce66f1e372fbae4ffc93bc263be37cf4054c92"
TREE = "aef8e91166ecbc9e261e424b88cd12917c0e4ea6"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    require(manifest["commit"] == COMMIT and manifest["tree"] == TREE, "source pin differs")
    actual = subprocess.run(  # noqa: S603 -- fixed Git command and source pin
        ["/usr/bin/git", "--no-optional-locks", "rev-parse", COMMIT + "^{tree}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    require(actual == TREE, "producer Git tree differs")
    body = (HERE / "unit314.xml").read_bytes()
    require(
        0 < len(body) == manifest["bytes"] <= 250_000
        and digest(body) == manifest["sha256"]
        and b"<!DOCTYPE" not in body
        and b"<!ENTITY" not in body,
        "JUnit bytes differ or are unsafe",
    )
    root = ET.fromstring(body)  # noqa: S314 -- bounded, hashed, no DTD/entities
    cases = list(root.iter("testcase"))
    require(
        len(cases) == 1423
        and all(str(case.get("classname")).startswith("tests.") for case in cases)
        and not list(root.iter("failure"))
        and not list(root.iter("error"))
        and not list(root.iter("skipped")),
        "full native unit profile did not pass",
    )
    return {
        "state": "VERIFIED_SAME_TEAM",
        "commit": COMMIT,
        "python": "3.14.4",
        "native_unit_passed": 1423,
        "certification": "HELD",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
