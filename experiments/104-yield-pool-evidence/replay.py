"""Freeze or verify a paired, single-entry retrospective evidence comparison."""
import argparse
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "86-full-detector-e2e"
SNAPSHOT = HERE.parent / "100-carrot-blinded-evidence/observation-replay/registry-216.json.gz"
KEY = "d786e044647a8ae926a3"
ARMS = ("binding", "binding-and-source")
COMMENTS = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def build():
    registry = gzip.decompress(SNAPSHOT.read_bytes())
    assert sha(registry) == "a20e6be421c8f7da5e73f9bb4d90b37c038166cdaedd0e4f50bdd7760ed4cf23"
    case, = [c for c in json.loads(registry)["cases"] if c["case_id"] == "yield-m7"]
    folder = ROOT / case["directory"]
    fixture_file = folder / "description/assets/audit-fixtures/pool-address-r1.json"
    fixture_data = fixture_file.read_bytes()
    fixture = json.loads(fixture_data)
    assert fixture["kind"] == "synthetic_audit_fixture" and fixture["case_id"] == case["case_id"]
    src = (folder / fixture["source_unit"]).read_bytes()
    registered, = case["source_files"]
    assert sha(src) == registered["sha256"] == fixture["source_sha256"]
    old = json.loads((BASE / "manifest.json").read_bytes())
    original = (BASE / "inputs.json").read_bytes()
    prompt = (BASE / "prompt.txt").read_bytes()
    assert sha(original) == old["tasks_sha256"] and sha(prompt) == old["prompt_sha256"]
    task = json.loads(original)[KEY]
    doc, = task["documents"]
    assert doc["file"] == sha(src)[:10]
    instances = fixture["instances"]
    lookup = fixture["lookup"]
    assert instances["router"]["immutables"]["factory"] == instances["factory"]["address"] == lookup["receiver"]
    assert lookup["returns"] == instances["pool"]["address"]
    task["audit_fixture"] = {"scope": "synthetic local address resolution for this asset pair only",
                             "file": doc["file"], "instances": instances, "lookup": lookup}
    tasks = {arm: copy.deepcopy(task) for arm in ARMS}
    extended = tasks["binding-and-source"]["documents"][0]
    lines = COMMENTS.sub(lambda m: re.sub(r"[^\n]", " ", m[0]) if m[0].startswith("/") else m[0],
                         src.decode()).splitlines()
    keep = {int(line.split(" ", 1)[0]) for line in doc["lines"]}
    assert doc["lines"] == [f"{i} {lines[i-1].strip()}" for i in sorted(keep)]
    definitions = {}
    for contract in ("ERC20", "ERC20Permit", "Ownable", "Pool", "PoolFactory"):
        header = re.compile(rf"^(?:abstract )?contract {contract}\b")
        start, = [i for i, line in enumerate(lines, 1) if header.match(line)]
        end = next(i for i in range(start+1, len(lines)+1) if lines[i-1].rstrip() == "}")
        definitions[contract] = [start, end]
        keep.update(range(start, end+1))
    # The outer contract's immutable field and its constructor assignment.
    keep.update(range(5944, 5955))
    assert all(not any(r["start_line"] <= i <= r["end_line"] for i in keep)
               for r in registered["target_scope"]["dependency_only_sections"])
    extended["lines"] = [f"{i} {lines[i-1].strip()}" for i in sorted(keep) if lines[i-1].strip()]
    files = {}
    manifest = {"experiment": 104, "case": case["case_id"], "source_files": case["source_files"],
                "registry_version": 216, "registry_sha256": sha(registry),
                "registry_snapshot": str(SNAPSHOT.relative_to(ROOT)),
                "selection": "One previously evaluated archive entry, manually selected, paired evidence diagnostic.",
                "original_task": KEY, "parent_inputs_sha256": sha(original),
                "original_receipt_sha256": sha((BASE / "receipts" / (KEY+".json")).read_bytes()),
                "fixture": str(fixture_file.relative_to(ROOT)), "fixture_sha256": sha(fixture_data),
                "source_ranges_in_second_arm": {**definitions, "PoolRouter header and constructor": [5944, 5954]},
                "budget": "Two independent calls, one per arm, single worker, no tools or semantic retries.",
                "evaluation_only": {"target": "AC-ROUTER-ALLOWANCE-01",
                                    "strict": "confirmed on the selected entry with the registered LP asset, authority mismatch, and scope consistent with conditional balance/allowance. Separate other effects."},
                "arms": {}}
    for arm in ARMS:
        data = encode({KEY: tasks[arm]})
        settings = {k: old[k] for k in ("model", "effort", "max_output_tokens", "prompt_sha256")}
        settings.update(tasks_sha256=sha(data))
        manifest["arms"][arm] = {**settings, "source_line_count": len(tasks[arm]["documents"][0]["lines"])}
        files.update({f"{arm}/inputs.json": data, f"{arm}/prompt.txt": prompt,
                      f"{arm}/manifest.json": encode(settings)})
    files["manifest.json"] = encode(manifest)
    return files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "verify", "run"))
    parser.add_argument("--retry-before-turn", action="store_true")
    args = parser.parse_args()
    for name, data in build().items():
        path = HERE / name
        if args.action == "prepare" and not path.exists():
            path.parent.mkdir(exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
        if path.read_bytes() != data:
            raise ValueError(f"Frozen artifact differs: {name}")
    if args.action == "run":
        sys.path.insert(0, str(HERE.parent / "82-external-identity-taint"))
        import run
        os.environ["OPENAI_API_KEY"] = run.api_key()
        sys.argv[1:] = ["--retry-before-turn"] if args.retry_before_turn else []
        for arm in ARMS:
            run.HERE = HERE / arm
            run.main()


if __name__ == "__main__":
    main()
