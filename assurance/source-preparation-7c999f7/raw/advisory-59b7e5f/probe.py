"""No database, sandbox or worker execution. Import the reviewed modules from Git."""

from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

PIN = "59b7e5f4b55938b586f25b3421cf903544b06090"
with TemporaryDirectory() as directory:
    names = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", PIN, "src/zero_day"]).decode().splitlines()
    for name in names:
        if not name.endswith(".py") or name.endswith("/fixtures.py"):
            continue
        out = Path(directory, name)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(subprocess.check_output(["git", "show", PIN + ":" + name]))
    sys.path.insert(0, str(Path(directory, "src")))
    from zero_day.contracts import Mission, Observation
    from zero_day.controller import laboratory_principals
    from zero_day.ledger import Ledger, ZERO
    from zero_day.phased_controller import _PhaseClock
    from zero_day.source_controller import SourceController
    from zero_day.source_gate import EvidenceScope, ObservationRef, SourceManifest

    start = datetime(2026, 11, 29, tzinfo=UTC)
    mission = Mission(tenant_id="t", mission_id="m", cutoff=start + timedelta(seconds=1))
    tick = [start]
    clock = _PhaseClock(lambda: tick[0])
    grants = laboratory_principals(mission, now=start)
    obs = Observation(observation_id="o", statement="public measurement", value=0.5,
                      baseline_probability=0.5, observed_at=start, source_sha256="a" * 64)
    ref = ObservationRef(scope=EvidenceScope(lab_id="lab", database="genesis_lab_test", schema_name="genesis_test"),
                         record_id="s", record_version=3, tenant_id="t", source_sha256="a" * 64,
                         observation_id="o", observation_sha256="b" * 64, binding_sha256="c" * 64)
    req = SimpleNamespace(mission=mission, manifest=SourceManifest(refs=(ref,)))
    seen = []

    class StopBeforeStartup(Exception):
        pass

    def reserve(*args):
        seen.append("reservation")
        tick[0] = mission.cutoff + timedelta(microseconds=1)

    def proof(*args):
        seen.append("startup proof entry")
        raise StopBeforeStartup

    noop = lambda *a, **k: None
    ctrl = object.__new__(SourceController)
    ctrl._inputs = lambda *a, **k: (req, "d" * 64, grants, clock)
    ctrl._recover = lambda *a, **k: ([], False, None)
    ctrl._ledger = SimpleNamespace(exclusive=lambda *a: nullcontext(), register=noop, append=noop,
                                   ensure_capacity=noop, reserve_execution=reserve,
                                   config=SimpleNamespace(connect=lambda: nullcontext(object())))
    ctrl._admissions = SimpleNamespace(_evidence=SimpleNamespace(_load=lambda *a: (None, 4, "e"*64, 100)),
                                       _gate=SimpleNamespace(_observations=lambda *a: (obs,)))
    ctrl._sandbox = SimpleNamespace(self_test=proof)
    try:
        ctrl.prepare(req, principals=grants)
    except StopBeforeStartup:
        print("Expired cutoff after reservation; reached:", seen)
    else:
        raise AssertionError("unexpected return")
    assert seen == ["reservation", "startup proof entry"]

    class StopBeforeBodies(Exception):
        pass

    class ReadObserver:
        def execute(self, statement, params):
            if "FROM missions" in statement:
                return SimpleNamespace(fetchone=lambda: ("d"*64, 3, 0, ZERO))
            if "FROM events" in statement:
                print("First event query:", statement)
                raise StopBeforeBodies
            raise AssertionError(statement)

    try:
        object.__new__(Ledger)._history(ReadObserver(), "t", "m")
    except StopBeforeBodies:
        pass
