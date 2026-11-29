"""Replay only local public fixture and publisher controls at the named Git revision."""
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from runpy import run_path

import pytest

PIN = "5fb5c7ffd8602b4b51127cfb355bd78d0051ad5d"
TREE = "55f82c2b68df64028df48c185905a2152f5ebdee"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCOPE = ["tools", "src", "tests/test_source_laboratory_cli.py", "tests/test_source_completion.py", "pyproject.toml"]


def publication(fixture, base, fault):
    with pytest.MonkeyPatch.context() as patch:
        cli, out, calls = fixture["setup"](base, patch)
        if fault in ("changed_event", "missing_events"):
            def lifecycle(_):
                events = out / "cycles.jsonl"
                expected = events.read_bytes()
                assert len(expected.splitlines()) == 2
                if fault == "changed_event":
                    changed = expected.replace(b'"positive"', b'"negative"', 1)
                    assert changed != expected and len(changed) == len(expected)
                    events.write_bytes(changed)
                else:
                    events.write_bytes(b"")
                return "e" * 64
            patch.setattr(cli, "lifecycle_receipt", lifecycle)
        if fault == "post_publish_clock":
            now = cli.utc_now
            def stop_clock():
                if (out / "summary.json").exists():
                    raise OSError("synthetic publication-finished clock unavailable")
                return now()
            patch.setattr(cli, "utc_now", stop_clock)
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = cli.main(["--output", str(out), "--pg-bin", str(base), "--window-seconds", "2"])
        summary = json.loads((out / "summary.json").read_bytes())
        heartbeat = json.loads((out / "heartbeat.json").read_bytes())
        return {
            "operator_exit": exit_code, "recorded_state": summary["state"],
            "recorded_cycles": summary["cycles"],
            "actual_cycle_fixtures": [json.loads(row)["fixture"] for row in (out/"cycles.jsonl").read_bytes().splitlines()],
            "heartbeat_binds_summary": hashlib.sha256((out / "summary.json").read_bytes()).hexdigest() == heartbeat["summary_sha256"],
            "terminal_stdout": json.loads(output.getvalue().splitlines()[-1])["state"],
            "fixture_calls": calls,
        }


def main():
    tree = subprocess.check_output(["git", "rev-parse", PIN + "^{tree}"], cwd=ROOT, text=True).strip()
    assert tree == TREE
    archive = subprocess.check_output(["git", "archive", PIN, *SCOPE], cwd=ROOT)
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        checkout = Path(tmp)/"snapshot"
        checkout.mkdir()
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(checkout, filter="data")
        fixture_file = checkout / "tests/test_source_laboratory_cli.py"
        fixture = run_path(str(fixture_file))
        cli = fixture["load"]()
        assert Path(cli.__file__).resolve() == checkout / "tools/run_source_laboratory.py"
        report = {"pin": PIN, "tree": TREE, "runtime": sys.version.split()[0], "isolated": bool(sys.flags.isolated),
                  "cli_git_blob": subprocess.check_output(["git", "rev-parse", PIN + ":tools/run_source_laboratory.py"], cwd=ROOT, text=True).strip(),
                  "operator": {}, "worker_validation": []}
        for fault in ["healthy", "changed_event", "missing_events", "post_publish_clock"]:
            base = Path(tmp)/fault
            base.mkdir()
            report["operator"][fault] = publication(fixture,base,fault)
        for field in ["healthy", "statement", "observation_ids"]:
            prep, frozen, capture = fixture["worker_fixture"](cli)
            reply = capture["workers"][0]["result"]
            data = json.loads(reply["stdout"])
            if field == "statement":
                data["hypotheses"][0]["statement"] = "Different exported public claim"
            if field == "observation_ids":
                data["hypotheses"][0]["observation_ids"] = ["outside-public-manifest"]
            reply["stdout"] = json.dumps(data)
            capture["workers"][0]["stdout_sha256"] = hashlib.sha256(reply["stdout"].encode()).hexdigest()
            cli.validate_worker(capture,prep,frozen,"positive")
            report["worker_validation"].append({"changed_worker_reply_field": field, "accepted":True})
        print(json.dumps(report,indent=2))
        print("Pinned fake-owner/contract test selection follows", flush=True)
        return pytest.main(["-q","-p","no:cacheprovider",str(fixture_file)])


if __name__ == "__main__":
    raise SystemExit(main())
