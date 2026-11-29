"""Record reproducibility metadata; this inventory is not an SBOM attestation."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    git_executable = shutil.which("git")
    if git_executable is None:
        raise SystemExit("git executable unavailable")

    def git(*command: str) -> str:
        # Every caller below supplies fixed Git read arguments; no shell or user command.
        return subprocess.check_output(  # noqa: S603
            [git_executable, "-C", str(root), *command], text=True
        ).strip()

    files = sorted(
        [path for folder in ("src", "tests", "tools", "integration")
         for path in (root / folder).rglob("*.py")]
        + list((root / "tools").rglob("*.c"))
        + list((root / "tools").rglob("*.h"))
    )
    dependencies = []
    for distribution in sorted(
        importlib.metadata.distributions(), key=lambda item: item.metadata.get("Name", "")
    ):
        dependencies.append(
            {
                "name": distribution.metadata.get("Name"),
                "version": distribution.version,
                "declared_license": distribution.metadata.get("License-Expression")
                or distribution.metadata.get("License"),
            }
        )
    report = {
        "git_head": git("rev-parse", "HEAD"),
        "git_tree": git("rev-parse", "HEAD^{tree}"),
        "working_tree_status": git("status", "--porcelain"),
        "python": sys.version,
        "platform": platform.platform(),
        "executable_sha256": hashlib.sha256(
            Path(sys.executable).resolve().read_bytes()
        ).hexdigest(),
        "lock_sha256": hashlib.sha256((root / "uv.lock").read_bytes()).hexdigest(),
        "files": {
            str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in files
        },
        "dependencies": dependencies,
        "limits": [
            "Local metadata only; licenses not independently adjudicated.",
            "No signature, certification or comprehensive vulnerability scan.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
