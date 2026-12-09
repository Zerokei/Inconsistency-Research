"""Verify frozen 324–326 against an isolated reconstruction of the preceding Scanner."""
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLD=HERE/"original"

def link_others(source,target,names):
    for p in source.iterdir():
        if p.name not in names and not p.name.startswith("."):
            (target/p.name).symlink_to(p,target_is_directory=p.is_dir())

if __name__=="__main__":
    with TemporaryDirectory() as tmp:
        dest=Path(tmp)
        for part in ("experiments","Scanner"):
            (dest/part).mkdir()
        link_others(ROOT,dest,{"experiments","Scanner"})
        samples={"324-scanner-authorization-graph":"score.py","325-direct-root-baseline":"baseline.py",
                 "326-account-clear-probe":"run.py"}
        link_others(ROOT/"experiments",dest/"experiments",samples)
        for exp in samples:
            shutil.copytree(ROOT/"experiments"/exp,dest/"experiments"/exp,ignore=shutil.ignore_patterns("__pycache__"))
        scanner=dest/"Scanner"
        link_others(ROOT/"Scanner",scanner,{"scanner","pyproject.toml","uv.lock"})
        shutil.copytree(ROOT/"Scanner/scanner",scanner/"scanner",ignore=shutil.ignore_patterns("__pycache__","redeemable.py","redeemable.cjs"))
        for name in ("engine.cjs","authorization/frontend.cjs","authorization/extract.py","authorization/pipeline.py"):
            shutil.copyfile(OLD/Path(name).name,scanner/"scanner"/name)
        for name in ("pyproject.toml","uv.lock"):
            shutil.copyfile(OLD/name,scanner/name)
        for exp,script in samples.items():
            subprocess.run([sys.executable,"-B",str(dest/"experiments"/exp/script)],cwd=dest,check=True)
