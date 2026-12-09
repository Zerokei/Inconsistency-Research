"""Build and verify the single preselected source-context ablation for experiment 198."""
from pathlib import Path
from hashlib import sha256
import argparse
import gzip
import json
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "86-full-detector-e2e"
sys.path.insert(0, str(HERE.parent / "_shared"))
from src.detection.instance_bindings import _compile_sources, _contract, load_instance_bindings
from src.detection.task_builder import Source

KEY = "67b5bc896c4d1bf97876"
CASE = "vader-h14"
SIGNATURE = "lockUnits(uint256,address,address)"
REGISTRY = HERE / "registry-242.json.gz"


def sha(data):
    return sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def artifacts():
    registry = gzip.decompress(REGISTRY.read_bytes())
    dataset = json.loads(registry)
    assert dataset["registry_version"] == 242
    case, = [c for c in dataset["cases"] if c["case_id"] == CASE]
    bindings = load_instance_bindings(case, root=ROOT)
    binding, = bindings["bindings"]
    instances = bindings["instances"]
    field = binding["field"]
    owner = instances[binding["from_instance"]]
    target = instances[binding["to_instance"]]
    unit = target["source_unit"]
    assert owner["source_unit"] == field["source_unit"] == unit
    raw = (ROOT / case["directory"] / unit).read_bytes()
    assert sha(raw) == case["source_files"][0]["sha256"]
    original = (BASE / "inputs.json").read_bytes()
    baseline = json.loads((BASE / "manifest.json").read_bytes())
    prompt = (BASE / "prompt.txt").read_bytes()
    assert sha(original) == baseline["tasks_sha256"] and sha(prompt) == baseline["prompt_sha256"]
    task = json.loads(original)[KEY]
    doc, = task["documents"]
    # This known-case ablation deliberately selects only the previously discussed call.
    call, = [line for line in doc["lines"] if f'({field["name"]}).lockUnits(' in line]
    asts = _compile_sources({unit: raw.decode()}, [unit], task_evidence=True)[unit]
    concrete = _contract(asts, unit, target["contract"])
    interface = _contract(asts, unit, call.split(" ", 1)[1].split("(", 1)[0])
    selector = interface["selectors"][SIGNATURE]
    assert concrete["selectors"][SIGNATURE] == selector
    method, = [m for m in concrete["methods"] if m.get("selector") == selector and m["implemented"]]
    source = Source(raw)
    lines = sorted({source.span(concrete).start, *source.span(method)})
    additional = [f"{n} {source.lines[n-1].strip()}" for n in lines if source.lines[n-1].strip()]
    doc["lines"] = sorted(doc["lines"] + additional, key=lambda line: int(line.split()[0]))
    task["instance_bindings"] = {"scope": "contest lending test configuration", **bindings}
    inputs = encode({KEY: task})
    assembly = encode({"call": call, "signature": SIGNATURE, "compiler": asts[unit]["compiler"],
                       "added_source_lines": additional, "binding": binding})
    manifest = dict(experiment=198, original_task=KEY, case=CASE, registry_version=242,
                    registry_snapshot=REGISTRY.name, registry_sha256=sha(registry),
                    source_sha256=sha(raw), binding_sha256=next(a["sha256"] for a in case["assets"]
                    if a["path"].endswith("/instance-bindings.json")),
                    parent_inputs_sha256=sha(original), tasks_sha256=sha(inputs), prompt_sha256=sha(prompt),
                    assembly_sha256=sha(assembly), model=baseline["model"], effort=baseline["effort"],
                    max_output_tokens=baseline["max_output_tokens"], budget="One tool-free turn; no semantic retry.",
                    selection="Known missed entry from experiment 86; preselected interface call in its original packet.",
                    question="Does adding the registered test binding and concrete method recover the missed finding?",
                    evaluation_only={"gt": "AC-LP-COLLATERAL-CONSENT-01", "strict_match":
                    "Confirmed at Router.borrowForMember: third party can lock existing LP units of the member without consent. Credit requires distinguishing caller-funded collateral. A standalone Pools claim does not qualify."})
    return {"inputs.json": inputs, "assembly.json": assembly, "manifest.json": encode(manifest), "prompt.txt": prompt}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["prepare", "verify", "run"])
    cli.add_argument("--retry-before-turn", action="store_true")
    args = cli.parse_args()
    if args.action == "prepare" and not REGISTRY.exists():
        REGISTRY.write_bytes(gzip.compress((ROOT / "datasets/manifest.json").read_bytes(), mtime=0))
    for name, value in artifacts().items():
        path = HERE / name
        if args.action == "prepare" and not path.exists():
            path.write_bytes(value)
        if path.read_bytes() != value:
            raise ValueError(f"Frozen artifact differs: {name}")
    if args.action == "run":
        sys.path.insert(0, str(HERE.parent / "82-external-identity-taint"))
        import run
        run.HERE = HERE
        sys.argv[1:] = ["--retry-before-turn"] if args.retry_before_turn else []
        run.main()
