"""Verify the 335 archive with the exact Scanner sources selected by its manifest."""
from pathlib import Path
import os
import shutil
import sys
import subprocess
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
ADDED={'calldata.cjs','reference.cjs','registered_roles.py','record_delivery.py'}
with TemporaryDirectory() as scratch:
    root=Path(scratch)
    scanner=root/'Scanner'
    scanner.mkdir()
    original=HERE/'original'
    for p in (ROOT/'Scanner').iterdir():
        if p.name in ('pyproject.toml','uv.lock'):
            shutil.copyfile(original/p.name,scanner/p.name)
        elif p.name=='scanner':
            shutil.copytree(p,scanner/'scanner',ignore=shutil.ignore_patterns('__pycache__',*ADDED))
        else:
            (scanner/p.name).symlink_to(p)
    for p in original.iterdir():
        if p.suffix in ('.py','.cjs'):
            shutil.copyfile(p,scanner/'scanner/authorization'/p.name)
    for folder in ('datasets','misc'):
        (root/folder).symlink_to(ROOT/folder)
    ex=root/'experiments'
    ex.mkdir()
    for p in (ROOT/'experiments').iterdir():
        if p.name.startswith('335-'):
            shutil.copytree(p,ex/p.name,ignore=shutil.ignore_patterns('__pycache__'))
        else:
            (ex/p.name).symlink_to(p)
    subprocess.run([sys.executable,'-B',str(next(ex.glob('335-*'))/'verify.py')],cwd=root,
                   env={**os.environ,'PYTHONPATH':str(scanner)},check=True)
