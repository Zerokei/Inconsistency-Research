"""Verify the frozen 327 and 328 runs against their original Scanner implementation."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TARGETS = {"327-redeemable-account-use", "328-instance-evidence-ablation"}


def link_others(source, dest, skip):
    for item in source.iterdir():
        if item.name not in skip and not item.name.startswith("."):
            (dest / item.name).symlink_to(item, target_is_directory=item.is_dir())


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        root = Path(temp)
        scanner, ex = root / "Scanner", root / "experiments"
        scanner.mkdir()
        ex.mkdir()
        link_others(ROOT,root,{"Scanner","experiments"})
        link_others(ROOT/"experiments",ex,TARGETS)
        for name in TARGETS:
            shutil.copytree(ROOT/"experiments"/name,ex/name,ignore=shutil.ignore_patterns("__pycache__"))
        link_others(ROOT/"Scanner",scanner,{"scanner","pyproject.toml","uv.lock"})
        shutil.copytree(ROOT/"Scanner/scanner",scanner/"scanner",ignore=shutil.ignore_patterns("__pycache__","boolean_returns.py"))
        for name in ("pyproject.toml","uv.lock","scanner/authorization/frontend.cjs","scanner/authorization/extract.py"):
            shutil.copyfile(HERE/"original"/Path(name).name,scanner/name)
        # The 324 runner resolves its own __file__; copy that module into the
        # historical experiments tree so independent CLI runs use the restored Scanner.
        runner = "324-scanner-authorization-graph"
        (ex/runner).unlink()
        shutil.copytree(ROOT/"experiments"/runner,ex/runner,ignore=shutil.ignore_patterns("__pycache__"))
        for name in sorted(TARGETS):
            subprocess.run([sys.executable,"-B",str(ex/name/"verify.py")],cwd=root,
                           env={**os.environ,"PYTHONPATH":str(scanner)},check=True)
