"""Check retained same-team source laboratory receipts at the recorded Git pin."""

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require(value: bool, message: str) -> None:
    if not value:
        raise ValueError(message)


def verify() -> dict[str, object]:
    manifest = json.loads((HERE / "manifest.json").read_text())
    commit, tree = manifest["commit"], manifest["tree"]
    require(len(commit) == len(tree) == 40 and
            all(c in "0123456789abcdef" for c in commit + tree), "invalid Git pin")
    actual_tree = subprocess.run(  # noqa: S603 -- fixed local Git and validated pin
        ["/usr/bin/git", "rev-parse", f"{commit}^{{tree}}"], cwd=ROOT,
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    require(actual_tree == tree, "Git tree changed")
    raw = (HERE / "raw.zip").read_bytes()
    require(len(raw) == manifest["archive_bytes"] and
            digest(raw) == manifest["archive_sha256"], "archive changed")
    expected = manifest["files"]
    require(len(expected) == 12, "file inventory changed")
    with zipfile.ZipFile(HERE / "raw.zip") as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and set(names) == set(expected),
                "archive member inventory changed")
        for name in names:
            require(not Path(name).is_absolute() and ".." not in Path(name).parts
                    and not name.endswith("/"), "unsafe archive member")
            data = archive.read(name)
            require(len(data) == expected[name]["bytes"] and
                    digest(data) == expected[name]["sha256"], "raw receipt changed")
        for abi in ("312", "314"):
            prefix = f"{abi}/"
            summary = json.loads(archive.read(prefix + "summary.json"))
            audit = json.loads(archive.read(prefix + "audit.json"))
            stream = archive.read(prefix + "cycles.jsonl")
            lifecycle_bytes = archive.read(prefix + "server/lifecycle.json")
            lifecycle = json.loads(lifecycle_bytes)
            rows = [json.loads(line) for line in stream.splitlines()]
            stream_identity = {"bytes": len(stream), "records": len(rows),
                               "sha256": digest(stream)}
            require(summary["state"] == "COMPLETED" and summary["cycles"] == 2
                    and summary["reason"] == "both_source_bound_public_controls"
                    and summary["source"]["commit"] == commit
                    and summary["source"]["tree"] == tree
                    and summary["source_unchanged"] is True
                    and summary["certification"] == "HELD"
                    and summary["qualification"] == "UNQUALIFIED_LABORATORY"
                    and summary["server_stopped"] is True
                    and summary["lifecycle_sha256"] == digest(lifecycle_bytes)
                    and summary["cycle_stream"] == stream_identity
                    and lifecycle["server_started"] is True
                    and lifecycle["stopped"] is True
                    and lifecycle["faults"] == [], "producer receipt differs")
            require(audit["state"] == "CONSISTENT"
                    and audit["commit"] == commit and audit["tree"] == tree
                    and audit["cycles"] == 2 and audit["resolved_cases"] == 48
                    and audit["cycle_stream"] == stream_identity,
                    "offline audit receipt differs")
            require([(row["fixture"], row["packet"]["stage_history"][-1])
                     for row in rows] == [("positive", "HELD"),
                                         ("negative", "NO_DISCOVERY")]
                    and all(len(row["events"]) == 7
                            and len(row["outcomes"]["outcomes"]) == 24
                            and row["canonical_scores_recomputed"] is True
                            and row["packet"] == row["historical_packet"]
                            and row["certification"] == "HELD"
                            for row in rows), "public control receipt differs")
            for row in rows:
                capture = row["worker_capture"]
                require(len(capture["startups"]) == len(capture["workers"]) == 1
                        and capture["startups"][0]["backend"] == "macos-seatbelt"
                        and len(capture["startups"][0]["checks"]) == 7
                        and all(check["passed"] is True for check in
                                capture["startups"][0]["checks"])
                        and capture["workers"][0]["result"]["returncode"] == 0,
                        "native worker receipt differs")
    return {"state": "VERIFIED_SAME_TEAM", "commit": commit,
            "python312": "2_controls_48_cases",
            "python314": "2_controls_48_cases", "certification": "HELD"}


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
