"""Freeze entry-level packets and a separate evaluation key for archived experiment 77."""
import gzip
import hashlib
import importlib.util
import json
import re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
PREV = EXP / "79-decider-path-census"
REVIEW = EXP / "77-external-contract-identity"


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(name, data):
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
    target = HERE / name
    if target.exists() and target.read_bytes() != raw:
        raise ValueError(f"frozen artifact differs: {name}")
    if not target.exists():
        target.write_bytes(raw)
    return sha(raw)


def main():
    manifest = read(PREV / "manifest.json")
    inputs = PREV / "requests.json"
    assert sha(inputs.read_bytes()) == manifest["requests_sha256"]
    snapshot = EXP / "71-forwarding-census/v4/registry-204.json.gz"
    registry = gzip.decompress(snapshot.read_bytes())
    assert sha(registry) == manifest["registry_sha256"]
    registered = {s["sha256"] for case in json.loads(registry)["cases"] for s in case["source_files"]}
    packets = read(inputs)
    groups = defaultdict(list)
    for item in manifest["items"]:
        assert item["source"] in registered
        groups[item["id"]].append(item)
    score_spec = importlib.util.spec_from_file_location("frozen79", PREV / "score.py")
    scorer = importlib.util.module_from_spec(score_spec)
    score_spec.loader.exec_module(scorer)
    gt = scorer.ground_truth(manifest["items"])
    request_entry = {i["request"]: i["id"] for i in manifest["items"]}
    labels = defaultdict(list)
    for mechanism, alternatives in gt.items():
        for alternative in alternatives:
            matched = {request_entry[key] for part in alternative for key in part}
            assert len(matched) == 1
            labels[matched.pop()].append(mechanism)
    old = [e for e in read(REVIEW / "results.json")["entries"] if e["links"]]
    rows = [line.split("|") for line in (REVIEW / "candidate-cause-review.md").read_text().splitlines()
            if re.match(r"^\| \d+ \|", line)]
    noise = {}
    for entry, row in zip(old, rows, strict=True):
        assert entry["name"] in row[3] and entry["project"] == row[2].strip()
        reason = row[4].strip()
        if not reason.startswith(("已有 GT", "待核")):
            noise[entry["id"]] = reason
    assert len(gt) == 8 and len(noise) == 57 and not labels.keys() & noise.keys()
    selected = sorted(labels.keys() | noise.keys())
    tasks = {}
    key = {}
    for entry_id in selected:
        entries = groups[entry_id]
        excerpts = {}
        observations = []
        for item in entries:
            state = packets[item["request"]]["state"]
            assert state["entry"] == item["name"] and item["source"] == entries[0]["source"]
            for block in state["source_lines"]:
                for line in block.splitlines():
                    n, body = line.split(" ", 1)
                    index = int(n)
                    assert index not in excerpts or excerpts[index] == body
                    excerpts[index] = body
            observations.append(state["observation"])
        tasks[entry_id] = {"entry": entries[0]["name"], "observations": observations,
                           "source_lines": [f"{n} {excerpts[n]}" for n in sorted(excerpts)]}
        key[entry_id] = {"project": entries[0]["project"], "entry": entries[0]["name"],
                         "source_sha256": entries[0]["source"], "line": entries[0]["line"],
                         "mechanisms": labels.get(entry_id, []), "control_reason": noise.get(entry_id)}
    assert len(groups) == 126 and len(selected) == 66
    save("manifest.json", {
        "question": "Taint confirmation and false alerts on archived external-identity candidates",
        "registry_version": 204, "registry_snapshot": str(snapshot.relative_to(EXP)),
        "registry_sha256": sha(registry), "parent_requests_sha256": manifest["requests_sha256"],
        "selection": "All scored GT entries and previously adjudicated noise entries, without Decider routing",
        "tasks_sha256": save("inputs.json", tasks), "evaluation_sha256": save("evaluation.json", key),
        "prompt_sha256": sha((HERE / "prompt.txt").read_bytes()), "model": "gpt-6-luna",
        "effort": "high", "max_turns": len(tasks), "max_output_tokens": 5000, "tools": [],
        "scoring": "REPORT.md", "prompt_version": 1,
    })


if __name__ == "__main__":
    main()
