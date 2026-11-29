"""Artifact consistency is not execution truth: all fixture records are synthetic."""

import hashlib
import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

FIXTURE_RELEASE_SHA256 = "9" * 64
FIXTURE_PG_VERSION = "18.7"
FIXTURE_PG_SOURCE = f"""
LIFECYCLE_VERSION = 2
SOURCE_SHA256 = {FIXTURE_RELEASE_SHA256!r}

def validate_server_binaries(pg_bin):
    manifest = {{}}
    if manifest["sha256"] != SOURCE_SHA256 or manifest["version"] != {FIXTURE_PG_VERSION!r}:
        raise ValueError
"""


def load():
    path = Path(__file__).resolve().parents[1] / "tools/audit_laboratory_evidence.py"
    spec = importlib.util.spec_from_file_location("laboratory_audit", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(data):
    return hashlib.sha256(data).hexdigest()


def js(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True) + "\n")


def git(root, *args):
    return subprocess.check_output(  # noqa: S603 -- fixture-only argument vectors
        ["/usr/bin/git", *args], cwd=root, text=True
    ).strip()


def commit(root):
    git(root, "add", ".")
    git(
        root,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-qm",
        "fixture",
    )


def inventory(root, bundle):
    js(
        bundle / "SHA256.json",
        {
            str(p.relative_to(bundle)): sha(p.read_bytes())
            for p in bundle.rglob("*")
            if p.is_file() and p.name != "SHA256.json"
        },
    )
    commit(root)


@pytest.fixture
def subject(tmp_path, monkeypatch, request):
    monkeypatch.chdir(tmp_path)
    git(tmp_path, "init", "-q")
    mutation = {
        "name": "example-defect",
        "path": "example.py",
        "old": "value = 1",
        "new": "value = 2",
        "test": "test_example.py::test_case",
    }
    producer = "MUTATIONS = (Mutation(" + ",".join(repr(v) for v in mutation.values()) + "),)\n"
    for name, value in {
        "src/zero_day/example.py": "value = 1\n",
        "tests/test_example.py": "def test_case(): assert True\n",
        "uv.lock": "# fixture lock\n",
        "tools/mutation_check.py": producer,
        "tools/postgres_mutation_check.py": producer,
        "tools/postgres_lab.py": FIXTURE_PG_SOURCE
        if getattr(request, "param", 1) == 2
        else "# legacy\n",
    }.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value)
    commit(tmp_path)
    revision = git(tmp_path, "rev-parse", "HEAD")
    tree = git(tmp_path, "rev-parse", "HEAD^{tree}")
    source = {
        str(p.relative_to(tmp_path)): sha(p.read_bytes())
        for p in (
            tmp_path / "src/zero_day/example.py",
            tmp_path / "tests/test_example.py",
            tmp_path / "tools/mutation_check.py",
            tmp_path / "tools/postgres_mutation_check.py",
            tmp_path / "tools/postgres_lab.py",
        )
    }
    bundle = tmp_path / "assurance/example"
    bundle.mkdir(parents=True)
    clean = (
        '<testsuites><testsuite tests="1"><testcase classname="tests.test_example" '
        'name="test_case"/></testsuite></testsuites>'
    )
    killed = clean.replace("/></testsuite>", "><failure>assertion</failure></testcase></testsuite>")
    commands = {}
    primary = str(tmp_path / ".venv/bin/python")
    secondary = str(tmp_path / ".venv314/bin/python")
    output = tmp_path / "artifacts/fixture"
    for name in ("python312", "python314"):
        (bundle / f"{name}.xml").write_text(clean)
        commands[name] = {
            "argv": [
                primary if name == "python312" else secondary,
                "-m",
                "pytest",
                "tests",
                "integration/postgres",
                "-q",
                f"--junitxml={output}/{name}.xml",
            ],
            "exit_code": 0,
            "tests": {"total": 1, "failures": 0, "errors": 0, "skips": 0},
        }
    for lane, tool in (
        ("core-mutations", "mutation_check.py"),
        ("postgres-mutations", "postgres_mutation_check.py"),
    ):
        commands[lane] = {
            "argv": [primary, "tools/" + tool, "--output", str(output / lane)],
            "exit_code": 0,
        }
    js(
        bundle / "verification.json",
        {"code_commit": revision, "code_tree": tree, "git_clean_after": True, "commands": commands},
    )
    for filename, version in (("environment.json", "3.12.14"), ("environment314.json", "3.14.4")):
        js(
            bundle / filename,
            {
                "git_head": revision,
                "git_tree": tree,
                "working_tree_status": "",
                "python": version + " fixture",
                "executable_sha256": ("a" if filename == "environment.json" else "b") * 64,
                "lock_sha256": sha((tmp_path / "uv.lock").read_bytes()),
                "files": source,
            },
        )
    for lane in ("core-mutations", "postgres-mutations"):
        record = {
            "mutation": mutation,
            "state": "KILLED",
            "patch_sha256": sha(json.dumps(mutation, sort_keys=True).encode()),
            "source_before_sha256": source["src/zero_day/example.py"],
            "source_after_sha256": sha(b"value = 2\n"),
            "test_sha256": source["tests/test_example.py"],
        }
        for phase, xml, classes in (
            ("baseline", clean, []),
            ("mutant", killed, ["builtins.AssertionError"]),
        ):
            folder = bundle / lane / mutation["name"] / phase
            folder.mkdir(parents=True)
            for filename, contents in (
                ("junit.xml", xml),
                ("stdout.log", "fixture"),
                ("stderr.log", ""),
                ("mutation_exception_plugin.py", "# fixture"),
            ):
                (folder / filename).write_text(contents)
            js(folder / "junit.classes.json", classes)
            record[phase] = {
                "command": [
                    primary,
                    "-I",
                    "-c",
                    load().PYTEST_BOOTSTRAP,
                    str(output / lane / "example-defect" / phase),
                    "-q",
                    "-p",
                    "mutation_exception_plugin",
                    "-c",
                    "/snapshot/subject/pyproject.toml",
                    (
                        "tests/test_example.py::test_case"
                        if lane == "core-mutations"
                        else "/snapshot/subject/tests/test_example.py::test_case"
                    ),
                    f"--junitxml={output}/{lane}/example-defect/{phase}/junit.xml",
                ],
                "cwd": "/snapshot/subject" if lane == "core-mutations" else str(tmp_path),
                "returncode": 0 if phase == "baseline" else 1,
                "classification": "SURVIVED" if phase == "baseline" else "KILLED",
            }
            if lane == "postgres-mutations":
                record[phase]["command"].append(
                    f"--genesis-pg-config={output}/{lane}/server/run-fixture/connection.json"
                )
            for field, filename in (
                ("junit", "junit.xml"),
                ("stdout", "stdout.log"),
                ("stderr", "stderr.log"),
                ("exception_plugin", "mutation_exception_plugin.py"),
                ("exception_classes", "junit.classes.json"),
            ):
                record[phase][field + "_sha256"] = sha((folder / filename).read_bytes())
        report = {
            "source_binding": "PINNED_CLEAN",
            "source_unchanged": True,
            "source_hashes": {**source, "uv.lock": sha((tmp_path / "uv.lock").read_bytes())},
            "results": [record],
            "killed": 1,
            "total": 1,
            "interpreter_binary_sha256": "a" * 64,
            "interpreter": primary,
        }
        if lane == "core-mutations":
            report["git_base_identity"] = {"commit": revision, "tree": tree}
            report["tool_sha256"] = sha((tmp_path / "tools/mutation_check.py").read_bytes())
        else:
            report["git_identity"] = [revision, tree]
            report["state"] = "PASSED"
            report["server_run"] = str(output / lane / "server/run-fixture")
            server = report["server_run"]
            alias = "/private/tmp/genesis-pg-fixture/socket"
            report["server_manifest"] = {"server_binary": "/unused/bin/postgres"}
            report["lifecycle"] = {
                "stopped": True,
                "server_started": True,
                "socket_alias": alias,
                "socket_target": server + "/socket",
                "commands": [
                    {
                        "name": "initdb",
                        "argv": [
                            "/unused/bin/initdb",
                            "-D",
                            server + "/data",
                            "-U",
                            "genesis_lab",
                            "--auth-local=trust",
                            "--auth-host=reject",
                            "--no-locale",
                            "--encoding=UTF8",
                        ],
                        "exit_code": 0,
                    },
                    {
                        "name": "start",
                        "argv": [
                            "/unused/bin/pg_ctl",
                            "-D",
                            server + "/data",
                            "-l",
                            server + "/server.log",
                            "-w",
                            "-t",
                            "20",
                            "start",
                        ],
                        "exit_code": 0,
                    },
                    {
                        "name": "create-database",
                        "argv": [
                            "/unused/bin/psql",
                            "-X",
                            "-w",
                            "-h",
                            alias,
                            "-p",
                            "57439",
                            "-U",
                            "genesis_lab",
                            "-d",
                            "postgres",
                            "-v",
                            "ON_ERROR_STOP=1",
                            "-c",
                            'CREATE DATABASE "genesis_lab_' + "a" * 32 + '"',
                        ],
                        "exit_code": 0,
                    },
                    {
                        "name": "stop",
                        "argv": [
                            "/unused/bin/pg_ctl",
                            "-D",
                            server + "/data",
                            "-m",
                            "fast",
                            "-w",
                            "-t",
                            "20",
                            "stop",
                        ],
                        "exit_code": 0,
                    },
                ],
            }
        if lane == "postgres-mutations" and getattr(request, "param", 1) == 2:
            report["server_manifest"].update(
                version=FIXTURE_PG_VERSION,
                sha256=FIXTURE_RELEASE_SHA256,
                server_binary_sha256="1" * 64,
                binaries_sha256={
                    tool: str(index) * 64
                    for index, tool in enumerate(("postgres", "initdb", "pg_ctl", "psql"), start=1)
                },
            )
            life = report["lifecycle"]
            life["faults"] = []
            life["lifecycle_version"] = 2
            life["commands"] = [life["commands"][0], life["commands"][2]]
            life["processes"] = [
                {
                    "argv": ["/unused/bin/postgres", "-D", server + "/data"],
                    "pid": 123,
                    "parent_owned": True,
                    "started": True,
                    "ready": True,
                    "readiness_attempts": [
                        {
                            "argv": life["commands"][1]["argv"][:-1] + ["SELECT 1"],
                            "exit_code": 0,
                        }
                    ],
                    "shutdown": {
                        "method": "Popen.send_signal",
                        "signal": 2,
                        "attempted": True,
                        "forced": False,
                    },
                    "reaped": True,
                    "returncode": 0,
                }
            ]
        js(bundle / lane / "report.json", report)
    inventory(tmp_path, bundle)
    return tmp_path, bundle


def test_minimal_internally_consistent_bundle_is_not_certification(subject):
    repo, bundle = subject
    result = load().audit(repo, bundle.relative_to(repo))
    assert result["state"] == "CONSISTENT"
    assert result["limitations"]
    assert "certified" not in json.dumps(result).lower().replace("certification", "")


@pytest.mark.parametrize(
    "fault",
    [
        "bool_exit",
        "empty_cases",
        "wrong_tree",
        "source_drift",
        "omitted_source",
        "fake_class",
        "wrong_total",
        "wrong_baseline",
        "xml_entity",
    ],
)
def test_fully_reinventoried_lies_do_not_pass(subject, fault):
    repo, bundle = subject
    if fault in ("bool_exit", "wrong_tree"):
        path = bundle / "verification.json"
        data = json.loads(path.read_text())
        if fault == "bool_exit":
            data["commands"]["python312"]["exit_code"] = False
        else:
            data["code_tree"] = "f" * 40
        js(path, data)
    elif fault in ("empty_cases", "xml_entity"):
        (bundle / "python312.xml").write_text(
            "<testsuites/>"
            if fault == "empty_cases"
            else '<!DOCTYPE x [<!ENTITY a "payload">]><testsuites>&a;</testsuites>'
        )
    elif fault in ("source_drift", "omitted_source"):
        path = bundle / "environment.json"
        data = json.loads(path.read_text())
        if fault == "source_drift":
            data["files"]["src/zero_day/example.py"] = "b" * 64
        else:
            del data["files"]["tests/test_example.py"]
        js(path, data)
    else:
        path = bundle / "core-mutations/report.json"
        data = json.loads(path.read_text())
        if fault == "wrong_total":
            data["total"] = 2
        elif fault == "wrong_baseline":
            data["results"][0]["baseline"]["returncode"] = 1
        else:
            classes = bundle / "core-mutations/example-defect/mutant/junit.classes.json"
            js(classes, ["builtins.RuntimeError"])
            data["results"][0]["mutant"]["exception_classes_sha256"] = sha(classes.read_bytes())
        js(path, data)
    inventory(repo, bundle)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "INCONSISTENT"


@pytest.mark.parametrize("entry", ["../outside", "/etc/passwd", "a/../b", "a\\b", "./a"])
def test_hostile_inventory_paths_are_rejected(subject, entry):
    repo, bundle = subject
    data = json.loads((bundle / "SHA256.json").read_text())
    data[entry] = "a" * 64
    js(bundle / "SHA256.json", data)
    commit(repo)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "INCONSISTENT"


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "duplicate_json", "alias", "unlisted"])
def test_inventory_route_and_ambiguity_fail_closed(subject, kind):
    repo, bundle = subject
    if kind in ("symlink", "hardlink"):
        original = bundle / "python312.xml"
        target = bundle / "target.xml"
        original.rename(target)
        if kind == "symlink":
            original.symlink_to(target)
        else:
            os.link(target, original)
        inventory(repo, bundle)
    elif kind == "duplicate_json":
        path = bundle / "verification.json"
        path.write_text('{"code_commit":"a","code_commit":"b"}')
        inventory(repo, bundle)
    elif kind == "alias":
        data = json.loads((bundle / "SHA256.json").read_text())
        data["Python312.xml"] = data["python312.xml"]
        js(bundle / "SHA256.json", data)
        commit(repo)
    else:
        (bundle / "not-in-inventory.txt").write_text("extra")
        commit(repo)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "INCONSISTENT"


def test_command_payload_is_never_executed(subject):
    repo, bundle = subject
    path = bundle / "verification.json"
    data = json.loads(path.read_text())
    data["commands"]["inert-hostile-record"] = {
        "argv": ["touch", str(repo / "must-not-exist")],
        "exit_code": 0,
    }
    js(path, data)
    inventory(repo, bundle)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "CONSISTENT"
    assert not (repo / "must-not-exist").exists()


@pytest.mark.parametrize(
    "xml",
    [
        b'<testsuite tests="2"><testcase name="one"/></testsuite>',
        b'<testsuite><testcase name="one"/><failure>outside case</failure></testsuite>',
        b'<testsuite><testcase name="one"><skipped/></testcase><error/></testsuite>',
        b'\x00<testsuite><testcase name="one"/></testsuite>',
        b'<testsuite><testcase name="one"/></testsuite>\xff',
        (
            "<testsuite>" + "<a>" * 65 + '<testcase name="one"/>' + "</a>" * 65 + "</testsuite>"
        ).encode(),
    ],
)
def test_xml_structure_is_bounded_and_case_attributed(xml):
    with pytest.raises((ValueError, UnicodeError)):
        load().junit(xml)


def test_reader_rejects_oversized_file_before_read(tmp_path, monkeypatch):
    module = load()
    monkeypatch.setattr(module, "MAX_FILE_BYTES", 8)
    path = tmp_path / "oversized"
    path.write_bytes(b"x" * 9)
    with pytest.raises(ValueError):
        module.Reader(tmp_path).file("oversized")


def test_reader_total_budget_is_not_per_file_only(tmp_path, monkeypatch):
    module = load()
    monkeypatch.setattr(module, "MAX_TOTAL_BYTES", 8)
    for name in ("a", "b"):
        (tmp_path / name).write_bytes(b"12345")
    reader = module.Reader(tmp_path)
    assert reader.file("a") == b"12345"
    with pytest.raises(ValueError):
        reader.file("b")


def test_output_cannot_escape_or_replace_existing_files(tmp_path):
    module = load()
    for path in (tmp_path / "outside.json", tmp_path / "artifacts/../outside.json"):
        with pytest.raises(ValueError):
            module.write_output(tmp_path, path, b"{}")
    module.write_output(tmp_path, tmp_path / "artifacts/report.json", b"{}")
    with pytest.raises(OSError):
        module.write_output(tmp_path, tmp_path / "artifacts/report.json", b"changed")
    assert (tmp_path / "artifacts/report.json").read_bytes() == b"{}"


def test_cli_rejects_repository_and_output_aliases(subject, tmp_path):
    repo, bundle = subject
    module = load()
    alias = repo / "alias"
    alias.symlink_to(repo, target_is_directory=True)
    assert module.audit(alias, bundle.relative_to(repo))["state"] == "INCONSISTENT"
    outside = repo / "elsewhere"
    outside.mkdir()
    (repo / "artifacts").symlink_to(outside, target_is_directory=True)
    assert (
        module.main(
            [
                "--repository",
                str(repo),
                "--bundle",
                str(bundle.relative_to(repo)),
                "--output",
                str(repo / "artifacts/report.json"),
            ]
        )
        == 1
    )
    assert not (outside / "report.json").exists()


@pytest.mark.parametrize(
    "value", [b'{"x":NaN}', b'{"x":Infinity}', b'{"x":1e999}', b'{"x":1,"x":2}']
)
def test_json_rejects_nonfinite_and_duplicate_values(value):
    with pytest.raises(ValueError):
        load().parse_json(value)


@pytest.mark.parametrize(
    "fault",
    [
        "not_pytest",
        "wrong_python_output",
        "partial_profile",
        "wrong_mutation_test",
        "wrong_mutation_phase",
        "wrong_mutation_output",
    ],
)
def test_command_attribution_contradictions_are_rejected(subject, fault):
    repo, bundle = subject
    if fault in {"not_pytest", "wrong_python_output", "partial_profile"}:
        path = bundle / "verification.json"
        data = json.loads(path.read_text())
        argv = data["commands"]["python312"]["argv"]
        if fault == "not_pytest":
            data["commands"]["python312"]["argv"] = ["echo", "noop"]
        elif fault == "wrong_python_output":
            argv[-1] = "--junitxml=/discarded/other.xml"
        else:
            argv.remove("integration/postgres")
    else:
        path = bundle / "core-mutations/report.json"
        data = json.loads(path.read_text())
        argv = data["results"][0]["mutant"]["command"]
        if fault == "wrong_mutation_test":
            argv[10] = "tests/wrong.py::test_case"
        elif fault == "wrong_mutation_phase":
            argv[-1] = "--junitxml=/discarded/core-mutations/example-defect/baseline/junit.xml"
        else:
            argv[-1] = "--junitxml=/discarded/core-mutations/example-defect/mutant/old.xml"
    js(path, data)
    inventory(repo, bundle)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "INCONSISTENT"


def test_lazy_git_fetch_is_disabled_in_read_only_child(tmp_path, monkeypatch):
    module = load()
    calls = []
    original = module.subprocess.Popen
    git(tmp_path, "init", "-q")

    def capture(*args, **kwargs):
        calls.append(kwargs["env"])
        return original(*args, **kwargs)

    monkeypatch.setattr(module.subprocess, "Popen", capture)
    assert module.Reader(tmp_path).git("rev-parse", "--is-inside-work-tree").strip() == b"true"
    assert calls[-1]["GIT_NO_LAZY_FETCH"] == "1"


def rebind_source(repo, bundle):
    """Commit changed inert producer text and rebind all fixture metadata."""
    commit(repo)
    revision = git(repo, "rev-parse", "HEAD")
    tree = git(repo, "rev-parse", "HEAD^{tree}")
    path = bundle / "verification.json"
    data = json.loads(path.read_text())
    data.update(code_commit=revision, code_tree=tree)
    js(path, data)
    for name in ("environment.json", "environment314.json"):
        path = bundle / name
        data = json.loads(path.read_text())
        data.update(git_head=revision, git_tree=tree)
        data["files"] = {name: sha((repo / name).read_bytes()) for name in data["files"]}
        js(path, data)
    for lane in ("core-mutations", "postgres-mutations"):
        path = bundle / lane / "report.json"
        data = json.loads(path.read_text())
        if lane == "core-mutations":
            data["git_base_identity"] = {"commit": revision, "tree": tree}
            data["tool_sha256"] = sha((repo / "tools/mutation_check.py").read_bytes())
        else:
            data["git_identity"] = [revision, tree]
        data["source_hashes"] = {
            name: sha((repo / name).read_bytes()) for name in data["source_hashes"]
        }
        js(path, data)
    inventory(repo, bundle)


def test_pinned_literal_roster_cannot_be_reduced_by_report_totals(subject):
    repo, bundle = subject
    path = repo / "tools/mutation_check.py"
    path.write_text(
        path.read_text()
        + "MUTATIONS += (Mutation('omitted-defect','example.py','value = 1','value = 3',"
        "'test_example.py::test_case'),)\n"
    )
    rebind_source(repo, bundle)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "INCONSISTENT"


def test_inventoried_unreported_phase_folders_are_rejected(subject):
    import shutil

    repo, bundle = subject
    shutil.copytree(bundle / "core-mutations/example-defect", bundle / "core-mutations/unreported")
    inventory(repo, bundle)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "INCONSISTENT"


@pytest.mark.parametrize(
    "fault",
    [
        "pg_state",
        "pg_error",
        "pg_command",
        "pg_bool_command",
        "core_state",
        "core_error",
        "missing_lane",
        "wrong_lane",
    ],
)
def test_mutation_status_and_lane_acknowledgements_cannot_contradict_success(subject, fault):
    repo, bundle = subject
    lane = "core-mutations" if fault.startswith("core") else "postgres-mutations"
    path = bundle / lane / "report.json"
    data = json.loads(path.read_text())
    if fault in ("pg_state", "core_state"):
        data["state"] = "INCONCLUSIVE"
    elif fault in ("pg_error", "core_error"):
        data["error"] = {"message": "fixture"}
    elif fault in ("pg_command", "pg_bool_command"):
        data["lifecycle"]["commands"][0]["exit_code"] = 1 if fault == "pg_command" else False
    else:
        path = bundle / "verification.json"
        data = json.loads(path.read_text())
        if fault == "missing_lane":
            del data["commands"]["postgres-mutations"]
        else:
            data["commands"]["postgres-mutations"]["argv"][1] = "tools/unrelated.py"
    js(path, data)
    inventory(repo, bundle)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "INCONSISTENT"


@pytest.mark.parametrize(
    "fault",
    [
        "trailing_k",
        "trailing_plugin",
        "trailing_config",
        "bootstrap_directory",
        "config_directory",
        "pg_admission",
        "pg_other_run",
    ],
)
def test_conflicting_or_stale_mutation_argv_is_rejected(subject, fault):
    repo, bundle = subject
    lane = "postgres-mutations" if fault.startswith("pg_") else "core-mutations"
    path = bundle / lane / "report.json"
    data = json.loads(path.read_text())
    argv = data["results"][0]["mutant"]["command"]
    if fault == "trailing_k":
        argv.extend(["-k", "unrelated"])
    elif fault == "trailing_plugin":
        argv.extend(["-p", "unrelated_plugin"])
    elif fault == "trailing_config":
        argv.extend(["-c", "/unrelated/pyproject.toml"])
    elif fault == "bootstrap_directory":
        argv[4] = argv[4].replace("/mutant", "/baseline")
    elif fault == "config_directory":
        argv[9] = "/unrelated/pyproject.toml"
    elif fault == "pg_admission":
        argv[12] = "--genesis-pg-config=/unrelated/connection.json"
    else:
        argv[12] = argv[12].replace("run-fixture", "run-other")
    js(path, data)
    inventory(repo, bundle)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "INCONSISTENT"


@pytest.mark.parametrize("classname", ["unrelated.module", "tests.test_example.WrongClass", ""])
def test_junit_module_attribution_is_checked_or_explicitly_limited(subject, classname):
    repo, bundle = subject
    path = bundle / "core-mutations/report.json"
    data = json.loads(path.read_text())
    for phase in ("baseline", "mutant"):
        xml = bundle / "core-mutations/example-defect" / phase / "junit.xml"
        xml.write_text(
            xml.read_text().replace('classname="tests.test_example"', f'classname="{classname}"')
        )
        data["results"][0][phase]["junit_sha256"] = sha(xml.read_bytes())
    js(path, data)
    inventory(repo, bundle)
    result = load().audit(repo, bundle.relative_to(repo))
    if classname:
        assert result["state"] == "INCONSISTENT"
    else:
        assert result["state"] == "CONSISTENT"
        assert any(
            "module/class attribution is unavailable" in text for text in result["limitations"]
        )
        assert (
            next(c for c in result["checks"] if c["name"] == "core-mutations")[
                "missing_classname_cases"
            ]
            == 2
        )


def test_dot_bundle_yields_structured_failure_without_traceback(subject, capsys):
    repo, _bundle = subject
    assert load().main(["--repository", str(repo), "--bundle", "."]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out)["state"] == "INCONSISTENT"
    assert captured.err == ""


def test_roster_ast_supports_literal_augmentation_without_executing_source():
    module = load()
    text = (
        "raise RuntimeError('must never execute')\n"
        "MUTATIONS=(Mutation('one','x.py','a','b','test_x.py::test_one'),)\n"
        "MUTATIONS+=(Mutation('two','x.py','b','c','test_x.py::test_two'),)\n"
    )
    entries, initial = module.mutation_roster(text.encode())
    assert initial == 1 and [entry["name"] for entry in entries] == ["one", "two"]
    for bad in (
        "MUTATIONS=make_roster()",
        "MUTATIONS=(Mutation('one','x','a','b',get_test()),)",
        "MUTATIONS=(Mutation('one','x','a','b','test_x.py::test_x'),)\nMUTATIONS=[]",
    ):
        with pytest.raises(ValueError):
            module.mutation_roster(bad.encode())


@pytest.mark.parametrize(
    "fault",
    [
        "stop_only",
        "missing_started",
        "false_started",
        "order",
        "wrong_binary",
        "wrong_data",
        "wrong_host_auth",
    ],
)
def test_pg_lifecycle_requires_complete_started_owned_command_sequence(subject, fault):
    repo, bundle = subject
    path = bundle / "postgres-mutations/report.json"
    data = json.loads(path.read_text())
    lifecycle = data["lifecycle"]
    if fault == "stop_only":
        lifecycle["commands"] = lifecycle["commands"][-1:]
    elif fault == "missing_started":
        del lifecycle["server_started"]
    elif fault == "false_started":
        lifecycle["server_started"] = False
    elif fault == "order":
        lifecycle["commands"][0], lifecycle["commands"][1] = (
            lifecycle["commands"][1],
            lifecycle["commands"][0],
        )
    elif fault == "wrong_binary":
        lifecycle["commands"][0]["argv"][0] = "/unused/bin/psql"
    elif fault == "wrong_data":
        lifecycle["commands"][1]["argv"][2] = "/unrelated/data"
    else:
        lifecycle["commands"][0]["argv"][6] = "--auth-host=trust"
    js(path, data)
    inventory(repo, bundle)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "INCONSISTENT"


@pytest.mark.parametrize("lane", ["core-mutations", "postgres-mutations"])
def test_baseline_and_mutant_reuse_one_snapshot_and_config(subject, lane):
    repo, bundle = subject
    path = bundle / lane / "report.json"
    data = json.loads(path.read_text())
    execution = data["results"][0]["mutant"]
    execution["command"][9] = execution["command"][9].replace(
        "/snapshot/subject", "/snapshot/other"
    )
    if lane == "core-mutations":
        execution["cwd"] = "/snapshot/other"
    else:
        execution["command"][10] = execution["command"][10].replace(
            "/snapshot/subject", "/snapshot/other"
        )
    js(path, data)
    inventory(repo, bundle)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "INCONSISTENT"


def test_core_declared_producer_digest_matches_pinned_source(subject):
    repo, bundle = subject
    path = bundle / "core-mutations/report.json"
    data = json.loads(path.read_text())
    data["tool_sha256"] = "f" * 64
    js(path, data)
    inventory(repo, bundle)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "INCONSISTENT"


@pytest.mark.parametrize("subject", [2], indirect=True)
def test_v2_source_bound_owned_lifecycle_is_consistent(subject):
    repo, bundle = subject
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "CONSISTENT"


@pytest.mark.parametrize("subject", [2], indirect=True)
@pytest.mark.parametrize(
    "field,value",
    [
        ("version", None),
        ("version", "18.8"),
        ("sha256", None),
        ("sha256", "a" * 64),
        ("server_binary_sha256", None),
        ("server_binary_sha256", "b" * 64),
        ("binaries_sha256", None),
        ("binaries_sha256.postgres", None),
        ("binaries_sha256.initdb", None),
        ("binaries_sha256.pg_ctl", None),
        ("binaries_sha256.psql", None),
        ("binaries_sha256.initdb", "x" * 64),
        ("binaries_sha256.pg_ctl", True),
        ("binaries_sha256.psql", "a" * 63),
    ],
)
def test_v2_requires_consistent_release_and_binary_manifest(subject, field, value):
    repo, bundle = subject
    path = bundle / "postgres-mutations/report.json"
    report = json.loads(path.read_text())
    record = report["server_manifest"]
    parts = field.split(".")
    if len(parts) == 2:
        record = record[parts[0]]
    if value is None:
        del record[parts[-1]]
    else:
        record[parts[-1]] = value
    js(path, report)
    inventory(repo, bundle)
    result = load().audit(repo, bundle.relative_to(repo))
    assert result["state"] == "INCONSISTENT"
    assert result["checks"][-1]["name"] == "postgres-mutations"


@pytest.mark.parametrize("subject", [2], indirect=True)
@pytest.mark.parametrize(
    "fault",
    [
        "faults",
        "downgrade",
        "bool_version",
        "empty",
        "pid",
        "bool_pid",
        "argv",
        "parent_owned",
        "started",
        "ready",
        "reaped",
        "returncode",
        "bool_returncode",
        "method",
        "signal",
        "bool_signal",
        "attempted",
        "forced",
        "empty_ready",
        "ready_argv",
        "ready_failure",
        "bool_ready",
        "early_success",
        "duplicate_pid",
        "legacy_commands",
    ],
)
def test_v2_rejects_false_owned_process_evidence(subject, fault):
    repo, bundle = subject
    path = bundle / "postgres-mutations/report.json"
    report = json.loads(path.read_text())
    life = report["lifecycle"]
    process = life["processes"][0]
    if fault == "faults":
        life["faults"] = ["owner marker changed"]
    elif fault == "downgrade":
        del life["lifecycle_version"]
    elif fault == "bool_version":
        life["lifecycle_version"] = True
    elif fault == "empty":
        life["processes"] = []
    elif fault in {"pid", "bool_pid", "returncode", "bool_returncode"}:
        process[fault.removeprefix("bool_")] = True if fault.startswith("bool_") else -1
    elif fault == "argv":
        process["argv"][-1] = "/foreign/data"
    elif fault in {"parent_owned", "started", "ready", "reaped"}:
        process[fault] = False
    elif fault in {"method", "signal", "bool_signal", "attempted", "forced"}:
        process["shutdown"][fault.removeprefix("bool_")] = {
            "method": "pg_ctl",
            "signal": 9,
            "bool_signal": True,
            "attempted": False,
            "forced": True,
        }[fault]
    elif fault == "empty_ready":
        process["readiness_attempts"] = []
    elif fault == "ready_argv":
        process["readiness_attempts"][0]["argv"][-1] = "SELECT 42"
    elif fault in {"ready_failure", "bool_ready"}:
        process["readiness_attempts"][0]["exit_code"] = True if fault == "bool_ready" else 1
    elif fault == "early_success":
        process["readiness_attempts"] *= 2
    elif fault == "duplicate_pid":
        life["processes"] *= 2
    else:
        life["commands"].append({"name": "stop", "argv": ["pg_ctl"], "exit_code": 0})
    js(path, report)
    inventory(repo, bundle)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "INCONSISTENT"


def test_lifecycle_version_is_literal_and_not_executed():
    module = load()
    assert module.lifecycle_version(b"# historical") == 1
    assert module.lifecycle_version(b"LIFECYCLE_VERSION = 2") == 2
    for body in (
        b"LIFECYCLE_VERSION = None",
        b"LIFECYCLE_VERSION = True",
        b"LIFECYCLE_VERSION = 1",
        b"LIFECYCLE_VERSION = int('2')",
        b"LIFECYCLE_VERSION = 2\nLIFECYCLE_VERSION = 2",
        b"def f():\n LIFECYCLE_VERSION = 2",
    ):
        with pytest.raises(ValueError):
            module.lifecycle_version(body)


@pytest.mark.parametrize(
    "body",
    [
        FIXTURE_PG_SOURCE.replace(repr(FIXTURE_RELEASE_SHA256), "compute_hash()"),
        FIXTURE_PG_SOURCE + "\nSOURCE_SHA256 = " + repr(FIXTURE_RELEASE_SHA256),
        FIXTURE_PG_SOURCE.replace(repr(FIXTURE_PG_VERSION), "read_version()"),
        FIXTURE_PG_SOURCE.replace("raise ValueError", "pass"),
    ],
)
def test_v2_manifest_rejects_unrecognized_pinned_release_guards(body):
    # All fields are internally consistent. Only the pinned declaration differs.
    manifest = {
        "version": FIXTURE_PG_VERSION,
        "sha256": FIXTURE_RELEASE_SHA256,
        "server_binary_sha256": "f" * 64,
        "binaries_sha256": dict.fromkeys(("postgres", "initdb", "pg_ctl", "psql"), "f" * 64),
    }
    with pytest.raises(ValueError):
        load().postgres_manifest(manifest, body.encode())


@pytest.mark.parametrize("subject", [2], indirect=True)
def test_v2_restart_and_retry_records_are_consistent(subject):
    repo, bundle = subject
    path = bundle / "postgres-mutations/report.json"
    report = json.loads(path.read_text())
    first = report["lifecycle"]["processes"][0]
    retry = json.loads(json.dumps(first["readiness_attempts"][0]))
    retry["exit_code"] = 2
    first["readiness_attempts"].insert(0, retry)
    second = json.loads(json.dumps(first))
    second["pid"] += 1
    report["lifecycle"]["processes"].append(second)
    js(path, report)
    inventory(repo, bundle)
    assert load().audit(repo, bundle.relative_to(repo))["state"] == "CONSISTENT"


def test_auditor_binds_native_tool_sources_to_actual_git_blobs(tmp_path):
    git(tmp_path, "init", "-qb", "codex/fixture")
    files = {
        "src/component.py": b"value = 1\n",
        "tools/guard.c": b"int guard(void) { return 0; }\n",
        "tools/guard.h": b"int guard(void);\n",
    }
    for name, data in files.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    commit(tmp_path)
    revision = git(tmp_path, "rev-parse", "HEAD")
    tool = load()
    values = {name: sha(data) for name, data in files.items()}
    tool.source_hashes(tool.Reader(tmp_path), revision, values)
    for name in ("tools/guard.c", "tools/guard.h"):
        omitted = {key: digest for key, digest in values.items() if key != name}
        with pytest.raises(tool.AuditError):
            tool.source_hashes(tool.Reader(tmp_path), revision, omitted)
        altered = dict(values, **{name: "0" * 64})
        with pytest.raises(tool.AuditError):
            tool.source_hashes(tool.Reader(tmp_path), revision, altered)
