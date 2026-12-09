"""Group frozen external-identity observations by entry and address expression."""
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "88-relation-taint"
SOURCE = HERE.parent / "86-full-detector-e2e"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def verified_json(path, expected):
    raw = path.read_bytes()
    if digest(raw) != expected:
        raise ValueError(f"Archive digest mismatch: {path}")
    return json.loads(raw)


def group_parameters(rows):
    groups = {}
    for row in rows.values():
        key = (row["file"], row["address"])
        effects = groups.setdefault(key, {})
        site = effects.setdefault(row["effect_line"], {})
        kind = row["use"]["kind"]
        detail = site.setdefault(kind, {"lines": set(), "operands": set()})
        use = row["use"]
        if "argument_index_zero_based" in use:
            detail["operands"].add((use["operation"], use["argument_index_zero_based"]))
        for witness in row["evidence"]:
            if "trace" in witness:
                detail["lines"].update(step[1] for step in witness["trace"])
            else:
                detail["lines"].add(witness["query_line"])
    parameters = []
    for (file, address), effects in sorted(groups.items()):
        sites, sequence = [], []
        for line, kinds in sorted(effects.items()):
            observations = []
            for kind, detail in sorted(kinds.items()):
                lines = sorted(detail["lines"])
                if kind == "sequence":
                    sequence.append({"earlier_lines": lines, "later_line": line})
                    continue
                observation = {"kind": kind, "evidence_lines": lines}
                if detail["operands"]:
                    observation["operands"] = [
                        {"operation": op, "explicit_argument_index": index}
                        for op, index in sorted(detail["operands"])]
                observations.append(observation)
            if observations:
                sites.append({"line": line, "observations": observations})
        parameters.append({"id": f"p{len(parameters)+1}", "file": file, "address": address,
                           "sites": sites, "sequence_context": sequence})
    if not parameters:
        raise ValueError("Empty entry")
    return parameters


def freeze(path, obj):
    raw = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f"Refusing to overwrite frozen {path}")
    else:
        with path.open("xb") as f:
            f.write(raw)
    return digest(raw)


def main():
    old_raw = (OLD / "manifest.json").read_bytes()
    old = json.loads(old_raw)
    entries = verified_json(OLD / "relations.json", old["relations_sha256"])
    packets = verified_json(SOURCE / "inputs.json", old["packets_sha256"])
    tasks = {key: group_parameters(rows) for key, rows in entries.items()}
    for key, groups in tasks.items():
        visible = {doc["file"]: {int(s.split()[0]) for s in doc["lines"]}
                   for doc in packets[key]["documents"]}
        for group in groups:
            lines = visible[group["file"]]
            for site in group["sites"]:
                assert site["line"] in lines
                for obs in site["observations"]:
                    assert set(obs["evidence_lines"]) <= lines
            for seq in group["sequence_context"]:
                assert {seq["later_line"], *seq["earlier_lines"]} <= lines
    counts = Counter(map(len, tasks.values()))
    freeze(HERE / "manifest.json", {
        "experiment": 90, "question": "入口内按相关地址逐一核查并形成单一入口裁决",
        "selection": "实验 88 全部外部合约身份候选；沿用 86 原始源码包",
        "registry_version": old["registry_version"], "registry_sha256": old["registry_sha256"],
        "source_hashes": "../86-full-detector-e2e/manifest.json#source_hashes",
        "parent_manifest_sha256": digest(old_raw), "relations_sha256": old["relations_sha256"],
        "packets_sha256": old["packets_sha256"], "groups_sha256": freeze(HERE / "groups.json", tasks),
        "prompt_sha256": digest((HERE / "prompt.txt").read_bytes()), "entries": len(tasks),
        "old_observations": sum(map(len, entries.values())), "addresses": sum(map(len, tasks.values())),
        "addresses_per_entry": dict(sorted(counts.items())), "model": old["model"],
        "effort": old["effort"], "max_output_tokens": old["max_output_tokens"],
        "budget": "056 开发对照一次；每入口一个请求，无工具，无语义重试。",
        "evaluation": "核查地址覆盖、行号、入口汇总；与 88 同入口比较裁决和实际 token。"})
    print(len(tasks), "entries", sum(map(len, tasks.values())), "address reviews")


if __name__ == "__main__":
    main()
