"""Join archived views and sealed packages without changing their inputs or identifiers."""
from evaluate import ENGINE, HERE, RESULTS, read, sha, write
import sys

sys.path.insert(0, str(ENGINE))
from q1_graph import webapp
from q1_graph.report_views import assemble_views, default_catalog

ROOT = HERE.parents[1]
OLD = HERE.parent / "375-q1-blind-reval-full-context/results/combined_suite.json"
LABELS = {"delivered": "正常交付", "truncated": "自我截断", "refused": "安全拒答", "held": "编译暂挂"}


def present(case, folder, key):
    def rebase(value):
        if isinstance(value, list):
            return [rebase(child) for child in value]
        if isinstance(value, dict):
            return {k: f"{folder.relative_to(ROOT)}/{v}" if k == "source_ref" else rebase(v)
                    for k, v in value.items()}
        return value
    data = rebase(case)
    data["case_id"] = key
    data["source_refs"] = [f"{folder.relative_to(ROOT)}/{read(folder / 'scenario.json')['entry']['source_ref']}"]
    return data


def branch_labels(cases):
    def flags(case):
        return [("" if c.get("expected", True) else "¬") + c["name"]
                for c in case.get("path_constraints", []) if c.get("op") == "flag"]
    common = set.intersection(*(set(flags(case)) for case in cases))
    labels = []
    for i, case in enumerate(cases, 1):
        name = case.get("branch") or next((v for v in flags(case) if v not in common), None)
        entry = case["execution_context"]["frames"][0]["source_ref"] if case.get("execution_context") else ""
        labels.append(f"{i:02d} · {name or case['case_id']} · {entry}")
    return labels


def addition(summary):
    rows, raw, snapshot, scored = [], {}, [], []
    for record in summary["packages"]:
        pkg, sample, status = record["package"], record["sample"], record["status"]
        folder = HERE / "inputs" / pkg
        location = read(folder / "scenario.json")["entry"]["source_ref"]
        filename, line = location.split(":")
        code = (folder / filename).read_text().splitlines()
        start = max(0, int(line) - 2)
        entry = dict(id=sample, sample=sample, package=pkg, title=f"{sample} · {record['title']}",
                     group=record["group"], status=status, run="376", actual=record["verdict"],
                     model=record["model"], first_attempt=record["first_attempt"],
                     match=record["match"], paths=[], entry_ref=location,
                     entry_lines=[f"{i+1}  {code[i]}" for i in range(start, min(len(code), start + 6))])
        for field in ("round", "reasoning_effort", "r1_result", "r2_attempts"):
            if field in record:
                entry[field] = record[field]
        snapshot.append(entry)
        if not record["model_sha256"]:
            continue
        retry = record["model"] == "gpt-5.6-sol"
        model = HERE / record["model_dir"] / f"{pkg}_paths.json"
        if sha(model) != record["model_sha256"]:
            raise ValueError(f"Changed model: {pkg}")
        cases = read(model)["cases"]
        for original, receipt, branch in zip(cases, record["paths"], branch_labels(cases), strict=True):
            key = receipt["web_id"]
            assert original["case_id"] == receipt["id"]
            verdict = receipt["verdict"]
            note = record.get("assessment_note", "") if status == "delivered" else "自我截断。仅供查看已编码部分，本轮不计分。"
            path = dict(id=key, sample=sample, title=entry["title"], group=entry["group"], run="376",
                        branch=branch, actual=verdict, expected=None, match=None, note=note)
            if retry:
                path.update(receipt_only=True, checked_edges=receipt["checked_edges"],
                            extraction_status=receipt["extraction_status"], model_sha256=record["model_sha256"])
            # GT is a case-level label. Some reachable branches can legitimately be covered.
            entry["paths"].append(path)
            if status == "delivered":
                scored.append(path)
            if retry:
                continue
            raw[key] = original
            case = present(original, folder, key)
            rows.append(dict(case_id=key, title=entry["title"], category=entry["group"], case=case,
                             extraction_status=original["extraction_status"], partial_graph=True,
                             verdict=verdict, edge_count=receipt["checked_edges"], passed_expectations=None))
    return rows, raw, snapshot, scored


def make_catalog(base, summary):
    rows, _, snapshot, scored = addition(summary)
    catalog = default_catalog(base, HERE.parent)
    catalog["runs"].append(dict(id="376", label="Exp 376 快照", unit="案例", paths=scored))
    catalog["snapshot_376"] = snapshot
    catalog["base_suite_sha256"] = sha(OLD)
    catalog["evaluation_sha256"] = sha(RESULTS / "eval_summary.json")
    return catalog


def project(catalog, ids):
    snapshot = catalog["snapshot_376"]
    receipts = {p["id"] for entry in snapshot for p in entry["paths"] if p.get("receipt_only")}
    views = assemble_views(catalog["runs"], catalog["excluded"], ids | receipts)
    statuses = {entry["sample"]: entry for entry in snapshot}
    views["376"]["cases"] = snapshot
    for entry in views["latest"]["cases"]:
        historical_models = {"373": "gpt-6.2-astra", "374": "astra（档案未记版本）", "375": "gpt-6.2-astra"}
        entry["model"] = historical_models.get(entry["run"])
        last = statuses.get(entry["sample"])
        if not last:
            continue
        entry["stage376"] = last["status"]
        if last["status"] == "delivered":
            entry.update({key:last[key] for key in ("round","reasoning_effort","r1_result","r2_attempts") if key in last})
            entry.update(actual=last["actual"], match=last["match"], model=last["model"],
                         first_attempt=last["first_attempt"], entry_ref=last["entry_ref"], entry_lines=last["entry_lines"])
        else:
            entry["paths"] = [dict(path, note=" ".join(filter(None, [path.get("note"), "376 " + LABELS[last["status"]] + "，保留该次历史结果。"]))) for path in entry["paths"]]
    return views


def build_response(catalog):
    if sha(OLD) != catalog["base_suite_sha256"] or sha(RESULTS / "eval_summary.json") != catalog["evaluation_sha256"]:
        raise ValueError("Catalog fingerprint mismatch")
    base = webapp.build_suite_payload(OLD)
    rows, raw, _, _ = addition(read(RESULTS / "eval_summary.json"))
    base["cases"].extend(rows)
    base["case_groups"] = [*base["case_groups"], {"original_cases": raw}]
    base["report_views"] = project(catalog, {r["case_id"] for r in base["cases"]})
    return base


if __name__ == "__main__":
    summary = read(RESULTS / "eval_summary.json")
    base = webapp.build_suite_payload(OLD)
    catalog = make_catalog(base, summary)
    write(RESULTS / "report_catalog.json", catalog)
    rows = build_response(catalog)["report_views"]["latest"]["cases"]
    manifest = read(HERE / "manifest.json")
    manifest["stage"] = "evaluation_archived"
    manifest["evaluation"] = {
        "models": read(RESULTS / "model_hashes.json"), "statuses": summary["status_counts"],
        "models_r2": read(RESULTS / "r2_model_hashes.json"),
        "r1_archive": {p.name:sha(p) for p in sorted((RESULTS / "r1").iterdir()) if p.is_file()},
        "models_sol56": read(RESULTS / "sol56_model_hashes.json"), "selected_models": summary["models"],
        "first_round": {p.name: sha(p) for p in sorted((RESULTS / "astra").iterdir()) if p.is_file()},
        "launched_packages": 42, "solver_paths": sum(len(p["paths"]) for p in summary["packages"]),
        "latest": {"cases": len(rows), "matched": sum(r["match"] for r in rows),
                   "source_runs": {run: sum(r["run"] == run for r in rows) for run in sorted({r["run"] for r in rows})}},
        "results_sha256": {p.name: sha(p) for p in sorted(RESULTS.glob("*.json"))},
        "solver_source_sha256": {p.name: sha(p) for p in sorted((ENGINE / "q1_graph").glob("*.py"))},
        "dispatch_evidence": "Worker outcomes supplied by coordinator; original model SHA-256 and validation were checked locally. Individual run tokens and costs not independently verified.",
    }
    manifest["r2_recheck"].update(status="evaluated", attempts={r["package"]:r["r2_attempts"] for r in summary["packages"] if "r2_attempts" in r},
                                 matched=sum(r["match"] for r in summary["packages"] if "r2_attempts" in r))
    write(HERE / "manifest.json", manifest)
    print(len(rows), sum(r["match"] for r in rows), [(r["sample"],r["run"]) for r in rows if not r["match"]])
