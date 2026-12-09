"""Replay single-question controls for the line that defines a value at its use."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXPERIMENT = HERE.parent
PARENT = EXPERIMENT / "argument-options-v3"
sys.path.insert(0, str(EXPERIMENT))
sys.path.insert(0, str(EXPERIMENT / "evidence-options-v4"))
import run as benchmark
from retest import submit
from shadow import gate


def build():
    parent_bytes = (PARENT / "shadow-input.json").read_bytes()
    parent = json.loads(parent_bytes)
    [task] = parent["tasks"]
    if task["family"] not in gate():
        raise ValueError("Unexpected property family")
    source_path = "datasets/test_cases/yield-m7/buggy/JoinFactory.sol"
    source = (benchmark.ROOT / source_path).read_bytes()
    begin = task["start_line"] - 1
    if benchmark.sha(source) != task["scope_sha"] or source.decode().splitlines()[begin:begin + len(task["source"])] != task["source"]:
        raise ValueError("Registered source fragment changed")

    use_line = f"L{task['observed_line'] - begin}"
    # This is a wording test on a previously inspected use site.
    target = {"use_line": use_line, "callee": "PoolAddresses", "position": 2, "variable": "fyToken"}
    template = (HERE / "prompt.txt").read_bytes()
    instruction = template.decode().strip().format(**target)
    parent_hashes = {row["order"]: row["sha256"] for row in parent["requests"]}
    requests = {}
    records = []
    for order, arms in (("forward", ("prior", "definition")), ("reverse", ("definition", "prior"))):
        original = (PARENT / "requests" / f"{order}.json").read_bytes()
        if benchmark.sha(original) != parent_hashes[order] or original != benchmark.serialize(benchmark.make_request(task, order)):
            raise ValueError("Parent request does not match its frozen hash or rendering")
        body = json.loads(original)
        [line_question] = [q for q in body["questions"] if q["name"] == "line"]
        if len(line_question["choices"]) != 12:
            raise ValueError("Expected the original twelve evidence choices")
        for arm in arms:
            question = line_question if arm == "prior" else {**line_question, "instructions": instruction}
            payload = benchmark.serialize({**body, "questions": [question]})
            name = f"{arm}-{order}"
            requests[name] = payload
            records.append({"name": name, "arm": arm, "order": order, "sha256": benchmark.sha(payload)})
    manifest = {
        "experiment": 72, "version": "definition-line-v5", "model": parent["model"],
        "registry_version": parent["registry_version"], "registry_sha256": parent["registry_sha256"],
        "fact_id": task["fact_id"], "source_path": source_path, "source_sha256": task["scope_sha"],
        "parent_sha256": benchmark.sha(parent_bytes), "template_sha256": benchmark.sha(template),
        "target": target, "reference_line": "L12",
        "budget": {"items": 1, "requests": 4, "questions_per_request": 1, "concurrency": 1},
        "requests": records,
    }
    return manifest, requests


def check_files(manifest, requests, freeze):
    folder = HERE / "requests"
    if freeze:
        folder.mkdir(exist_ok=True)
    files = {folder / f"{name}.json": data for name, data in requests.items()}
    files[HERE / "manifest.json"] = benchmark.serialize(manifest)
    for path, data in files.items():
        if freeze and not path.exists():
            with path.open("xb") as handle:
                handle.write(data)
        if path.read_bytes() != data:
            raise ValueError(f"Frozen file differs: {path.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "check", "run"))
    args = parser.parse_args()
    manifest, payloads = build()
    check_files(manifest, payloads, args.mode == "freeze")
    if args.mode == "run":
        submit(payloads, response_dir=HERE / "responses", expected_answers=1)
    else:
        print("Verified four single-question request hashes against the registered source and parent requests.")
