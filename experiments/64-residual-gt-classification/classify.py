"""对既有 GT 评估记录批量归类。路由条件只读取语义字段。"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = HERE.parent / "63-authorization-rule-union-audit"
PRE = ROOT / "misc/writing/semantic-preclassification.json"
MATRIX = OLD / "matrix.md"
MANIFEST = OLD / "manifest.json"
CATEGORIES = HERE / "routing.json"
RELATIONS = {"否": "R2 不适用", "待证": "R2 消费关系待证", "部分": "R2 仅解释伴随效果"}
PINS = {
    MATRIX: "88767a096c03404f06140a9d667731c0d0e7d3e21a5376bd153f09e8f4aa1239",
    MANIFEST: "08078bda7fda9c3303c99dbcb2768c4a53394eed339a7bbb67eed6a7c36e1cfd",
    PRE: "b7d3a211b2b64b1a4cb6e6d3d3d16634b51b7e8d491242dfa0d0c3f73dac6b0c",
}


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(name, data):
    (HERE / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def evidence_match(fields, conditions):
    hits = {}
    for field, expression in conditions.items():
        match = re.search(expression, fields[field], re.IGNORECASE)
        if not match:
            return None
        hits[field] = match[0]
    return hits


def classify(config, fields):
    matches = []
    for group, subtype, alternatives in config["routes"]:
        for condition in alternatives:
            evidence = evidence_match(fields, condition)
            if evidence:
                matches.append({"group": group, "subtype": subtype, "signals": evidence})
                break
    if not matches:
        raise ValueError(f"需要复核的未归类输入：{fields['review']}")
    facets = {}
    for facet, alternatives in config["facets"].items():
        hits = {}
        for field, expression in alternatives.items():
            match = re.search(expression, fields[field], re.IGNORECASE)
            if match:
                hits[field] = match[0]
        if hits:
            facets[facet] = hits
    return matches, facets


def cohort():
    seen = set()
    selected = defaultdict(list)
    for line_no, line in enumerate(MATRIX.read_text().splitlines(), 1):
        if not re.match(r"^\|\d+\|", line):
            continue
        ordinal, identity, representative, r1, r2, why, _ = line.strip("|").split("|", 6)
        assert identity not in seen
        seen.add(identity)
        if r1 == "否" and r2 in RELATIONS:
            selected[int(representative)].append((int(ordinal), identity, r2, why, line_no))
    assert len(seen) == 173 and len(selected) == 60 and sum(map(len, selected.values())) == 66
    return selected


def main():
    prior = read(MANIFEST)
    pins = dict(PINS)
    pins.update({ROOT / path: value for path, value in prior["input_hashes"].items()})
    for path, expected in pins.items():
        assert digest(path) == expected, path
    cfg = read(CATEGORIES)
    baseline = HERE.parent / "62-protected-object-role-contrast-audit/results"
    gt = {r["ordinal"]: r for r in read(baseline / "gt-inventory-v1.json")["records"]}
    audit = {r["ordinal"]: r for r in read(baseline / "object-role-audit-v1.json")["records"]}
    old_tags = {(r["case_id"], r["finding_id"]): r for r in read(PRE)["records"]}
    registry = {r["case_id"]: r for r in read(ROOT / "datasets/manifest.json")["cases"]}
    rows = []
    files = {}
    projections = set()
    for rep, findings in cohort().items():
        item, earlier = gt[rep], audit[rep]
        identity = item["identity"]
        ident = identity["case_id"], identity["finding_id"]
        case = registry[ident[0]]
        assert case["directory"].startswith("datasets/test_cases/")
        tags = old_tags[ident]
        assert earlier["identity"] == identity
        base = next(f for f in findings if f[0] == rep)
        number, name, status, reason, line_no = base
        assert name == "/".join(ident)
        seed = item["formalization_seed"]
        description = item["reference"]["description"]
        fields = dict(semantic=tags["primary"], direction=tags["control_direction"], review=reason,
                      basis=seed["expected_authorization_basis"], description=description)
        matches, facets = classify(cfg, fields)
        ids = []
        for i, label, state, why, source_line in findings:
            r = audit[i]
            mapped = r["identity"]
            assert label == f"{mapped['case_id']}/{mapped['finding_id']}"
            assert r["canonical_projection"]["canonical_ordinal"] == number
            assert state == status and why == reason and label not in projections
            projections.add(label)
            ids.append(dict(ordinal=i, identity=label, matrix_line=source_line))
            for ref in r["source_refs"]:
                path = ref["path"]
                if path not in files:
                    files[path] = digest(ROOT / path)
                    assert files[path] == prior["buggy_sources_sha256"][path]
        rows.append(dict(mechanism=rep, identity=name, project=case["project"], projections=ids,
                         primary=matches[0]["group"], subtype=matches[0]["subtype"], routes=matches,
                         facets=facets, r2=status, r2_reason=reason, r1_kind=earlier["comparison_kind"],
                         r1_anchor=earlier["anchor_kind"], r1_reason=earlier["rationale"],
                         evidence_ceiling_62=earlier["evidence_ceiling"], basis=fields["basis"],
                         observed=seed["transition"], reference=description, matrix_line=line_no,
                         source_refs=earlier["source_refs"], old_tags=tags["old_categories"],
                         previous_primary=tags["primary"]))
    counts = {}
    lines = ["# 60 个机制的逐案分类", "",
             "每项以实验 62 的机制序号标识。点击 GT 可打开实验 63 的对应行及各处源码。括号中为 finding 序号；重复投影另列。主类用于互斥计数，交叉线索只作检索。", ""]
    for group, label in cfg["groups"].items():
        group_rows = [r for r in rows if r["primary"] == group]
        counts[label] = dict(mechanisms=len(group_rows), findings=sum(len(r["projections"]) for r in group_rows),
                             r2=dict(Counter(r["r2"] for r in group_rows)))
        lines.extend([f"## {label}（{len(group_rows)} 个机制）", "",
                      "| 项目及登记 GT | 子类 | 实际效果与预期授权 | 实验 63 的 R2 裁决及原因 | 交叉线索 |",
                      "|---|---|---|---|---|"])
        for r in group_rows:
            links = [f"[{p['identity']} ({p['ordinal']})](../{OLD.name}/matrix.md#L{p['matrix_line']})"
                     for p in r["projections"]]
            cells = [r["project"] + "<br>" + "<br>".join(links), r["subtype"], r["observed"] + "<br>预期：" + r["basis"],
                     RELATIONS[r["r2"]] + "。" + r["r2_reason"], "、".join(r["facets"]) or "—"]
            lines.append("| " + " | ".join(c.replace("|", "&#124;").replace("\n", " ") for c in cells) + " |")
        lines.append("")
    assert sum(v["findings"] for v in counts.values()) == 66
    assert Counter(r["r2"] for r in rows) == {"否": 54, "待证": 5, "部分": 1}
    (HERE / "matrix.md").write_text("\n".join(lines))
    save("results.json", {"counts": counts, "mechanisms": rows})
    save("manifest.json", {"experiment": 64, "registry": 203,
                           "question": "实验63两条规则并集外的60个机制分别涉及哪一环节",
                           "sample": "从冻结矩阵提取复核后R1为否且R2为否、待证、部分的66条记录，按canonical_ordinal归为60项",
                           "method": "确定性文本与预分类字段路由，按优先顺序取第一个匹配子类，保留其他命中与交叉线索；人工核读输出",
                           "budget": "0次外部模型调用，0检测器运行，无模型提示词",
                           "hashes": {str(p.relative_to(ROOT)): h for p, h in pins.items()},
                           "routing_sha256": digest(CATEGORIES), "classifier_sha256": digest(Path(__file__)),
                           "registered_source_hashes": dict(sorted(files.items())), "counts": counts})
    for name, n in counts.items():
        print(name, n)


if __name__ == "__main__":
    main()
