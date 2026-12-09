"""从冻结的人工裁决生成逐项矩阵，并核对数据和裁决身份。"""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = HERE.parent / "62-protected-object-role-contrast-audit/results"
FIT = {"成立", "部署", "语义"}
STATES = FIT | {"否", "部分", "待证"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def save(name, data):
    (HERE / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def summarize(rows, first_rule="r1"):
    counts = Counter()
    for row in rows:
        r1, r2 = row[first_rule], row["r2"] in FIT
        counts["total"] += 1
        counts["both" if r1 and r2 else "r1_only" if r1 else "r2_only" if r2 else "outside"] += 1
        if not r1:
            counts["r1_miss_" + row["r2"]] += 1
    return dict(counts)


def main():
    registry = ROOT / "datasets/manifest.json"
    inventory = OLD / "gt-inventory-v1.json"
    prior = OLD / "object-role-audit-v1.json"
    paths = [registry, inventory, prior]
    assert [digest(p) for p in paths] == [
        "05eaa9e570c2808dcfffa402e8d2dafb760c5b1e4529d5480d571c01683564f9",
        "b37a94479514dd7be8b77e882086f992fbc51937c3334fd9a0a708a278902ce3",
        "fd8183c0bc9e2cb4e67b1d105f6b960bb1a0a1fbaa003e89d6c2ff400252ec07",
    ]
    decisions = {}
    for line in (HERE / "review.txt").read_text().splitlines():
        if line.startswith("#"):
            continue
        number, verdict, reason = line.split("|")
        assert int(number) not in decisions and verdict in STATES and reason
        decisions[int(number)] = verdict, reason
    frozen = read(prior)["records"]
    assert set(decisions) == {r["ordinal"] for r in frozen if r["canonical_projection"]["is_canonical"]}
    cases = {c["case_id"]: c for c in read(registry)["cases"]}
    selected = {r["identity"]["case_id"] for r in frozen}
    sources = {}
    for case_id in selected:
        case = cases[case_id]
        assert case["directory"].startswith("datasets/test_cases/")
        for source in case["source_files"]:
            if "/buggy/" in source["path"]:
                sources[source["path"]] = source["sha256"]
    assert all(digest(ROOT / path) == expected for path, expected in sources.items())
    rows = []
    by_case = defaultdict(list)
    lines = ["# 逐案复核", "", "R2 的成立、部署、语义计入覆盖。待证、部分和否均保留在分母。源码列指向登记 GT 的原始证据位置，新增读端的函数名见判据。", "",
             "|序号|GT|机制代表序号|R1 实验62 → 本次|R2|R2 的逐案判据|登记源码|", "|---:|---|---:|---|---|---|---|"]
    for r, gt in zip(frozen, read(inventory)["records"], strict=True):
        assert r["identity"] == gt["identity"] and r["ordinal"] == gt["ordinal"]
        i = r["ordinal"]
        key = r["canonical_projection"]["canonical_ordinal"]
        verdict, reason = decisions[key]
        first = r["anchored"] and r["comparison_kind"] == "strong_same_object"
        ident = r["identity"]
        refs = list(dict.fromkeys((v["path"], v["start_line"]) for v in r["source_refs"]))
        if i == 49:
            refs.extend([(r["source_refs"][0]["path"], 1582), (r["source_refs"][0]["path"], 1612)])
        assert all(path in sources for path, _ in refs)
        links = " ".join(f"[{j}](../../{path}#L{n})" for j, (path, n) in enumerate(refs, 1))
        rows.append(dict(ordinal=i, identity=ident, mechanism=key, r1=first, r1_reviewed=first or i == 49, r2=verdict, reason=reason,
                         r1_evidence_ceiling=r["evidence_ceiling"], source_refs=r["source_refs"]))
        by_case[ident["case_id"]].append(first or verdict in FIT)
        first_label = "否 → 是" if i == 49 else ("是" if first else "否")
        lines.append(f"|{i}|{ident['case_id']}/{ident['finding_id']}|{key}|{first_label}|{verdict}|{reason}|{links}|")
    canonical = [r for r in rows if r["ordinal"] == r["mechanism"]]
    assert len(rows) == len({tuple(r["identity"].values()) for r in rows}) == 173
    assert len(selected) == 117 and len(canonical) == 153
    assert sum(r["r1"] for r in rows) == 81 and sum(r["r1"] for r in canonical) == 77
    metrics = {"findings": summarize(rows), "mechanisms": summarize(canonical),
               "reviewed_findings": summarize(rows, "r1_reviewed"),
               "reviewed_mechanisms": summarize(canonical, "r1_reviewed"),
               "case_directories": {"total": len(by_case), "any": sum(map(any, by_case.values())),
                                    "all": sum(map(all, by_case.values()))}}
    (HERE / "matrix.md").write_text("\n".join(lines) + "\n")
    save("manifest.json", {"experiment": 63, "registry": 203, "date": "2026-11-18",
                           "question": "R1 同对象对照与 R2 授权依据越权写入的全量形式化并集",
                           "selection": "实验62全部173条纳入finding，冻结其153机制投影与R1判定",
                           "evaluation": "人工、已知GT、单次主审；按逐案理由判断R2，成立/部署/语义计入，部分/待证均不计",
                           "budget": "零Detector、Taint或外部模型运行，无检测prompt",
                           "input_hashes": {str(p.relative_to(ROOT)): digest(p) for p in paths},
                           "review_sha256": digest(HERE / "review.txt"), "buggy_sources_sha256": dict(sorted(sources.items())),
                           "metrics": metrics})
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
