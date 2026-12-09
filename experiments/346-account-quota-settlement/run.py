"""Recompile the registered panel with the normal Scanner CLI and sealed receipts."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import gzip
import shutil
import sys

HERE = Path(__file__).resolve().parent
EX = HERE.parent
BASE = EX / '344-dev10-full-retest'
sys.path.insert(0, str(BASE))
import run_cohort as cli
from run_cohort import atomic, baseline, canonical, digest, read, write


def run(work, workers, selected):
    lock = read(HERE/'manifest.json')
    assert cli.implementation() == lock['implementation_sha256']
    names = selected or lock['profiles']
    if len(set(names)) != len(names) or not set(names).issubset(lock['profiles']):
        raise ValueError('Specify distinct profiles from manifest.json')
    for field in ('cohort', 'source_profiles'):
        assert digest((EX.parent/lock[field]).read_bytes()) == lock[field+'_sha256']
    assert digest((BASE/'artifacts.json').read_bytes()) == lock['baseline_artifacts_sha256']
    assert digest((BASE/'requests.json').read_bytes()) == read(BASE/'artifacts.json')['requests.json']
    table = {f'{job}--{n}': p for (job, n), p in cli.profile_table().items()}
    cache = work/'cache'
    cli.receipts(cache)
    packets = read(BASE/'requests.json')
    for p in (BASE/'receipts').glob('*/*.json'):
        body = packets[p.stem]
        packet = read(p)
        assert packet['request'] == body and digest(canonical(body)) == p.parent.name
        assert packet['wire_sha256'] == p.stem == digest(cli.request_bytes('decider', body))
        dest = cache/p.parent.name/p.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dest)

    def one(name):
        path = work/'profiles'/(name+'.json.gz')
        if path.exists():
            result = read(path)
        else:
            with TemporaryDirectory() as temp:
                result, missing = cli.compile_profile(name, table[name], cache, Path(temp))
            assert not missing, name
            atomic(path, gzip.compress(canonical(result), mtime=0))
        baseline.validate_profile(result, table[name], lock)
        assert all(q['choice'] in ('yes','no') and q['status']=='cache' for q in result['semantic_requests'])
        return name, len(result['items'])

    with ThreadPoolExecutor(workers) as pool:
        jobs = [pool.submit(one, n) for n in names]
        for count, job in enumerate(as_completed(jobs), 1):
            print(count, len(jobs), *job.result(), flush=True)
            write(work/'checkpoint.json', dict(stage='scanning', done=count, total=len(jobs)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('work', type=Path)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--profile', action='append', help='Limit the run to a registered profile')
    args = parser.parse_args()
    run(args.work.resolve(), args.workers, args.profile)
