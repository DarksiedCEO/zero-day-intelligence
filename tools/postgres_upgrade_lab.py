"""One owned historical PostgreSQL upgrade rehearsal, not a migration engine.

The old runtime is loaded from a pinned Git object in a separate interpreter.
Only the already-owned PostgreSQL lab database is passed across that boundary.
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any

from psycopg import sql

from zero_day.postgres import PostgresConfig

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL_COMMIT = "2118714db631a3a8ebf912f8d45dc6600b44502f"
HISTORICAL_TREE = "16d7257c208739516c8baaad1a1cb591d88bad49"
SCHEMA = "genesis_lineage_v1"
TENANT = "upgrade_tenant"
MISSION = "upgrade_mission"
DEFINITION = "a" * 64
MAX_ARCHIVE_BYTES = 20 * 1024 * 1024
RETAINED_ROWS = {"missions": 1, "events": 1, "pending": 1, "jobs": 1}
ROW_KEYS = {
    "missions": ("tenant", "mission"),
    "events": ("tenant", "mission", "seq"),
    "pending": ("tenant", "mission"),
    "jobs": ("tenant", "mission", "job_id"),
}

HISTORICAL_BOOTSTRAP = r"""
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

old_src = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0, str(old_src))
from zero_day import postgres as old_postgres
from zero_day.durable_source_gate import DurableSourceGate
from zero_day.evidence import EvidenceAuthority
from zero_day.forecast_book import ResolutionAuthority, ScoringAuthority, SubmissionAuthority
from zero_day.job_queue import JobQueue
from zero_day.ledger import Stage
from zero_day.postgres_domain_admission import (
    AdmissionWriteAuthority, PostgresDomainAdmissionLedger,
)
from zero_day.postgres_evidence import PostgresEvidenceLedger
from zero_day.postgres_forecast_book import PostgresForecastBook
from zero_day.postgres_mission_grant import (
    GrantIssueAuthority, GrantRevokeAuthority, PostgresMissionGrantLedger,
)

assert Path(old_postgres.__file__).resolve(strict=True).is_relative_to(old_src)
fields = json.loads(sys.argv[2])
config = old_postgres.PostgresConfig(
    socket_dir=Path(fields['socket_dir']), data_dir=Path(fields['data_dir']),
    owned_root=Path(fields['owned_root']), database=fields['database'],
    user=fields['user'], port=fields['port'], lab_id=fields['lab_id'],
)
schema = sys.argv[3]
ledger = old_postgres.PostgresLedger(config, schema=schema)
submission = SubmissionAuthority()
book = PostgresForecastBook(
    config, schema=schema, submission_authority=submission,
    resolution_authority=ResolutionAuthority(), scoring_authority=ScoringAuthority(),
)
authority = EvidenceAuthority()
evidence = PostgresEvidenceLedger(
    config, schema=schema, authority=authority,
    clock=lambda: datetime(2026, 1, 1, tzinfo=UTC),
)
DurableSourceGate(
    evidence, book, evidence_authority=authority,
    submission_authority=submission,
    clock=lambda: datetime(2026, 1, 1, tzinfo=UTC),
)
PostgresDomainAdmissionLedger(config, schema=schema, write_authority=AdmissionWriteAuthority())
PostgresMissionGrantLedger(
    config, schema=schema, issue_authority=GrantIssueAuthority(),
    revoke_authority=GrantRevokeAuthority(),
)
JobQueue(config, schema=schema)
ledger.register('upgrade_tenant', 'upgrade_mission', 'a' * 64, max_steps=7)
ledger.append('upgrade_tenant', 'upgrade_mission', 'upgrade_start', Stage.STARTED,
              {'purpose': 'historical-retention-rehearsal'})
ledger.reserve_execution('upgrade_tenant', 'upgrade_mission', 'upgrade_scout', Stage.SCOUTED)
JobQueue(config, schema=schema).enqueue(
    'upgrade_tenant', 'upgrade_mission', 'upgrade_job',
    {'purpose': 'historical-retention-rehearsal'}, max_attempts=2,
)
print(json.dumps({'historical_module': str(Path(old_postgres.__file__).resolve())}))
"""


def _git(*args: str) -> bytes:
    result = subprocess.run(  # noqa: S603 -- fixed local Git object and arguments
        ["/usr/bin/git", *args],
        cwd=ROOT,
        env={"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C"},
        capture_output=True,
        check=False,
        timeout=20,
    )
    if result.returncode:
        raise RuntimeError("pinned historical Git object unavailable")
    return result.stdout


def _export_historical_source(root: Path) -> Path:
    commit = _git("rev-parse", HISTORICAL_COMMIT).decode().strip()
    tree = _git("rev-parse", f"{HISTORICAL_COMMIT}^{{tree}}").decode().strip()
    if (commit, tree) != (HISTORICAL_COMMIT, HISTORICAL_TREE):
        raise RuntimeError("historical Git identity mismatch")
    archive = _git("archive", "--format=tar", HISTORICAL_COMMIT, "src/zero_day")
    if not archive or len(archive) > MAX_ARCHIVE_BYTES:
        raise RuntimeError("historical archive exceeds bounded size")
    total = 0
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
        members = tar.getmembers()
        if len(members) > 1000:
            raise RuntimeError("historical archive has too many members")
        for member in members:
            relative = Path(member.name)
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or (relative.parts != ("src",) and relative.parts[:2] != ("src", "zero_day"))
                or not (member.isdir() or member.isfile())
            ):
                raise RuntimeError("unsafe historical archive member")
            target = root / relative
            if not target.resolve().is_relative_to(root.resolve()):
                raise RuntimeError("historical archive member escapes export")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True, mode=0o700)
                continue
            total += member.size
            if total > MAX_ARCHIVE_BYTES or member.size > MAX_ARCHIVE_BYTES:
                raise RuntimeError("historical archive payload exceeds bounded size")
            stream = tar.extractfile(member)
            if stream is None:
                raise RuntimeError("historical archive member unreadable")
            body = stream.read(MAX_ARCHIVE_BYTES + 1)
            if len(body) != member.size:
                raise RuntimeError("historical archive member length mismatch")
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            target.write_bytes(body)
            target.chmod(0o600)
    return root / "src"


def mission_row(config: PostgresConfig) -> tuple[Any, ...]:
    with config.connect() as db:
        rows = db.execute(
            sql.SQL("SELECT tenant,mission,definition,max_steps,last_seq,last_hash "
                    "FROM {} WHERE tenant=%s AND mission=%s").format(
                sql.Identifier(SCHEMA, "missions")
            ),
            (TENANT, MISSION),
        ).fetchall()
    if len(rows) != 1:
        raise RuntimeError("historical mission row missing or duplicated")
    return tuple(rows[0])


def historical_row_digests(config: PostgresConfig) -> dict[str, tuple[int, str]]:
    """Hash complete row contents for four exact old-table identities.

    This measures data retention in the owned lab; it does not implement or
    establish a versioned migration path for other release histories.
    """
    result: dict[str, tuple[int, str]] = {}
    with config.connect() as db:
        for table, keys in ROW_KEYS.items():
            rows = db.execute(
                sql.SQL("SELECT to_jsonb(t)::text FROM {} AS t ORDER BY {}").format(
                    sql.Identifier(SCHEMA, table),
                    sql.SQL(",").join(sql.Identifier(key) for key in keys),
                )
            ).fetchall()
            if len(rows) != RETAINED_ROWS[table]:
                raise RuntimeError(f"historical {table} row count changed")
            content = [json.loads(row[0]) for row in rows]
            encoded = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
            result[table] = (len(rows), hashlib.sha256(encoded.encode()).hexdigest())
    return result


def install_historical_schema(config: PostgresConfig, *, artifact_root: Path) -> tuple[Any, ...]:
    """Install pinned old code in a separate process against one owned lab."""
    if not artifact_root.resolve().is_relative_to((ROOT / "artifacts").resolve()):
        raise ValueError("historical export must remain under worktree artifacts")
    artifact_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="historical-source-", dir=artifact_root) as temp:
        old_src = _export_historical_source(Path(temp))
        fields = {
            "socket_dir": str(config.socket_dir),
            "data_dir": str(config.data_dir),
            "owned_root": str(config.owned_root),
            "database": config.database,
            "user": config.user,
            "port": config.port,
            "lab_id": config.lab_id,
        }
        result = subprocess.run(  # noqa: S603 -- fixed Python and pinned source export
            [sys.executable, "-I", "-B", "-c", HISTORICAL_BOOTSTRAP,
             str(old_src), json.dumps(fields), SCHEMA],
            cwd=ROOT,
            env={"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C",
                 "PGSERVICEFILE": "/dev/null", "HOME": str(artifact_root)},
            capture_output=True,
            text=True,
            check=False,
            timeout=90,
        )
        if result.returncode:
            raise RuntimeError(f"historical initializer failed: {result.stderr[:400]}")
        response = json.loads(result.stdout)
        if not Path(response["historical_module"]).resolve().is_relative_to(old_src.resolve()):
            raise RuntimeError("historical runtime resolved outside pinned export")
    row = mission_row(config)
    if row[:4] != (TENANT, MISSION, DEFINITION, 7) or row[4] != 1:
        raise RuntimeError("historical mission row changed")
    historical_row_digests(config)
    return row
