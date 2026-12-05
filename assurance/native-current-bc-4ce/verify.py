"""Check retained native JUnit outcomes, including both SDK selection failures."""

from __future__ import annotations

import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PINS = {
    "unit": ("bc245607921fa25464d866a44532adad4f277b6d",
             "0baee656b83795ff2d19ed7bcc191c1ff52f4248"),
    "postgres": ("4ce6cc5938a863c537b4598dff7dd46bf03ff8da",
                 "be3d82289a4ce1ba247da6f6ed7442076c9852c0"),
}
FILES = {
    "unit-default-sdk.xml", "unit-sdkroot-ignored.xml",
    "unit-selected-sdk154.xml", "postgres-full.xml",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(value: object, message: str) -> None:
    if not value:
        raise ValueError(message)


def cases(data: bytes) -> tuple[list[ET.Element], list[ET.Element]]:
    require(len(data) <= 500_000 and b"<!DOCTYPE" not in data
            and b"<!ENTITY" not in data, "unsafe JUnit structure")
    root = ET.fromstring(data)  # noqa: S314 -- bounded, hashed, no DTD/entities
    selected = list(root.iter("testcase"))
    failures = list(root.iter("failure"))
    require(bool(selected) and not list(root.iter("error"))
            and not list(root.iter("skipped")), "JUnit did not execute cleanly")
    return selected, failures


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    require(manifest["pins"] == {kind: {"commit": commit, "tree": tree}
            for kind, (commit, tree) in PINS.items()}
            and set(manifest["files"]) == FILES, "packet pin or inventory differs")
    for commit, tree in PINS.values():
        actual = subprocess.run(  # noqa: S603 -- fixed Git command and constant pin
            ["/usr/bin/git", "--no-optional-locks", "rev-parse", commit + "^{tree}"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip()
        require(actual == tree, "producer Git tree differs")
    raw = (HERE / "raw.zip").read_bytes()
    require(len(raw) == manifest["archive_bytes"]
            and digest(raw) == manifest["archive_sha256"], "raw archive differs")
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        names = archive.namelist()
        require(len(names) == len(FILES) and set(names) == FILES,
                "raw member inventory differs")
        data: dict[str, bytes] = {}
        for name in sorted(FILES):
            info = archive.getinfo(name)
            require(info.file_size <= 500_000, "JUnit exceeds capacity")
            body = archive.read(info)
            claim = manifest["files"][name]
            require(len(body) == claim["bytes"] and digest(body) == claim["sha256"],
                    "JUnit bytes changed")
            data[name] = body
    for name in ("unit-default-sdk.xml", "unit-sdkroot-ignored.xml"):
        selected, failed = cases(data[name])
        require(len(selected) == 1420 and len(failed) == 31
                and all(case.get("classname") == "tests.test_owned_sysv_shm"
                        for case in selected if case.find("failure") is not None)
                and all("MacOSX27.0.sdk" in (failure.get("message") or "")
                        and "unknown architecture" in (failure.get("message") or "")
                        for failure in failed),
                "failed SDK selection was misclassified")
    unit, unit_failures = cases(data["unit-selected-sdk154.xml"])
    pg, pg_failures = cases(data["postgres-full.xml"])
    require(len(unit) == 1420 and not unit_failures
            and len(pg) == 376 and not pg_failures,
            "selected SDK or PostgreSQL profile differs")
    return {"state": "VERIFIED_SAME_TEAM", "native_unit_passed": 1420,
            "postgres_integration_passed": 376, "retained_failed_sdk_runs": 2,
            "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
