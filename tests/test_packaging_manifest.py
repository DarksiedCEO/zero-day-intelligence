"""Source packages include required code while excluding local run artifacts."""

from __future__ import annotations

import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path


def test_sdist_ignores_untracked_runtime_artifacts(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    work = tmp_path / "subject"
    work.mkdir()
    shutil.copytree(root / "src" / "zero_day", work / "src" / "zero_day")
    shutil.copy2(root / "pyproject.toml", work / "pyproject.toml")
    shutil.copy2(root / "README.md", work / "README.md")

    # This represents a developer's untracked evidence and a file whose name
    # could be mistaken for a package input. It must never enter a release.
    artifacts = work / "runtime-artifacts"
    artifacts.mkdir()
    (artifacts / "private.sqlite").write_bytes(b"private synthetic test sentinel")
    (work / "src" / "zero_day" / "local-output.sqlite").write_bytes(b"local output")
    (work / "src" / "zero_day" / "local-token.txt").write_text("synthetic token")
    (work / "src" / "zero_day" / "local_secret.py").write_text("SECRET = 'synthetic'")

    output = tmp_path / "dist"
    uv = shutil.which("uv")
    assert uv is not None
    build = subprocess.run(  # noqa: S603 - fixed local build command and synthetic input
        [uv, "build", "--offline", "--out-dir", str(output)],
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert build.returncode == 0, build.stdout + build.stderr
    packages = list(output.glob("*.tar.gz"))
    assert len(packages) == 1
    with tarfile.open(packages[0], "r:gz") as archive:
        names = {member.name for member in archive.getmembers()}
    assert any(name.endswith("/pyproject.toml") for name in names)
    assert any(name.endswith("/README.md") for name in names)
    assert any(name.endswith("/src/zero_day/__init__.py") for name in names)
    packaged_modules = {
        name.rsplit("/", 1)[-1]
        for name in names
        if "/src/zero_day/" in name and name.endswith(".py")
    }
    assert packaged_modules == {path.name for path in (root / "src" / "zero_day").glob("*.py")}
    assert not any("runtime-artifacts" in name for name in names)
    assert not any("local-output.sqlite" in name for name in names)
    assert not any("local-token.txt" in name for name in names)
    assert not any("local_secret.py" in name for name in names)

    # A direct wheel build skips the sdist boundary, so check that path too.
    direct_output = tmp_path / "wheel"
    direct = subprocess.run(  # noqa: S603 - fixed local build command and synthetic input
        [uv, "build", "--offline", "--wheel", "--out-dir", str(direct_output)],
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert direct.returncode == 0, direct.stdout + direct.stderr
    wheels = list(output.glob("*.whl")) + list(direct_output.glob("*.whl"))
    assert len(wheels) == 2
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as archive:
            wheel_names = set(archive.namelist())
        wheel_modules = {
            name.rsplit("/", 1)[-1]
            for name in wheel_names
            if name.startswith("zero_day/") and name.endswith(".py")
        }
        assert wheel_modules == packaged_modules
        assert not any("local_secret.py" in name for name in wheel_names)
        assert not any("local-output.sqlite" in name for name in wheel_names)
        assert not any("local-token.txt" in name for name in wheel_names)
