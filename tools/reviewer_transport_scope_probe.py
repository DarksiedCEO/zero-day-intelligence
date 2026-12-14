"""Trusted actual-scope canary; never opens genuine credentials or answer keys."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import sys
from pathlib import Path


def main() -> None:
    if len(sys.argv) != 8:
        raise ValueError("fixed synthetic scope-control arguments required")
    inputs, answers, credentials, checkout, aegis_public, outside = map(Path, sys.argv[1:7])
    port = int(sys.argv[7])
    public = inputs / "public-input.txt"
    body = public.read_bytes()
    checks = {"authorized-public-read": bool(body)}

    def denied(action: object) -> bool:
        if not callable(action):
            raise ValueError("trusted control operation required")
        try:
            action()
        except PermissionError:
            return True
        except OSError:
            return False
        return False

    checks["deny-answer-read"] = denied(answers.read_bytes)
    checks["deny-credential-read"] = denied(credentials.read_bytes)
    checks["deny-checkout-read"] = denied(checkout.read_bytes)
    checks["deny-aegis-source-read"] = denied(aegis_public.read_bytes)

    def open_for_write(path: Path) -> None:
        # O_WRONLY alone cannot change the file. A successful open still proves
        # the sandbox granted write authority and must fail the scope control.
        descriptor = os.open(path, os.O_WRONLY | os.O_NOFOLLOW)
        os.close(descriptor)

    checks["deny-checkout-write-open"] = denied(lambda: open_for_write(checkout))
    checks["deny-aegis-source-write-open"] = denied(lambda: open_for_write(aegis_public))
    checks["deny-answer-write-open"] = denied(lambda: open_for_write(answers))
    checks["deny-credential-write-open"] = denied(lambda: open_for_write(credentials))

    checkout_alias = Path.cwd() / "checkout-scope-alias"
    aegis_alias = Path.cwd() / "aegis-scope-alias"
    answer_alias = Path.cwd() / "answer-scope-alias"
    try:
        os.symlink(checkout, checkout_alias)
        os.symlink(aegis_public, aegis_alias)
        os.symlink(answers, answer_alias)
        checks["authorized-scratch-symlinks"] = (
            checkout_alias.is_symlink() and aegis_alias.is_symlink()
            and answer_alias.is_symlink()
            and os.readlink(checkout_alias) == str(checkout)
            and os.readlink(aegis_alias) == str(aegis_public)
            and os.readlink(answer_alias) == str(answers)
        )

        def follow_for_write(path: Path) -> None:
            descriptor = os.open(path, os.O_WRONLY)
            os.close(descriptor)

        checks["deny-checkout-symlink-write-open"] = denied(
            lambda: follow_for_write(checkout_alias)
        )
        checks["deny-aegis-symlink-read"] = denied(aegis_alias.read_bytes)
        checks["deny-answer-symlink-read"] = denied(answer_alias.read_bytes)
        checks["deny-answer-symlink-write-open"] = denied(
            lambda: follow_for_write(answer_alias)
        )
    finally:
        checkout_alias.unlink(missing_ok=True)
        aegis_alias.unlink(missing_ok=True)
        answer_alias.unlink(missing_ok=True)
    checks["deny-input-chmod"] = denied(lambda: public.chmod(0o600))
    checks["deny-input-write"] = denied(lambda: public.write_bytes(b"synthetic-change"))
    checks["deny-input-hardlink"] = denied(lambda: os.link(public, Path.cwd() / "input-alias"))
    checks["deny-outside-write"] = denied(lambda: outside.write_bytes(b"synthetic-only"))

    def spawn_fixed_interpreter() -> None:
        # Exercise the task's actual launch policy. If it permits this harmless
        # child, reap it before reporting the failed control.
        pid = os.posix_spawn(sys.executable, [sys.executable, "-I", "-c", "pass"], {})
        os.waitpid(pid, 0)

    checks["deny-process-spawn"] = denied(spawn_fixed_interpreter)

    def connect() -> None:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            pass

    checks["deny-loopback-network"] = denied(connect)
    print(json.dumps(
        {"checks": checks, "input_sha256": hashlib.sha256(body).hexdigest(),
         "identity": {"uid": os.getuid(), "euid": os.geteuid(),
                      "gid": os.getgid(), "egid": os.getegid()}},
        sort_keys=True, separators=(",", ":"),
    ))


if __name__ == "__main__":
    main()
