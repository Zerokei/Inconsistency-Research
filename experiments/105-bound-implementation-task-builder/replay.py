"""Run the shared evidence builder on one preselected archived entry."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "86-full-detector-e2e"
SNAPSHOT = HERE.parent / "100-carrot-blinded-evidence/observation-replay/registry-216.json.gz"
KEY = "d786e044647a8ae926a3"
sys.path.insert(0, str(HERE.parent / "_shared"))
from src.detection.task_builder import build_fixture_task


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def artifacts():
    registry = gzip.decompress(SNAPSHOT.read_bytes())
    assert sha(registry) == "a20e6be421c8f7da5e73f9bb4d90b37c038166cdaedd0e4f50bdd7760ed4cf23"
    case, = [c for c in json.loads(registry)["cases"] if c["case_id"] == "yield-m7"]
    fixture = ROOT / case["directory"] / "description/assets/audit-fixtures/pool-address-r1.json"
    fixture_bytes = fixture.read_bytes()
    assert sha(fixture_bytes) == "8aa42ba034ad577dc2325681c189950042f0dafb64bee6b2ee947072021fb1f9"
    source = (BASE / "inputs.json").read_bytes()
    prompt = (BASE / "prompt.txt").read_bytes()
    previous = json.loads((BASE / "manifest.json").read_bytes())
    assert previous["tasks_sha256"] == sha(source) and previous["prompt_sha256"] == sha(prompt)
    original = json.loads(source)[KEY]
    task, assembly = build_fixture_task(original, case=case, root=ROOT, fixture=json.loads(fixture_bytes))
    if assembly["status"] != "resolved":
        raise ValueError(f"Fixture lookup unresolved: {assembly}")
    inputs = encode({KEY: task})
    manifest = {"experiment": 105, "case": case["case_id"], "case_directory": case["directory"],
                "original_task": KEY, "parent_inputs_sha256": sha(source),
                "question": "Can the automated evidence builder recover the archived authorization relation?",
                "selection": "Known audit entry and synthetic fixture; only archive membership and fixture selected.",
                "evaluation_only": {"target_finding": "AC-ROUTER-ALLOWANCE-01",
                                    "strict": "confirmed on the selected entry with the registered LP asset, authority mismatch and conditional balance/allowance."},
                "registry_version": 216, "registry_sha256": sha(registry), "registry_snapshot": str(SNAPSHOT.relative_to(ROOT)),
                "source_files": [{k: s.get(k) for k in ("path","sha256","target_scope")} for s in case["source_files"]],
                "fixture": str(fixture.relative_to(ROOT)), "fixture_sha256": sha(fixture_bytes),
                "model": previous["model"], "effort": previous["effort"], "max_output_tokens": 16000,
                "budget": "One no-tool turn, no semantic retry. Same cap as the completed manual comparator.",
                "prompt_sha256": sha(prompt), "tasks_sha256": sha(inputs), "assembly_sha256": sha(encode(assembly))}
    return {"inputs.json": inputs, "prompt.txt": prompt, "assembly.json": encode(assembly), "manifest.json": encode(manifest)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "verify", "run"))
    args = parser.parse_args()
    for name, data in artifacts().items():
        path = HERE / name
        if args.action == "prepare" and not path.exists():
            with path.open("xb") as f:
                f.write(data)
        if path.read_bytes() != data:
            raise ValueError(f"Frozen artifact differs: {name}")
    if args.action == "run":
        sys.path.insert(0, str(HERE.parent / "82-external-identity-taint"))
        import run
        os.environ["OPENAI_API_KEY"] = run.api_key()
        run.HERE = HERE
        sys.argv[1:] = []
        run.main()


if __name__ == "__main__":
    main()
