"""Defensive checks for the pinned SourceGate, using one fresh owned cluster."""
from pathlib import Path
import argparse
from dataclasses import replace
from datetime import UTC, datetime, timedelta
import hashlib
import json
import subprocess
import sys
from uuid import uuid4

PIN = "030189911ae8ae176ce990a51acd34b4efaa8275"
TREE = "0724ac11987b342fc433b73325f4e6178d5a2c69"
OUT = Path(__file__).resolve().parent
ROOT = OUT.parent / "source-gate-0301899-execution"


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh-native", action="store_true", required=True)
    parser.parse_args()
    check(Path.cwd().resolve() == ROOT, "expected isolated execution checkout")
    pin, tree = subprocess.check_output(["git", "rev-parse", "HEAD", "HEAD^{tree}"], text=True).splitlines()
    check((pin, tree) == (PIN, TREE), "wrong source pin")
    check(not subprocess.check_output(["git", "diff", "HEAD", "--", "src", "tools"]), "tracked source changed")
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

    from postgres_lab import owned_postgres_session
    from psycopg import sql
    from zero_day.evidence import EvidenceAuthority
    from zero_day.forecast_book import CandidateForecast, CaseProbability, ForecastBookConflict, FrozenForecastBundle, ResolutionAuthority, ScoringAuthority, SubmissionAuthority
    from zero_day.postgres import ensure_lab_schema
    from zero_day.postgres_evidence import PostgresEvidenceLedger
    from zero_day.postgres_forecast_book import PostgresForecastBook
    from zero_day.source_gate import ObservationRef, SourceGate, SourceManifest
    from zero_day.source_import import SourceImporter

    now = datetime.now(UTC)
    schema = "genesis_" + "s" * 55   # One actual 63-byte schema per database.
    raw = b'{"format_version":1,"synthetic":true,"statement":"sample","value":0.4,"baseline_probability":0.5}'
    report = {"pin": pin, "tree": tree, "argv": [sys.executable, *sys.argv], "schema_length": len(schema), "observations": {}}
    def owners(config):
        ea, sa = EvidenceAuthority(), SubmissionAuthority()
        ev = PostgresEvidenceLedger(config, schema=schema, authority=ea)
        book = PostgresForecastBook(config, schema=schema, submission_authority=sa, resolution_authority=ResolutionAuthority(), scoring_authority=ScoringAuthority())
        gate = SourceGate(ev, book, evidence_authority=ea, submission_authority=sa, clock=lambda:now)
        return ev, book, gate, ea, sa

    artifact_root = ROOT / "artifacts/source-gate-native-conformance"
    with owned_postgres_session(ROOT / "artifacts/postgres-lab/install/bin", artifact_root=artifact_root) as session:
        config = session.config
        root = config.owned_root
        with config.connect() as conn:
            version, maximum, database = conn.execute("SELECT version(),current_setting('max_identifier_length'),current_database()").fetchone()
            check(database == config.database, "wrong database")
        report["observations"]["server"] = {"version": version, "max_identifier_bytes": int(maximum)}
        check(len(schema) == int(maximum), "unexpected server identifier limit")
        # One isolated object, with no peer or lookup through another owner's spelling.
        probe_schema = "genesis_" + "q"*56
        ensure_lab_schema(config, probe_schema)
        with config.connect() as conn:
            oid, catalog_name = conn.execute("SELECT oid,nspname::text FROM pg_namespace WHERE nspname=%s", (probe_schema,)).fetchone()
        report["observations"]["isolated_identifier_round_trip"] = {"requested":probe_schema,"stored":catalog_name,"oid":oid,"byte_equal":probe_schema == catalog_name}
        evidence, book, gate, ea, sa = owners(config)
        imported = SourceImporter(evidence, clock=lambda:now).import_bound_bytes("record", "t", "obs", raw, hashlib.sha256(raw).hexdigest(), authority=ea)
        ref = ObservationRef.from_binding(gate.scope, imported)
        manifest = SourceManifest(refs=(ref,))
        probs = (CaseProbability(case_id="case", probability=0.5),)
        bundle = FrozenForecastBundle(tenant_id="t",mission_id="mission",cutoff=now+timedelta(minutes=5),forecast_at=now,dataset_sha256=manifest.sha256(),baseline_name="public",baseline=probs,candidates=(CandidateForecast(candidate_id="c",predictions=probs),))
        result = gate.submit(bundle, manifest)
        check(result.certification == "HELD" and book.frozen("t","mission",authority=sa) == bundle,"forecast persistence mismatch")
        try:
            gate.submit(bundle, manifest)
        except ForecastBookConflict:
            report["observations"]["equal_repeat"] = "denied"
        else:
            raise RuntimeError("duplicate admission")
        report["observations"]["first_freeze"] = {"head":result.evidence_head_seq,"digest":result.forecast_sha256}
        sibling = replace(config, database="genesis_lab_" + uuid4().hex)
        with config.connect() as conn:
            conn.autocommit = True
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(sibling.database)))
        _, _, other_gate, _, _ = owners(sibling)
        with sibling.connect() as conn:
            actual_sibling = conn.execute("SELECT current_database()").fetchone()[0]
        check(actual_sibling != database and actual_sibling == sibling.database, "sibling identity mismatch")
        report["observations"]["local_exported_scopes"] = {"databases": [database,actual_sibling],"scopes":[g.scope.model_dump(mode="json") for g in (gate,other_gate)],"distinct": gate.scope != other_gate.scope}
    lifecycle = json.loads((root / "lifecycle.json").read_text())
    check(lifecycle["stopped"] and not lifecycle["faults"] and all(p["reaped"] and p["returncode"]==0 and not p["shutdown"]["forced"] for p in lifecycle["processes"]), "fresh session did not stop normally")
    report["lifecycle_file"] = str(root/"lifecycle.json")
    report["normal_reap"] = True
    report["limits"] = ["One independent 64-byte test schema, with no colliding peer. The gate submission uses the 63-byte boundary.", "No cross-owner data lookup, interleaved write, or historical IPC operation."]
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
