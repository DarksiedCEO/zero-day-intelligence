"""Manual scoped own-resource recovery; default is kernel checks only."""
import argparse
import errno
import hashlib
import json
import os
import stat
import subprocess
from datetime import UTC, datetime
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent

def require(condition):
    if not condition:
        raise RuntimeError('scoped ownership or identity precondition failed')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def regular(path, limit=1024 * 1024):
    require(path.is_relative_to(ROOT / 'artifacts') and path.resolve() == path)
    s = path.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and (s.st_uid == os.geteuid()))
    require(not s.st_mode & 18 and s.st_size <= limit)
    return path.read_bytes()

def verify(candidate):
    for name, expected in candidate['proof_sha256'].items():
        require(hashlib.sha256(regular(ROOT / name)).hexdigest() == expected)
    run = Path(candidate['owned_run'])
    data = Path(candidate['data_dir'])
    marker = json.loads(regular(run / '.genesis-postgres-lab.json'))
    lifecycle = json.loads(regular(run / 'lifecycle.json'))
    lines = regular(data / 'postmaster.pid', 4096).decode().splitlines()
    process = candidate['retained_process_record']
    pid, key, ident, start = (candidate['postmaster_pid'], candidate['segment']['key'], candidate['segment']['id'], candidate['postmaster_start_epoch'])
    require(all((type(v) is int for v in [pid, key, ident, start])))
    require(lines[0] == str(pid) and lines[1] == str(data))
    require(lines[2] == str(start) and list(map(int, lines[6].split())) == [key, ident])
    require(data.stat().st_ino == key)
    require(marker == {'kind': 'zero-day-postgres-lab', 'lab_id': candidate['lab_id'], 'data_dir': str(data)})
    require(lifecycle['lab_id'] == marker['lab_id'] and lifecycle['stopped'] is True)
    require(process in lifecycle['processes'])
    require(process['parent_owned'] is True and process['reaped'] is True)
    require(process['returncode'] == -9 and process['shutdown']['forced'] is True)
    require(process['pid'] == pid and process['argv'][1:] == ['-D', str(data)])
    require(Path(process['argv'][0]).name == 'postgres')
    try:
        os.kill(pid, 0)
    except OSError as exc:
        require(exc.errno == errno.ESRCH)
    else:
        raise RuntimeError('creator PID currently exists; leave resource untouched')
    return [str(ident), str(key), str(pid), str(start)]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--remove', action='store_true')
    parser.add_argument('--receipt', required=True, type=Path)
    args = parser.parse_args()
    manifest_path = OUT / 'guard-build/manifest.json'
    manifest_bytes = regular(manifest_path)
    require(hashlib.sha256(manifest_bytes).hexdigest() ==
            'f8efe0439e6b3a80ed96aca3ba4f9b82b8f23f492b5b526c9623715a75725be3')
    manifest = json.loads(manifest_bytes)
    helper = Path(manifest['binary'])
    require(helper == OUT / 'guard-build/owned-sysv-shm')
    require(Path(manifest['source']) == ROOT / 'tools/owned_sysv_shm.c')
    require(digest(Path(manifest['source'])) == manifest['source_sha256'])
    require(hashlib.sha256(regular(helper)).hexdigest() == manifest['binary_sha256'])
    proof_bytes = regular(OUT / 'candidate-proof.json')
    require(hashlib.sha256(proof_bytes).hexdigest() ==
            'c9325cd1b8150fd5c94858400cc5238f00b03aa71152a4ffcdc3ff3bb672336a')
    candidates = json.loads(proof_bytes)['owned_exact_forced_orphan_candidates']
    require(len(candidates) == 16 and len({c['segment']['id'] for c in candidates}) == 16)
    operation = 'remove' if args.remove else 'check'
    report = {'started_at': datetime.now(UTC).isoformat(), 'operation': operation,
              'script_sha256': digest(Path(__file__)), 'helper_manifest_sha256': digest(manifest_path),
              'candidate_proof_sha256': hashlib.sha256(proof_bytes).hexdigest(), 'records': [],
              'limits': ['Trusted host and quiescent exact candidate directories.',
                         'No atomic kernel compare-and-remove or same-UID hostile-race guarantee.',
                         'Intent/outcome fsync supports process-crash reconciliation; no power-loss guarantee.',
                         'Forced source runs remain failed after resource recovery.']}
    receipt = args.receipt.absolute()
    require(receipt.resolve() == receipt and receipt.is_relative_to(OUT))
    with receipt.open('x', encoding='utf-8') as stream:
        receipt.chmod(0o600)
        def emit(event, payload):
            stream.write(json.dumps({'event': event, **payload}, sort_keys=True) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        emit('start', {key: value for key, value in report.items() if key != 'records'})
        try:
            for c in candidates:
                record = {'id': c['segment']['id'], 'proof_checked_at': datetime.now(UTC).isoformat()}
                report['records'].append(record)
                scalars = verify(c)
                require(digest(helper) == manifest['binary_sha256'])
                command = [str(helper), '--remove' if args.remove else '--check', *scalars]
                emit('intent', {**record, 'argv': command})
                result = subprocess.run(command, env={'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'},
                                        capture_output=True, text=True, timeout=2, close_fds=True)
                require(len(result.stdout) < 4096 and len(result.stderr) < 4096)
                record.update(argv=command, exit_code=result.returncode, stdout=result.stdout,
                              stderr=result.stderr, observed_at=datetime.now(UTC).isoformat())
                emit('outcome', record)
                parsed = json.loads(result.stdout)
                require(result.returncode == 0 and parsed['state'] == ('REMOVED' if args.remove else 'CHECKED'))
                require(parsed['version'] == 1 and parsed['operation'] == operation and parsed['errno'] == 0)
                require([parsed[k] for k in ('id', 'key', 'pid', 'start')] == list(map(int, scalars)))
                require(parsed['snapshot'] == {'uid': os.geteuid(), 'cuid': os.geteuid(),
                        'creator_pid': c['postmaster_pid'], 'ctime': c['postmaster_start_epoch'],
                        'size': 56, 'nattch': 0})
            report['state'] = 'COMPLETED'
        except BaseException as exc:
            report.update(state='FAILED_OR_HELD', error_type=type(exc).__name__)
            raise
        finally:
            report['finished_at'] = datetime.now(UTC).isoformat()
            emit('finished', report)


if __name__ == '__main__':
    main()
