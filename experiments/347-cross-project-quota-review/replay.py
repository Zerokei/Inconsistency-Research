"""Complete the non-Maia dev11 runs, reusing the sealed dev11 panel where available."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import gzip
import shutil
from inventory import BASE, DEV, HERE, digest, panel, read, write
import run_cohort as cli


def execute(work, workers):
    lock=read(HERE/'manifest.json')
    assert cli.implementation()==lock['implementation_sha256']
    table={f'{job}--{n}': p for (job,n),p in cli.profile_table().items()}
    cache=work/'cache'
    cli.receipts(cache)
    bodies=read(BASE/'requests.json')
    for p in (BASE/'receipts').glob('*/*.json'):
        packet=read(p)
        body=bodies[p.stem]
        assert packet['request']==body and cli.digest(cli.canonical(body))==p.parent.name
        assert packet['wire_sha256']==p.stem==cli.digest(cli.request_bytes('decider',body))
        dest=cache/p.parent.name/p.name
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,dest)
    def scan(name):
        with TemporaryDirectory() as tmp:
            run,missing=cli.compile_profile(name,table[name],cache,Path(tmp))
        cli.baseline.validate_profile(run,table[name],lock)
        assert not missing and all(q['status']=='cache' and q['choice'] in ('yes','no') for q in run['semantic_requests'])
        cli.atomic(work/'profiles'/(name+'.json.gz'),gzip.compress(cli.canonical(run),mtime=0))
        return name
    with ThreadPoolExecutor(workers) as pool:
        jobs=[pool.submit(scan,n) for n in lock['compile']]
        for i,future in enumerate(as_completed(jobs),1):
            print(i,len(jobs),future.result(),flush=True)
    runs={n:read(work/'profiles'/(n+'.json.gz')) for n in lock['compile']}
    cli.atomic(HERE/'additional-runs.json.gz',gzip.compress(cli.canonical(runs),mtime=0))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('work',type=Path)
    parser.add_argument('--workers',default=5,type=int)
    args=parser.parse_args()
    execute(args.work.resolve(),args.workers)
