"""SDK-compiled guard controls with a test-only fake kernel; no IPC is created."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools/owned_sysv_shm.c"

SHIM = r"""
#define shmget fake_shmget
#define shmctl fake_shmctl
#define main guard_main
#include "GUARD_SOURCE"
#undef main
static int stats, lookups, removals, removed;
static const char *scenario;
int fake_shmget(key_t key, size_t size, int flags) {
    if (!strcmp(scenario,"trap")) _Exit(99);
    if (key != 42 || size != 56 || flags != 0) _Exit(97);
    lookups++;
    if (!strcmp(scenario,"absent") || !strcmp(scenario,"key_missing_present")) {
        errno=ENOENT; return -1;
    }
    if (!strcmp(scenario,"lookup_invalid")) { errno=EINVAL; return -1; }
    if (!strcmp(scenario,"lookup") || (!strcmp(scenario,"lookup_drift") && lookups>1))
        return 124;
    return 123;
}
int fake_shmctl(int id, int command, struct shmid_ds *result) {
    if (!strcmp(scenario,"trap")) _Exit(99);
    if (id != 123) _Exit(96);
    if (command == IPC_RMID) {
        removals++;
        if (!strcmp(scenario,"remove_error")) { errno=EPERM; return -1; }
        if (strcmp(scenario,"still_present")) removed=1;
        return 0;
    }
    if (command != IPC_STAT) _Exit(95);
    stats++;
    if (removed) { errno=!strcmp(scenario,"post_remove_ambiguous") ? EIDRM : EINVAL; return -1; }
    if (!strcmp(scenario,"absent")) { errno=EINVAL; return -1; }
    if (!strcmp(scenario,"stat_error")) { errno=EPERM; return -1; }
    memset(result,0,sizeof(*result));
    result->shm_perm.uid=geteuid(); result->shm_perm.cuid=geteuid();
    result->shm_cpid=200; result->shm_ctime=100;
    result->shm_segsz=56; result->shm_nattch=0;
    if (!strcmp(scenario,"uid")) result->shm_perm.uid++;
    if (!strcmp(scenario,"cuid")) result->shm_perm.cuid++;
    if (!strcmp(scenario,"pid")) result->shm_cpid++;
    if (!strcmp(scenario,"ctime") || (!strcmp(scenario,"drift") && stats>1)) result->shm_ctime++;
    if (!strcmp(scenario,"size")) result->shm_segsz++;
    if (!strcmp(scenario,"attached")) result->shm_nattch=1;
    return 0;
}
int main(int argc,char **argv) {
    scenario=getenv("GUARD_TEST_SCENARIO");
    if (!scenario) return 94;
    int result=guard_main(argc,argv);
    fprintf(stderr,"{\"lookups\":%d,\"stats\":%d,\"removals\":%d}\n",lookups,stats,removals);
    return result;
}
"""


def build(tmp_path):
    assert SOURCE.is_file(), "the owned SysV guard is not implemented"
    override = os.environ.get("GENESIS_TEST_SDK")
    if override is None:
        selected = subprocess.check_output(
            ["/usr/bin/xcrun", "--sdk", "macosx", "--show-sdk-path"], text=True, timeout=5
        ).strip()
    else:
        selected = override
    sdk = Path(selected).resolve(strict=True)
    assert sdk.is_absolute() and (sdk / "usr/include/sys/shm.h").is_file()
    shim = tmp_path / "guard-shim.c"
    shim.write_text(SHIM.replace("GUARD_SOURCE", str(SOURCE)))
    binary = tmp_path / "guard-shim"
    argv = [
        "/usr/bin/clang",
        "-std=c11",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-isysroot",
        str(sdk),
        str(shim),
        "-o",
        str(binary),
    ]
    result = subprocess.run(  # noqa: S603 -- fixed local compiler and source
        argv,
        capture_output=True,
        text=True,
        timeout=30,
    )
    manifest = {
        "argv": argv,
        "sdk": str(sdk),
        "sdk_selection": "xcrun_default" if override is None else "explicit_GENESIS_TEST_SDK",
        "exit_code": result.returncode,
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "shim_sha256": hashlib.sha256(shim.read_bytes()).hexdigest(),
        "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest()
        if binary.exists()
        else None,
        "scope": "SDK-compiled test-only fake kernel; no actual IPC syscall",
    }
    (tmp_path / "build-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    assert result.returncode == 0, result.stderr
    return binary


def invoke(binary, scenario, args):
    result = subprocess.run(  # noqa: S603 -- own compiled test-only shim
        [str(binary), *args],
        env={"PATH": "/usr/bin:/bin", "GUARD_TEST_SCENARIO": scenario},
        capture_output=True,
        text=True,
        timeout=2,
    )
    assert len(result.stdout) < 2048
    return result, json.loads(result.stdout), json.loads(result.stderr)


def test_private_key_is_rejected_before_any_ipc_syscall(tmp_path):
    binary = build(tmp_path)
    result, output, calls = invoke(binary, "trap", ["--remove", "123", "0", "200", "100"])
    assert result.returncode == 64 and output["state"] == "INVALID_ARGUMENT"
    assert calls == {"lookups": 0, "stats": 0, "removals": 0}


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--other", "123", "42", "200", "100"],
        ["--check", "123", "42", "200"],
        ["--check", "-1", "42", "200", "100"],
        ["--check", "123", "2147483648", "200", "100"],
        ["--check", "123", "42", "1", "100"],
        ["--check", "123", "42", "200", "0"],
        ["--check", "01", "42", "200", "100"],
        ["--check", "1.0", "42", "200", "100"],
        ["--check", "123", "0x2a", "200", "100"],
        ["--check", "123", "42", "200", "nan"],
        ["--check", "123", "42", "200", "999999999999999999999"],
    ],
)
def test_strict_arguments_never_reach_ipc(tmp_path, args):
    result, output, calls = invoke(build(tmp_path), "trap", args)
    assert result.returncode == 64 and output["state"] == "INVALID_ARGUMENT"
    assert calls["lookups"] == calls["stats"] == calls["removals"] == 0


@pytest.mark.parametrize(
    "scenario",
    [
        "lookup",
        "uid",
        "cuid",
        "pid",
        "ctime",
        "size",
        "attached",
        "drift",
        "lookup_drift",
    ],
)
def test_identity_mismatch_or_attachment_never_removes(tmp_path, scenario):
    result, output, calls = invoke(
        build(tmp_path), scenario, ["--remove", "123", "42", "200", "100"]
    )
    assert result.returncode == 65 and output["state"] == "DENIED"
    assert calls["removals"] == 0


@pytest.mark.parametrize(
    "mode,state,removals", [("--check", "CHECKED", 0), ("--remove", "REMOVED", 1)]
)
def test_exact_kernel_identity_reaches_only_selected_action(tmp_path, mode, state, removals):
    result, output, calls = invoke(build(tmp_path), "good", [mode, "123", "42", "200", "100"])
    assert result.returncode == 0 and output["state"] == state
    assert calls["lookups"] == 2 and calls["removals"] == removals
    assert calls["stats"] == (3 if mode == "--remove" else 2)


@pytest.mark.parametrize(
    "scenario,code",
    [
        ("absent", 66),
        ("lookup_invalid", 70),
        ("stat_error", 70),
        ("remove_error", 70),
        ("still_present", 70),
    ],
)
def test_missing_or_uncertain_kernel_result_never_reports_removed(tmp_path, scenario, code):
    result, output, calls = invoke(
        build(tmp_path), scenario, ["--remove", "123", "42", "200", "100"]
    )
    assert result.returncode == code and output["state"] != "REMOVED"


def test_missing_key_with_present_id_is_not_reported_absent(tmp_path):
    result, output, calls = invoke(
        build(tmp_path), "key_missing_present", ["--remove", "123", "42", "200", "100"]
    )
    assert result.returncode == 65 and output["state"] == "DENIED"
    assert calls["removals"] == 0


def test_ambiguous_post_remove_id_state_cannot_report_confirmed_removal(tmp_path):
    result, output, calls = invoke(
        build(tmp_path), "post_remove_ambiguous", ["--remove", "123", "42", "200", "100"]
    )
    assert result.returncode == 70 and output["state"] == "ERROR"
