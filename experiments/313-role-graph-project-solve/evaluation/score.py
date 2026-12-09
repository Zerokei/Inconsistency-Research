"""Compute independent-root coverage and its denominators from individual solver receipts."""
from collections import Counter
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
D = HERE.parent
sys.path.insert(0, str(D))
from corpus import ROOT, read

PREVIOUS = D.parent / "312-role-graph-coverage"


def tally():
    projects = read(D / "inputs.json.gz")
    cases = read(ROOT / "datasets/cohorts/overgrant-r412-v2.json")["included"]
    scenarios = read(HERE / "cohort-scenarios.json")
    fit, grade, entries, raw = {}, {}, {}, {}
    for part in ("low", "mid", "high"):
        for r in read(PREVIOUS / "review" / (part + ".json")):
            fit[r["root"]] = r
        for r in read(HERE / (part + "-score.json")):
            assert r["root"] not in grade
            grade[r["root"]] = r
        entries.update(read(HERE / (part + "-actual.json.gz")))
    for k, v in read(PREVIOUS / "review/adjudication.json").items():
        fit[k].update(v)
    for k, v in read(HERE / "adjudication.json").items():
        grade[k].update(v)
    assert set(cases) == set(grade) == set(fit) == set(entries)
    counts, flags, families = Counter(), Counter(), {}
    final = {}
    for job, sc in projects.items():
        byte_files, ast_files, prod, invalid_objects = set(), set(), set(), set()
        counts["scenarios"] += 1
        counts["registered_complete_scopes"] += sc["scope_complete"]
        for profile in sc["profiles"]:
            n = profile["number"]
            directory = D / "runs" / job
            build = read(directory / f"{n:02}-compile.json.gz")
            output = read(directory / f"{n:02}-solve.json.gz")
            by_file = {s["path"]:s["sha256"] for s in profile["sources"]}
            prod.update((s["path"],s["sha256"]) for s in profile["sources"] if s["role"] == "production")
            counts["profiles"] += 1
            counts["first_compiler_success"] += build["attempts"][0]["success"]
            objects = {(o["file"],o["name"]) for g in build["groups"] for o in g["objects"] if o["object_length"]}
            counts["profiles_any_bytecode"] += bool(objects)
            for g in build["groups"]:
                ast_files.update((f,by_file[f]) for f in g["production"])
                byte_files.update((o["file"],by_file[o["file"]]) for o in g["objects"]
                                  if o["object_length"] and o["file"] in g["production"])
            invalid_objects.update((p["target"],by_file[p["target"]]) for p in build["codegen_errors"])
            for g in output["groups"]:
                for e in g["entries"]:
                    counts["entries"] += 1
                    counts["entries_with_ir"] += "ir" in e
                    assert bool(e["codegen"]) == ((e["host_file"],e["host"]) in objects)
                    counts["entries_with_bytecode"] += e["codegen"]
                    counts["bounded_entries"] += bool(e.get("bounded"))
                    counts["entries_with_claims"] += bool(e["claims"])
                    counts["risk_entries"] += any(q["verdict"] == "risk" for q in e["claims"])
                    counts["distinct_checks_within_entries"] += e["checks"]
                    for q in e["claims"]:
                        assert q["id"] not in raw
                        flags[q["verdict"]] += 1
                        families.setdefault(q["family"], Counter())[q["verdict"]] += 1
                        assert q["at"][0] in by_file
                        raw[q["id"]] = (job,n,e,q,by_file[q["at"][0]])
        counts["scenarios_any_bytecode"] += bool(byte_files)
        counts["scenarios_with_all_production_ast"] += prod <= ast_files
        counts["scenarios_missing_production_ast"] += not prod <= ast_files
        counts["production_files_by_scenario"] += len(prod)
        counts["production_ast_files_by_scenario"] += len(ast_files)
        counts["production_files_with_codegen_diagnostics"] += len(invalid_objects)

    calibrated = {v["root"] for v in read(D.parent / "311-production-role-graphs/reference.json")["development"].values()
                  if v.get("root")}
    calibrated.update(v["root"] for v in read(PREVIOUS / "panel-reference.json").values() if v["root"])
    assert len(calibrated) == 12
    groups = {}
    def include(name, strict, typed):
        row = groups.setdefault(name,{"total":0,"bytecode":0,"typed_inclusive":0})
        row["total"] += 1
        row["bytecode"] += strict
        row["typed_inclusive"] += typed

    for k, case in cases.items():
        result = grade[k]
        refs = []
        for id_ in result["matches"]:
            job,n,e,q,digest = raw[id_]
            assert job in scenarios[k] and q["verdict"] == "risk" and q["checks"] == ["sat","sat"]
            refs.append(dict(id=id_,job=job,profile=n,host=e["host"],signature=e["signature"],codegen=e["codegen"],
                             family=q["family"],at=q["at"][:3],source_sha256=digest,ir=e["ir"],bounded=e.get("bounded")))
        strict, typed = any(r["codegen"] for r in refs), bool(refs)
        stage = result["stage"]
        assert (stage == "matched") == bool(refs)
        f = fit[k]["fit"]
        include("all",strict,typed); include(f,strict,typed)
        if f == "direct":
            include(fit[k]["family"],strict,typed)
            include("previously_guided" if k in calibrated else "previously_review_only",strict,typed)
        pool = entries[k]["entries"]
        final[k] = dict(project=case["project"],findings=case["findings"],scenarios=scenarios[k],fit=f,
                        previous_family=fit[k]["family"],previously_guided=k in calibrated,
                        strict=strict,typed_inclusive=typed,stage=stage,reason=result["reason"],evidence=refs,
                        related_entries=len(pool),related_entries_with_bytecode=sum(e["codegen"] for e in pool),
                        nearby_risks=sum(q["verdict"]=="risk" for e in pool for q in e["claims"]))
    return dict(registry_version=412,revision=2,case_count=len({i.split("/")[0] for c in cases.values() for i in c["findings"]}),
                finding_count=len({i for c in cases.values() for i in c["findings"]}),counts=dict(counts),
                obligations=dict(flags),by_obligation={k:dict(v) for k,v in families.items()},groups=groups), final


def matrix(rows):
    lines = ["# 123 个 GT 的实际编译与求解结果", "",
             "严格命中要求执行宿主生成创建字节码、同一授权错误的源级义务可满足。类型命中表示该宿主仅通过类型编译。列“附近风险”只统计按入口或子调用关联的原始报警。", "",
             "| 根因 | 项目 | 先前表达判断 | 本轮 | 附近风险 | 可复算回执 / 未命中理由 |", "|---|---|---|---|---:|---|"]
    labels = {"direct":"直接","partial":"部分","outside":"超出"}
    for k,r in rows.items():
        refs = sorted(r["evidence"],key=lambda x:not x["codegen"])
        cite = ""
        if refs:
            v=refs[0]
            cite=f' [{v["family"]} · {v["id"]}](runs/{v["job"]}/{v["profile"]:02}-solve.json.gz) {v["host"]}.{v["signature"].split("(")[0]}，{v["at"][0]} 第 {v["at"][1]} 行。'
        outcome = "字节码命中" if r["strict"] else "仅类型命中" if refs else "未命中"
        root = k if "/" not in k else k.split("/")[-1]
        lines.append(f'| {root} | {r["project"]} | {labels[r["fit"]]} | {outcome} | {r["nearby_risks"]} | {r["reason"].replace("|","／")}{cite} |')
    return "\n".join(lines)+"\n"


if __name__ == "__main__":
    summary, roots = tally()
    for file,data in [("results.json",summary),("evaluation/roots.json",roots)]:
        (D/file).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    (D/"MATRIX.md").write_text(matrix(roots))
    print(json.dumps(summary,ensure_ascii=False,indent=1))
