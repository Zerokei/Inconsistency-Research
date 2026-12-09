"""Verify a frozen 329–333 experiment with its original default Scanner selection."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
ORIGINAL=HERE/'original'
ADDED={'asset_choice.py','wire.cjs','scalar_claim.py','claim_arithmetic.py','claim_graph.py','returns.cjs',
       'deltas.cjs','extent.cjs','immutable.py','provenance.cjs','reserves.py','reserve_graph.py','semantic_facts.py'}


def excluded(folder,names):
    return {'__pycache__'} | (ADDED.intersection(names) if Path(folder).name=='authorization' else set())


def restored(temp, number):
    scanner=temp/'Scanner'
    ex=temp/'experiments'
    scanner.mkdir()
    ex.mkdir()
    for directory in ('datasets','misc'):
        (temp/directory).symlink_to(ROOT/directory)
    for p in (ROOT/'experiments').iterdir():
        if p.name.split('-')[0] in ('324','329','330','331','332','333'):
            shutil.copytree(p,ex/p.name,ignore=shutil.ignore_patterns('__pycache__'))
        else:
            (ex/p.name).symlink_to(p)
    for p in (ROOT/'Scanner').iterdir():
        if p.name in ('pyproject.toml','uv.lock'):
            shutil.copyfile(ORIGINAL/p.name,scanner/p.name)
        elif p.name=='scanner':
            shutil.copytree(p,scanner/'scanner',ignore=excluded)
        else:
            (scanner/p.name).symlink_to(p)
    for rel in ('scanner/compiler.cjs','scanner/engine.cjs','scanner/authorization/frontend.cjs','scanner/authorization/pipeline.py'):
        shutil.copyfile(ORIGINAL/Path(rel).name,scanner/rel)
    verifier=next(ex.glob(f'{number}-*'))/'verify.py'
    subprocess.run([sys.executable,'-B',str(verifier)],cwd=temp,env={**os.environ,'PYTHONPATH':str(scanner)},check=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('experiment',type=int,choices=range(329,334))
    with TemporaryDirectory() as t:
        restored(Path(t),p.parse_args().experiment)
