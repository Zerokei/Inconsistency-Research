"""Replay only the sealed 108 cohort with the revised verdict instructions."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "108-forward-recall-retest"


def check_inputs():
    cfg = json.loads((HERE / "manifest.json").read_bytes())
    for path, field in (
        (BASE / "manifest.json", "source_manifest_sha256"),
        (BASE / "entry-precision-r219.md", "baseline_review_sha256"),
        (BASE / "inputs.json", "tasks_sha256"),
        (HERE / "inputs.json", "tasks_sha256"),
        (HERE / "prompt.txt", "prompt_sha256"),
    ):
        if hashlib.sha256(path.read_bytes()).hexdigest() != cfg[field]:
            raise ValueError(f"Frozen file differs: {path}")
    snapshot = gzip.decompress((HERE / cfg["source_registry"]).read_bytes())
    assert hashlib.sha256(snapshot).hexdigest() == cfg["registry_sha256"]
    old = json.loads((BASE / "manifest.json").read_bytes())
    for field in ("model", "effort", "max_output_tokens", "max_turns", "workers"):
        assert cfg[field] == old[field]
    assert (HERE / "prompt.txt").read_bytes().startswith((BASE / "prompt.txt").read_bytes())
    assert len(json.loads((HERE / "inputs.json").read_bytes())) == cfg["max_turns"]
    return cfg


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["check", "run"])
    parser.add_argument("--retry-before-turn", action="store_true")
    args = parser.parse_args()
    cfg = check_inputs()
    if args.action == "run":
        sys.path.insert(0, str(HERE.parent / "82-external-identity-taint"))
        import run

        os.environ["OPENAI_API_KEY"] = run.api_key()
        run.HERE = HERE
        sys.argv[1:] = ["--workers", str(cfg["workers"])]
        if args.retry_before_turn:
            sys.argv.append("--retry-before-turn")
        run.main()
