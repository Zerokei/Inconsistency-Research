"""Rebuild the target profiles and compare source, compiler, AST and bytecode identities."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
BUILD = HERE.parent / '313-role-graph-project-solve'
sys.path.insert(0, str(BUILD))
import run as build
from corpus import read


def verify(out):
    targets = read(BUILD/'evaluation/roots.json')
    jobs = sorted({j for r in targets.values() if r['fit']=='direct' for j in r['scenarios']})
    profiles = read(BUILD/'inputs.json.gz')
    items = [(job, p) for job in jobs for p in profiles[job]['profiles']]
    def check(item):
        job, profile = item
        number = profile['number']
        new = build.one_compile(job, profile, '')
        old = read(build.stage_path(job, number, 'compile'))
        for field in ('compiler','compiler_sha256','config_sha256','groups','uncompiled','codegen_errors'):
            assert old[field] == new[field], (job, number, field)
        return (f'{job}--{number}', dict(groups=len(new['groups']),uncompiled=new['uncompiled'],
                objects=sum(bool(o['object_length']) for g in new['groups'] for o in g['objects'])))
    with TemporaryDirectory() as scratch:
        build.CACHE = Path(scratch)
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = dict(pool.map(check, items))
    out.write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
    print(len(results), 'target profiles')


if __name__=='__main__':
    verify(Path(sys.argv[1]))
