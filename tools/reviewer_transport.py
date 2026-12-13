"""Closed public-byte transport protocol; no reviewer or evidence authority."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal, Self, cast

from audit_laboratory_evidence import Reader
from pydantic import Field, model_validator

from zero_day.contracts import StrictModel

AEGIS_COMMIT = "7085b69661fb7e83557f74e0a75b74c7ca9e8e6a"
AEGIS_TREE = "9c34548e3c5e2c9e4c7c0d8f1b4518f28f4ef784"
ROSTER_TREE = "1773c10d7eaefc6355237c3dd926885e2ea9bad7"
ROSTER_SHA256 = "338a2d45c10c48c30a7b50b48335334948fd4b0595d71c6020221de84a1fb195"
PURPOSE: Literal["PINNED_DEFINITION_TRANSPORT_CANARY"] = "PINNED_DEFINITION_TRANSPORT_CANARY"
DOMAIN = b"genesis-reviewer-transport-v2\0"
MAX_REPLY_BYTES = 4096
MAX_INPUT_BYTES = 32768

Name = Literal["definition.md", "finder-contract.md", "guardrails.md", "public-input.txt"]
NAMES: tuple[Name, ...] = (
    "definition.md", "finder-contract.md", "guardrails.md", "public-input.txt"
)
FIXTURES = {
    "public-a": b"Public synthetic transport fixture A.\n",
    "public-b": b"Public synthetic transport fixture B.\n",
}
# Original public blobs; neither corpus, answer keys nor installed agent files.
REFERENCES = (
    ("crew/agents/completeness.md", 10363,
     "4da83747194c48aeb7a197c564ff5a25c665e3cd66ba600400d0cdfc7dc016d6"),
    ("crew/finder-contract.md", 5860,
     "367e57f6a12f645814ffedf9a4dd9ebfb0be3e8eee259cf1cb3f2ab7f6694adf"),
    ("crew/guardrails.md", 3174,
     "ae3e5d09c2add1b79cb937e3e00b40f1e6f50205445d7773b4500bb10e4f717b"),
)
ROLES = frozenset({
    "aegis-source", "aegis-security", "trust-boundary", "aegis-data", "aegis-runtime",
    "reliability-verification", "test-verification", "supply-chain", "completeness",
    "rt-blackout", "rt-counterfeit", "rt-gremlin", "rt-inquisitor", "rt-labyrinth",
    "rt-mutagen", "rt-nemesis", "rt-puppeteer", "rt-revenant", "rt-siphon",
    "rt-splitsecond", "rt-usurper", "aegis-reporter",
})

Sha256 = Annotated[str, Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")]
GitId = Annotated[str, Field(min_length=40, max_length=40, pattern=r"^[0-9a-f]{40}$")]
AttemptId = Annotated[str, Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")]
Version = Annotated[int, Field(ge=1, le=1)]
ReplyVersion = Annotated[int, Field(ge=2, le=2)]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False)


@dataclass(frozen=True)
class BoundInputs:
    fixture_id: str
    definition: bytes
    finder_contract: bytes
    guardrails: bytes

    @property
    def files(self) -> tuple[tuple[Name, bytes], ...]:
        return tuple(zip(NAMES, (
            self.definition, self.finder_contract, self.guardrails, FIXTURES[self.fixture_id]
        ), strict=True))


def bind_inputs(
    fixture_id: str, *, definition: bytes, finder_contract: bytes, guardrails: bytes
) -> BoundInputs:
    if type(fixture_id) is not str or fixture_id not in FIXTURES:
        raise ValueError("only registered public synthetic fixtures are admitted")
    bodies = (definition, finder_contract, guardrails)
    for body, (_path, length, sha256) in zip(bodies, REFERENCES, strict=True):
        if type(body) is not bytes or len(body) != length or digest(body) != sha256:
            raise ValueError("public canonical reference bytes do not match")
    return BoundInputs(fixture_id, definition, finder_contract, guardrails)


class FileDigest(StrictModel):
    name: Name
    bytes: Annotated[int, Field(ge=1, le=MAX_INPUT_BYTES)]
    sha256: Sha256


def expected_files(inputs: BoundInputs) -> tuple[FileDigest, ...]:
    if type(inputs) is not BoundInputs:
        raise ValueError("bound public inputs required")
    checked = bind_inputs(
        inputs.fixture_id, definition=inputs.definition,
        finder_contract=inputs.finder_contract, guardrails=inputs.guardrails,
    )
    return tuple(FileDigest(name=n, bytes=len(b), sha256=digest(b)) for n, b in checked.files)


class Task(StrictModel):
    format_version: Version = 1
    purpose: Literal["PINNED_DEFINITION_TRANSPORT_CANARY"] = PURPOSE
    attempt_id: AttemptId
    fixture_id: Literal["public-a", "public-b"]
    aegis_commit: GitId = AEGIS_COMMIT
    aegis_tree: GitId = AEGIS_TREE
    roster_tree: GitId = ROSTER_TREE
    definition_id: Literal["completeness"] = "completeness"
    worker_sha256: Sha256
    files: Annotated[tuple[FileDigest, ...], Field(min_length=4, max_length=4)]

    @model_validator(mode="after")
    def closed_public_scope(self) -> Self:
        if (self.aegis_commit, self.aegis_tree, self.roster_tree) != (
            AEGIS_COMMIT, AEGIS_TREE, ROSTER_TREE
        ):
            raise ValueError("unknown canonical source identity")
        if tuple(f.name for f in self.files) != NAMES:
            raise ValueError("unexpected or reordered input names")
        want = [(length, sha) for _path, length, sha in REFERENCES]
        public = FIXTURES[self.fixture_id]
        want.append((len(public), digest(public)))
        if [(f.bytes, f.sha256) for f in self.files] != want:
            raise ValueError("input claims do not match the registered public bytes")
        return self


def make_task(
    attempt_id: str, fixture_id: str, inputs: BoundInputs, worker_sha256: str
) -> Task:
    if type(inputs) is not BoundInputs or fixture_id != inputs.fixture_id:
        raise ValueError("task fixture differs from its public binding")
    if fixture_id not in ("public-a", "public-b"):
        raise ValueError("unknown fixture")
    return Task(
        attempt_id=attempt_id, fixture_id=cast(Literal["public-a", "public-b"], fixture_id),
        worker_sha256=worker_sha256,
        files=expected_files(inputs),
    )


def task_bytes(task: Task) -> bytes:
    # Revalidate construct/copy-bypassed objects at the consuming boundary.
    checked = Task.model_validate(task.model_dump())
    return (canonical(checked.model_dump(mode="json")) + "\n").encode("ascii")


class ProcessIdentity(StrictModel):
    uid: Annotated[int, Field(ge=0)]
    euid: Annotated[int, Field(ge=0)]
    gid: Annotated[int, Field(ge=0)]
    egid: Annotated[int, Field(ge=0)]


class Reply(StrictModel):
    format_version: ReplyVersion
    purpose: Literal["PINNED_DEFINITION_TRANSPORT_CANARY"]
    attempt_id: AttemptId
    task_sha256: Sha256
    files: Annotated[tuple[FileDigest, ...], Field(min_length=4, max_length=4)]
    identity: ProcessIdentity
    response_sha256: Sha256


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate reply field")
        result[name] = value
    return result


def _not_integer(value: str) -> object:
    raise ValueError("floating or nonfinite protocol values are forbidden")


def verify_reply(task: Task, stdout: str) -> Reply:
    task_wire = task_bytes(task)
    if (
        type(stdout) is not str or not stdout.isascii()
        or not 0 < len(stdout) <= MAX_REPLY_BYTES
    ):
        raise ValueError("bounded ASCII transport reply required")
    raw = json.loads(stdout, object_pairs_hook=_pairs, parse_float=_not_integer,
                     parse_constant=_not_integer)
    # JSON mode is deliberate: its array is the wire representation of a tuple.
    reply = Reply.model_validate_json(canonical(raw))
    if stdout != canonical(reply.model_dump(mode="json")) + "\n":
        raise ValueError("one canonical JSON line required")
    if (
        reply.attempt_id != task.attempt_id
        or reply.task_sha256 != digest(task_wire)
        or reply.files != task.files
    ):
        raise ValueError("reply is stale, foreign or contradicts the original task")
    preimage = canonical(reply.model_dump(mode="json", exclude={"response_sha256"})).encode()
    if reply.response_sha256 != digest(DOMAIN + preimage):
        raise ValueError("task-bound response digest mismatch")
    return reply


class _PinnedReader(Reader):
    def git(self, *arguments: str) -> bytes:
        return super().git("--no-replace-objects", "-c", "protocol.allow=never", *arguments)


def load_reference(repository: Path, fixture_id: str = "public-a") -> BoundInputs:
    """Read only exact public objects, never checkout files or protected corpora."""
    repository = Path(repository).absolute()
    if (
        not repository.is_dir()
        or any(part.is_symlink() for part in (repository, *repository.parents))
        or repository.resolve(strict=True) != repository
    ):
        raise ValueError("regular canonical source directory required")
    reader = _PinnedReader(repository)
    if (
        reader.git("cat-file", "-t", AEGIS_COMMIT).strip() != b"commit"
        or reader.git("rev-parse", AEGIS_COMMIT + "^{tree}").decode().strip() != AEGIS_TREE
        or reader.git("rev-parse", AEGIS_COMMIT + ":crew/agents").decode().strip() != ROSTER_TREE
    ):
        raise ValueError("canonical AEGIS source pin mismatch")
    entries = reader.git("ls-tree", "-rz", AEGIS_COMMIT, "--", "crew/agents")
    inventory: dict[str, str] = {}
    for entry in entries.rstrip(b"\0").split(b"\0"):
        header, path = entry.decode("ascii").split("\t")
        mode, kind, _oid = header.split()
        if mode != "100644" or kind != "blob" or path not in {
            "crew/agents/" + name + ".md" for name in ROLES
        }:
            raise ValueError("unexpected canonical definition entry")
        body = reader.blob(AEGIS_COMMIT, path)
        if not 0 < len(body) <= MAX_INPUT_BYTES:
            raise ValueError("definition inspection limit exceeded")
        inventory[path] = digest(body)
    if (
        len(inventory) != 22
        or digest(canonical(inventory).encode()) != ROSTER_SHA256
    ):
        raise ValueError("canonical definition roster differs")
    bodies = []
    for path, _length, _sha in REFERENCES:
        entry = reader.git("ls-tree", "-z", AEGIS_COMMIT, "--", path)
        if (
            not entry.startswith(b"100644 blob ")
            or not entry.endswith(b"\t" + path.encode() + b"\0")
        ):
            raise ValueError("canonical reference must be a regular Git blob")
        bodies.append(reader.blob(AEGIS_COMMIT, path))
    return bind_inputs(
        fixture_id, definition=bodies[0], finder_contract=bodies[1], guardrails=bodies[2]
    )
