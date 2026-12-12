"""Present a reviewed original without granting its receipts to an editable trial."""
from collections import defaultdict

from replay import HERE, RESULTS, read, sha
from replay_r2 import OUT, verified_index


def catalog():
    files = ["model_hashes.json", "use_review.json", "verified_uses.json", "eval_summary.json"]
    return dict(round="377-R2", parent_sha256=sha(RESULTS / "report_catalog.json"),
                artifacts={f: sha(OUT / f) for f in files})


def label(pkg, ordinal):
    if pkg == "m05":
        return " · ".join(("指定抵押量" if ordinal < 4 else "指定还款份额",
                          "抵押耗尽" if ordinal % 4 >= 2 else "尚余抵押",
                          "有回调" if ordinal % 2 else "无回调"))
    if pkg == "m02":
        return ("本人", "单件批准", "全量批准")[ordinal // 2] + (" · 有流动性" if ordinal % 2 else " · 零流动性")
    if pkg == "m06":
        return ("指定数量", "提取全部")[ordinal]
    return ("本人", "有限额度", "最大额度")[ordinal]


def extend(data, requested, present):
    if requested != catalog() or read(OUT / "verified_uses.json") != verified_index():
        raise ValueError("R2 archive fingerprint mismatch")
    views = data["report_views"]
    snapshot = views["377"]
    baseline = {e["id"]: e for e in snapshot["cases"]}
    rows = {}
    originals = {}
    reviews = defaultdict(list)
    for review in read(OUT / "use_review.json")["reviews"]:
        reviews[review["case_sha256"]].append(review)
    for record in read(OUT / "eval_summary.json")["packages"]:
        pkg = record["package"]
        paths = []
        entry = baseline[pkg]
        cases = read(HERE / "models_r2" / (pkg + "_paths.json"))["cases"]
        for i, (case, path) in enumerate(zip(cases, record["paths"], strict=True)):
            cid = "r2_" + pkg + "__" + case["case_id"]
            proofs = reviews[path["case_sha256"]]
            paths.append(dict(id=cid, sample=pkg, group=entry["group"], run="377 R2", title=entry["title"],
                              branch=label(pkg, i), actual=path["verdict"], expected=None, match=None,
                              note="原件标记 " + case["extraction_status"], use_review=proofs))
            originals[cid] = case
            folder = HERE / "inputs_r2" / pkg
            presentation = present(case, folder, cid)
            # Operation locations and frame locations must use the same namespace in edits.
            for proof in presentation.get("use_proofs", {}).values():
                for part in proof.values():
                    if "operation_ref" in part:
                        part["operation_ref"] = str(folder.relative_to(HERE.parents[1]) / part["operation_ref"])
            data["cases"].append(dict(case_id=cid, title=entry["title"], category=entry["group"],
                           case=presentation, verdict=path["verdict"],
                           extraction_status=case["extraction_status"], partial_graph=case["extraction_status"] != "completed",
                           passed_expectations=None))
        rows[pkg] = dict(entry, run="377 R2", actual=record["verdict"], match=record["verdict"] == "SAFE",
                         model_sha256=read(OUT / "model_hashes.json")[pkg], paths=paths)
    data["case_groups"].append({"original_cases": originals})
    views["377r2"] = dict(snapshot, label="Exp 377 R2 · 12 个入口 / 61 条路径",
                         note="4 个入口复验 19 条路径，8 个入口沿用 R1 的 42 条路径。",
                         cases=[rows.get(e["id"], e) for e in snapshot["cases"]])
    views["latest"]["cases"] = [rows.get(e["id"], e) for e in views["latest"]["cases"]]
    return data


def reviewed_payload(cid, original, presentation, index):
    from q1_graph import webapp
    from q1_graph.loader import run_case_dict
    result = run_case_dict(original, verified_uses=index)
    graph, report = result.graph, result.report
    title = presentation.get("title", cid)
    return dict(ok=True, case_id=cid, title=title, graph=graph.to_dict(), report=report.to_dict(),
                expectations=dict(passed=result.passed_expectations, mismatches=result.mismatches),
                svg=webapp.render_svg(graph, report, title=title), mermaid=webapp.render_mermaid(graph, report, title=title),
                text=webapp.render_text(graph, report, title=title),
                source_view=webapp.build_source_view(presentation, graph, report), extracted_python=None)
