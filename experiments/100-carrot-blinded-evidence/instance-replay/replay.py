"""Replay one archived task, adding only its registered receiver binding."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile


HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "dataset-replay"
EXP = HERE.parents[1]
ROOT = EXP.parent
sys.path.insert(0, str(EXP / "_shared"))
from src.detection.curated import bound_receiver, load_registry


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def artifacts(registry_bytes):
    original = read(HERE.parent / "manifest.json")
    settings = read(BASE / "manifest.json")
    key = original["original_task"]
    case_id = original["case"]
    with NamedTemporaryFile() as snapshot:
        snapshot.write(registry_bytes)
        snapshot.flush()
        registry = load_registry(snapshot.name)
    assert registry.data["registry_version"] == 214
    case = registry.get_case(case_id)
    case_dir = ROOT / case["directory"]
    bindings = registry.instance_bindings(case_id)
    edge, = bindings["bindings"]
    field = edge["field"]
    origin = bindings["instances"][edge["from_instance"]]
    target = bound_receiver(bindings, edge["from_instance"], field["source_unit"],
                            field["declaring_contract"], field["name"])
    assert target is not None
    view_index = case_dir / "description/assets/source-views.json"
    assert sha(view_index.read_bytes()) == settings["view_index_sha256"]
    view, = [v for v in read(view_index)["views"] if v["source_path"] == target["source_unit"]]
    view_path = view_index.parent / view["path"]
    assert sha(view_path.read_bytes()) == settings["source_view_sha256"] == view["sha256"]
    assert sha((case_dir / target["source_unit"]).read_bytes()) == view["source_sha256"]
    original_inputs = (BASE / "inputs.json").read_bytes()
    prompt = (BASE / "prompt.txt").read_bytes()
    assert sha(original_inputs) == settings["tasks_sha256"] and sha(prompt) == settings["prompt_sha256"]
    tasks = json.loads(original_inputs)
    assert list(tasks) == [key]
    task = tasks[key]
    upstream, downstream = task["documents"]
    assert upstream["file"] == sha((case_dir / origin["source_unit"]).read_bytes())[:10]
    assert origin["source_unit"] == field["source_unit"]
    assert downstream["lines"] == [f"{i} {s.strip()}" for i, s in enumerate(view_path.read_text().splitlines(), 1) if s.strip()]
    task["snapshot_instance_bindings"] = [{
        "from": {"document": upstream["file"], "contract": origin["contract"]},
        "field": {"declaring_contract": field["declaring_contract"], "name": field["name"]},
        "to": {"document": downstream["file"], "contract": view["aliases"][target["contract"]]},
    }]
    inputs = encode(tasks)
    manifest = {k: settings[k] for k in ("model", "effort", "max_output_tokens", "prompt_sha256")}
    manifest.update(
        case=case_id, original_task=key, registry_version=214, registry_sha256=sha(registry_bytes),
        source_files={s["path"]: s["sha256"] for s in case["source_files"]},
        binding_sha256=sha((case_dir / "description/assets/instance-bindings.json").read_bytes()),
        view_index_sha256=settings["view_index_sha256"], source_view_sha256=view["sha256"],
        original_inputs_sha256=settings["tasks_sha256"], tasks_sha256=sha(inputs),
        selection="036 的归档漏报，一条已知入口，沿用实验 100 的下游局部重建视图",
        question="给相同证据包补上实例绑定后，Taint 能否区分已知目标和未知权限？",
        scoring="沿用原 GT V-1 的根因与 confirmed 门槛，unresolved 单列。",
        max_turns=1, max_identical_before_turn_retries=1,
    )
    return {"inputs.json": inputs, "prompt.txt": prompt, "manifest.json": encode(manifest)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "verify", "run"))
    parser.add_argument("--retry-before-turn", action="store_true")
    args = parser.parse_args()
    snapshot = HERE / "registry-214.json.gz"
    if args.action == "prepare" and not snapshot.exists():
        data = (ROOT / "datasets/manifest.json").read_bytes()
        assert json.loads(data)["registry_version"] == 214
        snapshot.write_bytes(gzip.compress(data, mtime=0))
    for name, data in artifacts(gzip.decompress(snapshot.read_bytes())).items():
        path = HERE / name
        if args.action == "prepare" and not path.exists():
            path.write_bytes(data)
        if path.read_bytes() != data:
            raise ValueError(f"frozen file differs: {name}")
    if args.action == "run":
        sys.path.insert(0, str(EXP / "82-external-identity-taint"))
        import run
        os.environ["OPENAI_API_KEY"] = run.api_key()
        run.HERE = HERE
        sys.argv[1:] = ["--retry-before-turn"] if args.retry_before_turn else []
        run.main()


if __name__ == "__main__":
    main()
