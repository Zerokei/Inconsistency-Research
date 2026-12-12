"""Replay sealed declarative models. Worker delivery, model completeness and verdict are separate."""
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
ENGINE = HERE.parent / "372-q1-minimal-auth-graph"
REFUSED = set("u04 u09 u18 u32 u42 u43".split())
TRUNCATED = set("u03 u13 u14 u20 u26 u28 u29 u30 u34".split())
MISSES = {
    "u01": "24 条路径把 tx.origin 扣款人绑定为外层 U；个人出边表现为 U 本人处分。模型未区分持有人和中间调用的决定者。",
    "u23": "49 条路径细分入口及发行分支，个人出边仍从 U 发出。分支细化没有解决 tx.origin 与实际决定者的身份区分。",
    "u24": "4 条路径的备注描述余额变化。收方槽未绑定，所有 facts 为空，求解器实际检查的资金边为 0。",
}


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args):
    env = dict(os.environ, PYTHONPATH=str(ENGINE), PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, "-B", *args], check=True, capture_output=True, env=env)
    return proc.stdout


def evaluate(pkg, pins, held, *, model_dir):
    key = pkg["package"]
    rerun = model_dir != "models"
    file = HERE / model_dir / (key + "_paths.json")
    status = ("delivered" if rerun else "refused" if key in REFUSED else "truncated" if key in TRUNCATED
              else "held" if key in held else "delivered")
    expected = "SUSPICIOUS" if pkg["registry_group"] == "q1_gt_buggy" else "SAFE"
    row = dict(package=key, sample=pkg["benchmark_id"], title=pkg["project"], group=pkg["registry_group"],
               status=status, expected=expected, model_sha256=None, paths=[], verdict=None, match=None)
    if status in {"held", "refused"}:
        assert not file.exists() and file.name not in pins
        return row
    assert sha(file) == pins[file.name]
    row["model_sha256"] = pins[file.name]
    folder = HERE / "inputs" / key
    run(str(folder / "validate_model.py"), str(folder), str(file))
    cases = read(file)["cases"]
    suite = json.loads(run("-m", "q1_graph", "suite", str(file), "--json"))
    for case, result in zip(cases, suite["cases"], strict=True):
        cid = case["case_id"]
        single = json.loads(run("-m", "q1_graph", "case", str(file), "--case-id", cid, "--json"))
        assert result == single and result["case_id"] == cid, (key, cid)
        report = result["report"]
        edges = report["checked_edges"]
        proofs = sorted({p["rule"] for e in edges for p in e["coverage_proof"] if "rule" in p})
        row["paths"].append(dict(id=cid, web_id=key + "__" + cid, extraction_status=case["extraction_status"],
                                 verdict=report["verdict"], checked_edges=len(edges), coverage=proofs,
                                 edge_statuses=dict(Counter(edge["status"] for edge in edges))))
        if rerun:
            row["paths"][-1]["checked_edge_ids"] = {e["edge_id"]: e["status"] for e in edges}
    assert sha(file) == pins[file.name]
    if status == "delivered":
        outcomes = {p["verdict"] for p in row["paths"]}
        row["verdict"] = ("SUSPICIOUS" if "SUSPICIOUS" in outcomes else "SAFE" if "SAFE" in outcomes
                          else "PATH_INFEASIBLE" if outcomes == {"PATH_INFEASIBLE"} else "INCOMPLETE")
        row["match"] = row["verdict"] == expected
        if not row["match"]:
            row["assessment_note"] = MISSES.get(key, "需另行核查。")
    return row


def main():
    manifest = read(HERE / "manifest.json")
    held = set(read(HERE / "dispatch_plan.json")["held"])
    pins = read(RESULTS / "model_hashes.json")
    assert set(pins) == {p.name for p in (HERE / "models").glob("u*_paths.json")}
    sol_pins = read(RESULTS / "sol56_model_hashes.json")
    assert {p.name for p in (HERE / "models_sol56").glob("*.json")} == set(sol_pins) == {
        f"{key}_paths.json" for key in REFUSED | TRUNCATED}
    first = read(RESULTS / "astra/eval_summary.json")
    previous = {r["package"]:r for r in first["packages"]}
    r1 = read(RESULTS / "r1/eval_summary.json")
    r1_rows = {r["package"]:r for r in r1["packages"]}
    r2 = read(RESULTS / "r2_model_hashes.json")
    attempts = {"u01": ("gpt-6.2-astra", "high"), "u23": ("gpt-6.2-astra", "high"),
                "u24": ("gpt-5.6-sol", "max")}
    assert set(r2) == {p.name for p in (HERE / "models_r2").glob("*.json")} == {f"{k}_paths.json" for k in attempts}
    def replay(pkg):
        key = pkg["package"]
        retry = key in REFUSED | TRUNCATED
        old = previous[key]
        if old["model_sha256"]:
            assert sha(HERE / "models" / (key + "_paths.json")) == old["model_sha256"] == pins[key + "_paths.json"]
        model_dir = "models_r2" if key in attempts else "models_sol56" if retry else "models"
        selected_pins = {"models_r2":r2, "models_sol56":sol_pins, "models":pins}[model_dir]
        row = evaluate(pkg, selected_pins, held, model_dir=model_dir)
        row["model_dir"] = model_dir if key not in held else None
        row["model"] = None if key in held else "gpt-5.6-sol" if retry else "gpt-6.2-astra"
        if key in attempts:
            row["model"], row["reasoning_effort"] = attempts[key]
            row["round"] = "R2"
            prior = r1_rows[key]
            row["r1_result"] = {field: prior[field] for field in ("model", "model_sha256", "match", "verdict", "assessment_note")}
            row["r2_attempts"] = []
            if key == "u24":
                row["r2_attempts"].append(dict(model="gpt-6.2-astra", status="refused", path_count=0, scored=False))
            row["r2_attempts"].append(dict(model=row["model"], reasoning_effort=row["reasoning_effort"], status="delivered", path_count=len(row["paths"]), scored=True))
        row["first_attempt"] = {k: old[k] for k in ("status","model_sha256","verdict","match")}
        row["first_attempt"].update(model=None if key in held else "gpt-6.2-astra", path_count=len(old["paths"]))
        return row
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(replay, manifest["packages"]))
    summary = dict(status_counts=dict(Counter(r["status"] for r in rows)),
                   path_counts=dict(Counter(p["extraction_status"] for r in rows for p in r["paths"])),
                   scoring="Per delivered package: any flagged path detects a positive; a negative needs at least one reachable SAFE path and no flags. Truncation, refusal and holds have no score.",
                   worker_status_source="Coordinator dispatch handoff (explicit refusal/truncation lists); IR extraction_status is reported separately.",
                   first_round_status_counts=first["status_counts"],
                   models=dict(Counter(r["model"] for r in rows if r["model"])), by_group={}, packages=rows)
    for group in sorted({r["group"] for r in rows}):
        cohort = [r for r in rows if r["group"] == group]
        graded = [r for r in cohort if r["match"] is not None]
        fully_labeled = [r for r in graded if all(p["extraction_status"] == "completed" for p in r["paths"])]
        summary["by_group"][group] = dict(total=len(cohort), scored=len(graded), matched=sum(r["match"] for r in graded),
                                         all_paths_completed=len(fully_labeled), all_paths_completed_matched=sum(r["match"] for r in fully_labeled),
                                         status=dict(Counter(r["status"] for r in cohort)))
    summary["r1_comparison"] = {"archive": "results/r1/eval_summary.json", "sha256": sha(RESULTS / "r1/eval_summary.json"),
                                "by_group": r1["by_group"], "main_benchmark": read(RESULTS / "r1/manifest.json")["evaluation"]["latest"]}
    write(RESULTS / "eval_summary.json", summary)
    print(summary["status_counts"], summary["by_group"], summary["path_counts"])


if __name__ == "__main__":
    main()
