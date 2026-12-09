"""Freeze or verify one historical-context replay; the selected sample is known."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARENT = HERE.parent / "87-output-budget-replay"
KEY = "c62863035724a8dc1d97"
CASE = "dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report"
SNAPSHOT = "description/assets/storage-snapshots/block-40067322-r1.json"
REGISTRY = HERE / "registry-245.json.gz"
sys.path.insert(0, str(HERE.parent / "_shared"))
from src.detection.curated import CuratedRegistry
from src.detection.delegate_context import attach_delegate_context


def sha(raw):
    return sha256(raw).hexdigest()


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def assemble():
    registry_bytes = gzip.decompress(REGISTRY.read_bytes())
    data = json.loads(registry_bytes)
    assert data["registry_version"] == 245
    registry = CuratedRegistry(REGISTRY, data, data["cases"])
    case = registry.get_case(CASE)
    parent = json.loads((PARENT / "manifest.json").read_bytes())
    old = (PARENT / "inputs.json").read_bytes()
    prompt = (PARENT / "prompt.txt").read_bytes()
    assert sha(old) == parent["tasks_sha256"] and sha(prompt) == parent["prompt_sha256"]
    old_task = json.loads(old)[KEY]
    task = attach_delegate_context(registry, CASE, old_task, root=ROOT,
                                   snapshot_path=SNAPSHOT, from_instance="pool")
    context, = task["delegate_context"]
    assert "已附" in context["implementation_scope"] and task["documents"][0] == old_task["documents"][0]
    inputs = encode({KEY: task})
    selected_assets = {r["path"]: r["sha256"] for r in case["assets"] if r["path"].endswith((SNAPSHOT, "/instance-bindings.json"))}
    manifest = {k: parent[k] for k in ("model", "effort", "max_output_tokens", "tools")}
    manifest.update(experiment=201, parent=87, registry_version=245, registry_sha256=sha(registry_bytes),
                    source_files={r["path"]:r["sha256"] for r in case["source_files"]}, assets=selected_assets,
                    selection={"case_id": CASE, "known_task": KEY, "from_instance": "pool", "snapshot": SNAPSHOT},
                    parent_inputs_sha256=sha(old), tasks_sha256=sha(inputs), prompt_sha256=sha(prompt),
                    question="Does archived block-end configuration and verified code resolve the original public-substep finding?",
                    budget="one tool-free response, no semantic retry; 600 additional source lines maximum",
                    scoring="Confirmed at the original entry with a concrete library-backed effect lacking the parent workflow constraint.")
    return {"inputs.json":inputs, "manifest.json":encode(manifest), "prompt.txt":prompt}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "verify", "run"])
    parser.add_argument("--retry-before-turn", action="store_true")
    args = parser.parse_args()
    if args.action == "prepare" and not REGISTRY.exists():
        REGISTRY.write_bytes(gzip.compress((ROOT/"datasets/manifest.json").read_bytes(), mtime=0))
    for name, expected in assemble().items():
        path = HERE/name
        if args.action == "prepare" and not path.exists():
            path.write_bytes(expected)
        if path.read_bytes() != expected:
            raise ValueError(f"Frozen replay differs: {name}")
    if args.action == "run":
        sys.path.insert(0, str(HERE.parent/"82-external-identity-taint"))
        import run
        run.HERE = HERE
        sys.argv[1:] = ["--retry-before-turn"] if args.retry_before_turn else []
        run.main()
