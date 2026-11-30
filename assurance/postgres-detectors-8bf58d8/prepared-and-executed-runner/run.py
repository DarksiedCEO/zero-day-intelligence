"""Fixed focused Python3.14 PostgreSQL calibration. Execute only after root releases the lane."""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import importlib.metadata
import json
import subprocess
import sys
import tempfile
import time
import traceback
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

WORKSPACE = Path('/Users/andrelove/Documents/ChatGPT/Z Best Media V2/zero-day-intelligence')
SOURCE = WORKSPACE / 'artifacts/detectors-8bf58d8-execution'
PLAN = WORKSPACE / 'artifacts/pg-detector-314-plan'
OUTPUT = SOURCE / 'artifacts/focused-pg-detectors-314-8bf58d8'
PIN = '8bf58d824b93e2dbef4185f9b6aedceaf178eb0f'
TREE = 'e890c2187f644647be345c388a80ea7732abd047'
NAMES = ('queue-expiry-automatic-redelivery', 'evidence-append-event-cap-ignored')


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


EXPECTED_FAILURES = {
    'queue-expiry-automatic-redelivery': (
        'builtins.AssertionError',
        'AssertionError: expired jobs must become HELD without transient automatic redelivery',
    ),
    'evidence-append-event-cap-ignored': (
        'pytest.fail',
        'Failed: event cap must deny before applying the new operation',
    ),
}


def read_junit(path):
    require(path.is_file() and path.stat().st_size <= 2 * 1024 * 1024, 'bounded JUnit required')
    raw = path.read_bytes()
    require(b'<!DOCTYPE' not in raw and b'<!ENTITY' not in raw, 'JUnit declarations refused')
    root = ET.fromstring(raw)
    cases = list(root.iter('testcase'))
    counts = {'tests':len(cases), 'failures':sum(c.find('failure') is not None for c in cases),
              'errors':sum(c.find('error') is not None for c in cases),
              'skips':sum(c.find('skipped') is not None for c in cases)}
    suites = list(root.iter('testsuite'))
    expected = dict(counts); expected['skipped'] = expected.pop('skips')
    require(len(suites)==1 and all(int(suites[0].get(k,'-1'))==v for k,v in expected.items()),
            'JUnit aggregate totals differ from actual cases')
    return counts,cases


def junit(path):
    return read_junit(path)[0]


def validate_phase(mutation,path,result,*,baseline=False):
    counts,cases = read_junit(path)
    selected_path, selected_name = mutation['test'].split('::')
    selected_class = selected_path.removeprefix('../').removesuffix('.py').replace('/','.')
    require(len(cases)==1 and cases[0].get('classname')==selected_class
            and cases[0].get('name')==selected_name, 'JUnit selected testcase identity differs')
    classes = json.loads(path.with_suffix('.classes.json').read_text())
    if baseline:
        require(result['classification']=='SURVIVED' and result['returncode']==0
                and counts=={'tests':1,'failures':0,'errors':0,'skips':0} and classes==[],
                'nonzero clean selected baseline failed')
        return {'counts':counts,'classname':selected_class,'name':selected_name}
    expected_class, expected_message = EXPECTED_FAILURES[mutation['name']]
    require(result['classification']=='KILLED' and result['returncode']==1
            and counts=={'tests':1,'failures':1,'errors':0,'skips':0}
            and classes==[expected_class], 'unacceptable mutant case count or failure class')
    failure = cases[0].find('failure')
    require(failure is not None, 'selected mutant failure missing')
    message = failure.get('message','').splitlines()
    require(message and message[0]==expected_message,
            'mutant failure is not the intended early boundary assertion')
    return {'counts':counts,'classname':selected_class,'name':selected_name,
            'actual_failure_class':expected_class,'intended_diagnostic':message[0]}


def accept_mutant(record,mutation,path):
    # Canonical output remains raw evidence; accepted state changes only after every check.
    record['canonical_classification'] = record['mutant']['classification']
    record['state'] = 'INCONCLUSIVE'
    accepted = validate_phase(mutation,path,record['mutant'])
    record['accepted_boundary_evidence'] = accepted
    record['state'] = 'KILLED'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute-after-lane-release', action='store_true')
    args = parser.parse_args()
    if not args.execute_after_lane_release:
        parser.error('Preparation only. Root must explicitly release the native lane before execution.')
    require(Path.cwd() == SOURCE, 'run only from the fixed pinned clone')
    interpreter = SOURCE / '.venv314/bin/python'
    require(Path(sys.executable).absolute() == interpreter
            and sys.implementation.name == 'cpython' and sys.version_info[:2] == (3,14),
            'fixed current-clone CPython3.14 required')
    plan = json.loads((PLAN/'plan.json').read_text())
    require(sha(Path(__file__)) == plan['runner_sha256'], 'runner differs from reviewed preparation')
    require(subprocess.check_output(['/usr/bin/git','rev-parse','HEAD','HEAD^{tree}'],
                                    cwd=SOURCE,text=True).splitlines() == [PIN,TREE], 'wrong Git pin')
    sys.path.insert(0,str(SOURCE/'tools'))
    import postgres_mutation_check as catalog
    from mutation_check import apply_patch, classify, digest, pinned_subject, run_tests
    from postgres_lab import owned_postgres, validate_server_binaries
    from run_phased_laboratory import lifecycle_receipt
    import zero_day

    files = catalog.source_files(SOURCE)
    before = {str(p.relative_to(SOURCE)):digest(p) for p in files}
    require(pinned_subject(SOURCE,before) == [PIN,TREE], 'pinned clean source required')
    package = Path(zero_day.__file__).resolve().parent
    direct = json.loads(importlib.metadata.distribution('zero-day-intelligence').read_text('direct_url.json') or '{}')
    require(package.is_relative_to(SOURCE/'.venv314')
            and direct.get('dir_info',{}).get('editable',False) is False,
            'regular installed package required')
    runtime = {p.name:sha(p) for p in sorted((SOURCE/'src/zero_day').glob('*.py'))}
    require(len(runtime)==28 and all(sha(package/name)==value for name,value in runtime.items()),
            'installed runtime differs from pinned source')
    selected = tuple(next(m for m in catalog.MUTATIONS if m.name==name) for name in NAMES)
    require([dataclasses.asdict(m) for m in selected] == plan['mutations'], 'catalog tuple drift')
    pg_bin = validate_server_binaries(SOURCE/'artifacts/postgres-lab/install/bin')
    OUTPUT.mkdir(parents=True,exist_ok=False)
    started = time.monotonic()
    report = {'state':'INCONCLUSIVE','source_binding':'PINNED_AT_START',
              'git_identity':[PIN,TREE],'source_hashes':before,'results':[],
              'interpreter':str(interpreter),'interpreter_sha256':sha(interpreter.resolve()),
              'installed_runtime_hashes':runtime,'installed_package':str(package),
              'runner_sha256':sha(Path(__file__)),'invocation':sys.argv,'cwd':str(SOURCE),
              'started_at':datetime.now(UTC).isoformat(),
              'server_manifest':json.loads((pg_bin.parent.parent/'manifest.json').read_text()),
              'actual_relocated_pg_bin':str(pg_bin),
              'actual_pg_binary_hashes':{name:sha(pg_bin/name) for name in ('postgres','initdb','pg_ctl','psql')},
              'scope':'Two unchanged catalog tuples on CPython3.14; not full44 catalog or certification.'}
    server_run = None
    try:
        with tempfile.TemporaryDirectory(prefix='genesis-pg314-detectors-') as temporary:
            subjects = {}
            with owned_postgres(pg_bin,artifact_root=OUTPUT/'server') as config:
                server_run = config.owned_root
                report['server_run'] = str(server_run)
                config_path = server_run/'connection.json'
                # Every clean baseline must pass before either source omission is planted.
                for mutation in selected:
                    location = OUTPUT/mutation.name
                    subject = Path(temporary)/mutation.name
                    catalog.snapshot(SOURCE,subject)
                    subjects[mutation.name] = subject
                    record = {'mutation':dataclasses.asdict(mutation),'state':'INCONCLUSIVE',
                              'patch_sha256':hashlib.sha256(json.dumps(dataclasses.asdict(mutation),sort_keys=True).encode()).hexdigest(),
                              'test_sha256':digest((subject/'tests'/mutation.test.split('::')[0]).resolve())}
                    report['results'].append(record)
                    require(record['test_sha256']==plan['detector_sha256'][mutation.name],
                            'detector differs from prepared pin')
                    record['baseline'] = run_tests(interpreter,subject,mutation.test,
                        location/'baseline',60,working_directory=SOURCE,postgres_config=config_path)
                    record['baseline_junit'] = junit(location/'baseline/junit.xml')
                    record['accepted_baseline_evidence'] = validate_phase(
                        record['mutation'],location/'baseline/junit.xml',record['baseline'],baseline=True)
                for record, mutation in zip(report['results'],selected,strict=True):
                    subject = subjects[mutation.name];target = subject/'src/zero_day'/mutation.path
                    record['source_before_sha256'] = digest(target)
                    require(record['source_before_sha256']==plan['source_sha256'][mutation.name],
                            'source differs from prepared pin')
                    apply_patch(target,mutation.old,mutation.new)
                    compile(target.read_text(),str(target),'exec')
                    record['source_after_sha256'] = digest(target)
                    location = OUTPUT/mutation.name/'mutant'
                    record['mutant'] = run_tests(interpreter,subject,mutation.test,location,60,
                        working_directory=SOURCE,postgres_config=config_path)
                    record['mutant_junit'] = junit(location/'junit.xml')
                    record['actual_failure_classes'] = json.loads((location/'junit.classes.json').read_text())
                    record['canonical_classification'] = record['mutant']['classification']
                    require(classify(record['mutant']['returncode'],location/'junit.xml')
                            ==record['mutant']['classification'],'canonical classification mismatch')
                    accept_mutant(record,record['mutation'],location/'junit.xml')
            report['lifecycle_sha256'] = lifecycle_receipt(server_run)
            report['lifecycle'] = json.loads((server_run/'lifecycle.json').read_text())
        require(pinned_subject(SOURCE,before)==[PIN,TREE], 'source identity changed')
        report['source_binding'] = 'PINNED_CLEAN'
    except BaseException as exc:
        report['error'] = {'class':type(exc).__module__+'.'+type(exc).__qualname__,
                           'message':str(exc),'traceback':traceback.format_exc()}
    finally:
        after = {str(p.relative_to(SOURCE)):digest(p) for p in files}
        report['source_unchanged'] = before==after
        report['killed'] = sum(r['state']=='KILLED' for r in report['results'])
        report['total'] = len(selected)
        report['ended_at'] = datetime.now(UTC).isoformat()
        report['elapsed_before_report_seconds'] = time.monotonic()-started
        successful = ('error' not in report and report['source_binding']=='PINNED_CLEAN'
                      and report['source_unchanged'] and report['killed']==report['total']==2
                      and 'lifecycle_sha256' in report)
        report['state'] = 'COMPLETED' if successful else 'INCONCLUSIVE'
        # No terminal success is emitted before its report file closes successfully.
        with (OUTPUT/'report.json').open('x') as stream:
            json.dump(report,stream,indent=2,sort_keys=True,allow_nan=False);stream.write('\n')
    print(json.dumps({'state':report['state'],'killed':report['killed'],'total':2,
                      'report':str(OUTPUT/'report.json')}))
    return 0 if successful else 1


if __name__=='__main__':
    raise SystemExit(main())
