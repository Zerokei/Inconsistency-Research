"""Rebuild the E1 target revision from pinned evidence, without inference."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def compute():
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    inputs = {}
    for name, digest in manifest["inputs"].items():
        path = HERE.parent / name
        raw = path.read_bytes()
        assert sha256(raw).hexdigest() == digest, name
        if name.endswith(".gz"):
            raw = gzip.decompress(raw)
            assert sha256(raw).hexdigest() == manifest["registry_sha256"]
        inputs[name] = json.loads(raw)

    release = inputs["238-economic-taint-budget-replay/v1/release.json"]
    replay = inputs["238-economic-taint-budget-replay/results.json"]
    family = manifest["column"]
    targets = dict(release["families"][family]["target_findings"])
    entries = inputs["234-economic-taint-regression/results.json"]["primary"]
    labels = Counter()
    hits = set()
    for entry in entries:
        if entry["family"] == family:
            label = replay["judgments"].get(entry["task"], entry)["classification"]
            if label:
                labels[label] += 1
            if label == "TP":
                hits.add(str(entry["gt"]))
    assert hits == set(targets) == set(map(str, replay["projection"][family]["hits"]))
    assert set(labels) == {"TP"}

    parent = "277-bean-tool-comparison/"
    case_score = inputs[parent + "results.json"]
    assert (case_score["case"], case_score["finding"]) == (manifest["case"], manifest["finding"])
    registry = inputs[parent + "registry.json.gz"]
    assert case_score["registry_version"] == registry["registry_version"] == manifest["registry_version"]
    case, = (c for c in registry["cases"] if c["case_id"] == manifest["case"])
    assert case["status"] == "classified" and case["source_files"][0]["sha256"] == manifest["source_sha256"]
    arm, = (a for a in case_score["arms"] if a.get("detector") == manifest["detector"])
    assert case_score["detector_target"] is None and arm["family_result"] == "Other_TP" and arm["root_hit"]
    request = parent + "scanner/e1-request.json"
    receipt = inputs[parent + "scanner/receipts/" + manifest["inputs"][request] + "-taint.json"]
    assert receipt["request_sha256"] == manifest["inputs"][request]
    response = json.loads(receipt["attempts"][-1]["raw_response"])
    verdict, = (json.loads(c["text"]) for msg in response["output"] if msg["type"] == "message"
                for c in msg["content"] if c["type"] == "output_text")
    assert response["status"] == "completed" and verdict["verdict"] == "confirmed"
    root = f'{manifest["case"]}/{manifest["finding"]}'
    assert all(root not in aliases for aliases in targets.values()) and root not in targets
    targets[root] = [root]
    hits.add(root)
    return dict(registry_version=registry["registry_version"], column=family, root=root,
                target_findings=targets, tp=len(hits), fp=labels["FP"], fn=len(set(targets) - hits),
                target_alarms=labels["TP"] + 1, previous_family_result=arm["family_result"],
                family_result="TP", bean_evidence_lines=verdict["source_lines"],
                reason="Bean.claim 从合约自己的余额付款。签名仅授权一次领取，首次付款后的再次扣款超出这份授权。实验 277 的 E1 终审已指出这一根因。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = compute()
    path = HERE / "results.json"
    if args.write:
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        assert json.loads(path.read_bytes()) == result
    print(f'E1 V1 · registry {result["registry_version"]} · TP {result["tp"]} / FP {result["fp"]} / FN {result["fn"]}')
