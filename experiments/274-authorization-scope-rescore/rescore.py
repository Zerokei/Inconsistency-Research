"""按冻结的定义裁决重新计分。默认只读核验，--write 生成 results.json。"""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "272-e2-gt-rescore"
DIRECTIONS = ("过授", "误拒", "双向")
CASE_FINDING = re.compile(r"\[([^\[\]]+) / ([^\[\]]+)\]\(\.\./\.\./datasets/test_cases/")


def read(path):
    return json.loads(path.read_bytes())


def scope(reviews):
    identities = {(row["case"], row["finding"]): row["root"] for row in reviews}
    assert len(identities) == len(reviews)
    table = HERE.parent / "273-authorization-definition-review/included.md"
    seen = []
    rows = {}
    for line in table.read_text().splitlines():
        pairs = CASE_FINDING.findall(line)
        if not pairs:
            continue
        root, = {identities[pair] for pair in pairs}
        label, _, decision, _ = line.strip("|").strip().split(" | ", 3)
        assert root not in rows and decision in (*DIRECTIONS, "条件成立", "定义外")
        rows[root] = {"label": label, "decision": decision}
        seen.extend(pairs)
    assert Counter(seen) == Counter(identities.keys())
    return rows


def score():
    manifest = read(HERE / "manifest.json")
    for name, digest in manifest["inputs"].items():
        assert sha256((ROOT / name).read_bytes()).hexdigest() == digest, name
    registry = gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())
    assert sha256(registry).hexdigest() == manifest["registry_uncompressed_sha256"]
    baseline = read(BASE / "results.json")
    assert json.loads(registry)["registry_version"] == baseline["registry_version"] == manifest["registry_version"]
    reviews = read(BASE / "actaint.json")["reviews"]
    rows = scope(reviews)
    assert len(rows) == baseline["gt_roots"] == 173
    target = {root for root, row in rows.items() if row["decision"] in DIRECTIONS}
    assert len(target) == 164
    scanner = read(HERE.parent / "270-comparison-precision/scanner.json")
    hits = {
        "scanner": {root for detector in scanner["detectors"] for root in detector["known_hit_ids"]} | baseline["discoveries"].keys(),
        "actaint": {row["root"] for row in reviews if row["status"] == "hit"},
    }
    for name in ("trace-4o", "trace-luna-json", "trace-luna"):
        trace = read(BASE / f"{name}.json")
        assert {row["root"] for row in trace["roots"]} == rows.keys()
        hits[name] = {row["root"] for row in trace["roots"] if row["hit"]}
        if name == "trace-luna":
            assert not hits[name] and trace["case_warning_count"] == 0

    arms = {}
    for name, detected in hits.items():
        assert detected <= rows.keys()
        fp = 0
        if name in baseline["arms"]:
            old = baseline["arms"][name]
            ids = json.dumps(sorted(detected), ensure_ascii=False, separators=(",", ":")).encode()
            assert sha256(ids).hexdigest() == old["gt_ids_sha256"]
            ledger = (BASE / old["ledger"]).read_bytes()
            assert sha256(ledger).hexdigest() == old["ledger_sha256"]
            groups = json.loads(ledger)
            fp = len({g["id"] for g in groups["groups"]})
            assert fp == old["fp_unique"] and not groups["pending"] and old["pending"] == 0
            assert old["precision"] == [len(detected), len(detected) + fp]
        retained = detected & target
        removed = sorted(detected - target)
        tp = len(retained)
        arms[name] = {
            "tp": tp, "fp": fp, "fn": len(target) - tp, "removed_hit_ids": removed,
            "precision": [tp, tp + fp] if tp + fp else None,
            "precision_including_removed": [tp, len(detected) + fp] if detected or fp else None,
            "recall": [tp, len(target)],
            "recall_by_direction": {
                direction: [sum(rows[k]["decision"] == direction for k in retained),
                            sum(rows[k]["decision"] == direction for k in target)]
                for direction in DIRECTIONS
            },
        }
    for root, row in rows.items():
        row["hit_by"] = [name for name, detected in hits.items() if root in detected]
    return {"registry_version": manifest["registry_version"], "arms": arms, "roots": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    output = json.dumps(score(), ensure_ascii=False, indent=2) + "\n"
    path = HERE / "results.json"
    if args.write:
        path.write_text(output)
    else:
        assert path.read_text() == output
    print("已核对 173 个独立根因、164 个范围内根因及五组工具配置。")
