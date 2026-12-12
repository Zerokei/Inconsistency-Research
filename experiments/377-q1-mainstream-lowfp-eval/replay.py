"""Replay frozen models with both solver CLI commands and retain edge-level receipts."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent / "372-q1-minimal-auth-graph"
RESULTS = HERE / "results"


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_sha(data):
    encoded = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def run(*args):
    env = dict(os.environ, PYTHONPATH=str(ENGINE), PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1")
    return subprocess.check_output([sys.executable, "-B", *args], env=env)


def replay(pkg, pins):
    key = pkg["package"]
    file = HERE / "models" / f"{key}_paths.json"
    folder = HERE / "inputs" / key
    if sha(file) != pins[file.name]:
        raise ValueError(file)
    run(str(folder / "validate_model.py"), str(folder), str(file))
    suite = json.loads(run("-m", "q1_graph", "suite", str(file), "--json"))
    paths = []
    for case, receipt in zip(read(file)["cases"], suite["cases"], strict=True):
        cid = case["case_id"]
        single = json.loads(run("-m", "q1_graph", "case", str(file), "--case-id", cid, "--json"))
        if single != receipt or cid != receipt["case_id"]:
            raise ValueError((key, cid))
        graph, report = receipt["graph"], receipt["report"]
        money = {e["edge_id"]: e for e in graph["money_edges"]}
        checked = []
        for edge in report["checked_edges"]:
            raw = money[edge["edge_id"]]
            row = {k:raw[k] for k in ("edge_id", "src", "dst", "asset", "action", "source_ref")}
            row.update(status=edge["status"], rules=sorted({p["rule"] for p in edge["coverage_proof"]}))
            if edge.get("counterexample"):
                row["counterexample"] = edge["counterexample"]
            if edge.get("diagnostic_breaks"):
                row["diagnostic_breaks"] = edge["diagnostic_breaks"]
            checked.append(row)
        paths.append(dict(id=cid, verdict=report["verdict"], result_sha256=json_sha(single),
                          extraction_status=case["extraction_status"],
                          checked_edges=checked, non_q1_edges=report["non_q1_edges"],
                          rejected_evidence=graph["rejected_evidence"], notes=case.get("notes")))
    if sha(file) != pins[file.name]:
        raise ValueError(file)
    counts = dict(Counter(p["verdict"] for p in paths))
    verdict = next(v for v in ("SUSPICIOUS", "INCOMPLETE", "SAFE", "PATH_INFEASIBLE") if v in counts)
    return dict(package=key, title=pkg["protocol"]+" · "+pkg["entry"], expected="SAFE", verdict=verdict,
                model_sha256=pins[file.name], suite_result_sha256=json_sha(suite), verdict_counts=counts, paths=paths)


def main():
    files = sorted((HERE / "models").glob("m*_paths.json"))
    pins = {file.name:sha(file) for file in files}
    pin_file = RESULTS / "model_hashes.json"
    if pin_file.exists() and read(pin_file) != pins:
        raise ValueError("Frozen input digest mismatch")
    packages = read(HERE / "manifest.json")["packages"]
    if set(pins) != {p["package"] + "_paths.json" for p in packages}:
        raise ValueError("Model inventory mismatch")
    write(pin_file, pins)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lambda p:replay(p, pins), packages))
    summary = dict(packages=rows, cases=len(rows), matched=sum(r["verdict"] == r["expected"] for r in rows),
                   path_counts=dict(Counter(p["verdict"] for r in rows for p in r["paths"])),
                   extraction_counts=dict(Counter(p["extraction_status"] for r in rows for p in r["paths"])))
    summary["false_positive_cases"] = [r["package"] for r in rows if r["verdict"] == "SUSPICIOUS"]
    summary["checked_edge_statuses"] = dict(Counter(e["status"] for r in rows for p in r["paths"] for e in p["checked_edges"]))
    summary["adjudication"] = read(HERE / "review.json")
    write(RESULTS / "eval_summary.json", summary)


if __name__ == "__main__":
    main()
