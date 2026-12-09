"""Verify the four archived scores with their exact pinned evaluation references."""
import argparse
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys

from frozen import read


EXPERIMENTS = {
    "234": ("234-economic-taint-regression/evaluate.py", True),
    "238": ("238-economic-taint-budget-replay/replay.py", False),
    "248": ("248-economic-credit-corpus/score.py", False),
    "251": ("251-order-corpus/score.py", True),
}


def pinned_references(repo):
    archived = read(repo / "experiments/234-economic-taint-regression/adjudications.json")
    overlay = {}
    for record in archived.values():
        reference = record["reference"]
        path = repo / reference
        pin = record["reference_sha256"]
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == pin:
            continue
        raw = subprocess.check_output(["git", "show", "HEAD:" + reference], cwd=repo)
        assert hashlib.sha256(raw).hexdigest() == pin, reference
        overlay[path] = raw
    return overlay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("research_repository", type=Path)
    parser.add_argument("--experiment", choices=EXPERIMENTS)
    args = parser.parse_args()
    repo = args.research_repository.resolve()
    if not args.experiment:
        for key in EXPERIMENTS:
            subprocess.run([sys.executable, __file__, str(repo), "--experiment", key], check=True)
        return
    relative, needs_overlay = EXPERIMENTS[args.experiment]
    script = repo / "experiments" / relative
    overlay = pinned_references(repo) if needs_overlay else {}
    print(f"Experiment {args.experiment}: verify with {len(overlay)} pinned evaluation references from Git", flush=True)
    # Only the archived scorer reads this overlay. Source files and the working tree are untouched.
    read_bytes = Path.read_bytes

    def reference_bytes(path):
        exact = overlay.get(path.absolute())
        return exact if exact is not None else read_bytes(path)

    Path.read_bytes = reference_bytes
    try:
        sys.path.insert(0, str(script.parent))
        sys.argv = [str(script), "verify"]
        runpy.run_path(str(script), run_name="__main__")
    finally:
        Path.read_bytes = read_bytes


if __name__ == "__main__":
    main()
