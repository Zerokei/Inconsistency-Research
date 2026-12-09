"""Add one registered execution observation to the frozen Carrot audit packet."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "instance-repeat"
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
import storage_snapshots


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()


def artifacts(registry_bytes):
    registry = json.loads(registry_bytes)
    previous = json.loads((BASE / "manifest.json").read_bytes())
    assert registry["registry_version"] == 216
    case = next(c for c in registry["cases"] if c["case_id"] == previous["case"])
    case_dir = ROOT / case["directory"]
    old_registry = json.loads(gzip.decompress((BASE / previous["registry_snapshot"]).read_bytes()))
    old_case = next(c for c in old_registry["cases"] if c["case_id"] == case["case_id"])
    path = case_dir / storage_snapshots.DIRECTORY / "owner-change-observation-r1.json"
    asset, = [a for a in case["assets"] if a["path"] == path.relative_to(ROOT).as_posix()]
    assert {**case, "assets": [a for a in case["assets"] if a != asset]} == old_case
    raw = path.read_bytes()
    assert sha(raw) == asset["sha256"] and len(raw) == asset["bytes"]
    storage_snapshots.validate(raw, case, case_dir=case_dir)
    record = json.loads(raw)

    original_inputs = (BASE / "inputs.json").read_bytes()
    prompt = (BASE / "prompt.txt").read_bytes()
    assert sha(original_inputs) == previous["tasks_sha256"] and sha(prompt) == previous["prompt_sha256"]
    tasks = json.loads(original_inputs)
    key, = tasks
    assert key == previous["original_task"]
    task = tasks[key]
    display_edge, = task["snapshot_instance_bindings"]
    binding_bytes = (case_dir / "description/assets/instance-bindings.json").read_bytes()
    assert sha(binding_bytes) == previous["binding_sha256"]
    bindings = json.loads(binding_bytes)
    edge, = bindings["bindings"]
    relation = record["observation"]
    assert (edge["from_instance"], edge["to_instance"]) == (relation["caller"], relation["callee"])
    for alias, declaration in bindings["instances"].items():
        assert all(record["instances"][alias][k] == v for k, v in declaration.items())
    task["execution_observation"] = {
        **record["at"], "caller": display_edge["from"], "callee": display_edge["to"],
        "operation": relation["operation"], "outcome": relation["outcome"],
    }
    inputs = encode(tasks)
    manifest = {k: previous[k] for k in ("case", "original_task", "model", "effort", "max_output_tokens",
                "prompt_sha256", "source_files", "binding_sha256", "source_view_sha256", "view_index_sha256",
                "max_turns", "max_identical_before_turn_retries")}
    manifest.update(registry_version=216, registry_sha256=sha(registry_bytes), registry_snapshot="registry-216.json.gz",
                    control="../instance-repeat", control_inputs_sha256=sha(original_inputs),
                    tasks_sha256=sha(inputs), execution_observation_asset=asset, storage_slot_reads=0,
                    selection="已知 036 V-1 入口，沿用相同源码和重建视图。含历史执行证据的单例诊断。",
                    scoring="沿用 confirmed 门槛，核对是否解释原始发起者与受信主体的差异、实际效果和作用域；另查是否臆断具体放行分支。")
    return {"inputs.json": inputs, "prompt.txt": prompt, "manifest.json": encode(manifest)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "verify", "run"])
    parser.add_argument("--retry-before-turn", action="store_true")
    args = parser.parse_args()
    snapshot = HERE / "registry-216.json.gz"
    if args.action == "prepare" and not snapshot.exists():
        raw = (ROOT / "datasets/manifest.json").read_bytes()
        assert json.loads(raw)["registry_version"] == 216
        with snapshot.open("xb") as file:
            file.write(gzip.compress(raw, mtime=0))
    for name, data in artifacts(gzip.decompress(snapshot.read_bytes())).items():
        path = HERE / name
        if args.action == "prepare" and not path.exists():
            with path.open("xb") as file:
                file.write(data)
        if path.read_bytes() != data:
            raise ValueError(f"frozen file differs: {name}")
    if args.action == "run":
        sys.path.insert(0, str(ROOT / "experiments/82-external-identity-taint"))
        import run
        os.environ["OPENAI_API_KEY"] = run.api_key()
        run.HERE = HERE
        sys.argv[1:] = ["--retry-before-turn"] if args.retry_before_turn else []
        run.main()


if __name__ == "__main__":
    main()
