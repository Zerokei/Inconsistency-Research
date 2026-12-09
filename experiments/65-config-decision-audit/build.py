"""核对已冻结的选样与登记源码，按人工裁决输出统计和证据表。"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "datasets/manifest.json"
OLD = HERE.parent / "64-residual-gt-classification/results.json"
UNION = HERE.parent / "63-authorization-rule-union-audit/manifest.json"


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    assert digest(DATA) == "05eaa9e570c2808dcfffa402e8d2dafb760c5b1e4529d5480d571c01683564f9"
    assert digest(OLD) == "fa7363bc7d7e2122c6f3fe96debef65bcd1e9385a5a9926791b3661e709b0a9a"
    baseline = read(UNION)["metrics"]
    cases = {c["case_id"]: c for c in read(DATA)["cases"]}
    cohort = {m["mechanism"]: m for m in read(OLD)["mechanisms"] if m["primary"] == "config"}
    reviews = read(HERE / "review.json")
    assert len(reviews) == 14 and {r["id"] for r in reviews} == set(cohort)
    counts, raw, sources = Counter(), Counter(), {}
    lines = ["# 业务配置决定权：逐案源码与合法近邻", "",
             "每项链接均指向登记的 buggy Solidity。数字为相应文件的行号。合法性仅对所列局部写入及其前提成立。", ""]
    for r in reviews:
        m = cohort[r["id"]]
        count = len(m["projections"])
        case = cases[m["identity"].split("/")[0]]
        primary = Path(m["source_refs"][0]["path"])
        assert case["directory"].startswith("datasets/test_cases/")
        approved = {s["path"]: s["sha256"] for s in case["source_files"]}
        counts[r["grade"]] += 1
        raw[r["grade"]] += count

        def links(key):
            rendered = []
            for ref in r[key]:
                file, line = (primary, ref) if isinstance(ref, int) else ref.rsplit(":", 1)
                if isinstance(file, str):
                    file = primary.parent / file
                assert approved[str(file)] == digest(ROOT / file)
                assert 1 <= int(line) <= len((ROOT / file).read_bytes().splitlines())
                sources[str(file)] = approved[str(file)]
                rendered.append(f"[{file.name} L{line}](../../{file}#L{line})")
            return " · ".join(rendered)

        lines.extend([f"## {m['project']} · {m['identity'].split('/')[-1]}（{r['grade']}）", "",
                      f"登记投影：{'、'.join(p['identity'] for p in m['projections'])}。", "",
                      f"**调用者能决定什么。** {r['choice']} {links('writer')} · {links('use')}", "",
                      f"**谁应决定。** {r['authority']} {links('policy')}", "",
                      f"**合法近邻。** {r['control']} {links('near')}", ""])
    assert sum(raw.values()) == 20
    source_fit = counts["直接"] + counts["旁证"]
    raw_fit = raw["直接"] + raw["旁证"]
    base_mechs = 153 - baseline["reviewed_mechanisms"]["outside"]
    base_findings = 173 - baseline["reviewed_findings"]["outside"]
    assert (base_mechs, base_findings) == (93, 107)
    result = {"experiment": 65, "question": "扩展R2对实验64的14个业务配置机制有多少新增解释力，源码中有哪些合法写入近邻",
              "selection": "registry 203；实验64全部 primary=config；原始机制身份及投影沿用实验62/63/64",
              "budget": "静态源码人工复核，0 detector、0模型API、0链上调用；无模型提示词",
              "input_hashes": {str(p.relative_to(ROOT)): digest(p) for p in (DATA, OLD, UNION, HERE / "review.json")},
              "reviewed_source_sha256": sources, "grade_counts_mechanisms": counts, "grade_counts_findings": raw,
              "coverage_relative_to_frozen_union": {
                  "source_supported": [base_mechs + source_fit, base_findings + raw_fit],
                  "including_lifecycle_only": [base_mechs + source_fit + counts["仅生命周期"], base_findings + raw_fit + raw["仅生命周期"]],
                  "denominators_mechanisms_findings": [153, 173]},
              "r1_overlap_discovered": cohort[140]["projections"]}
    (HERE / "manifest.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    (HERE / "matrix.md").write_text("\n".join(lines))
    print(result["coverage_relative_to_frozen_union"], counts, raw)


if __name__ == "__main__":
    main()
