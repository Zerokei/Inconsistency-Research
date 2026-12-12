"""Rebuild the presentation and receipts from frozen inputs. Only results/ is written."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "374-q1-cross-contract-paths/results/combined_suite.json"
REGISTRY = HERE.parent / "373-q1-blind-astra-eval/benchmark_registry.json"
PACKAGES = {"b01": ("C29", "BendDAO 修订版"), "b02": ("C02", "BendDAO 原版"),
            "b03": ("C48", "Quixotic ETH")}
SEALS = {"b01": "fb7b370b65a6d992535fa58dfb30a847af0d0e1bf051659d3d4572e9cc1f7098",
         "b02": "b498dc25773957de6845900d7513d96145669e2a81928b39df73fd6ba8c46c73",
         "b03": "970fc9a3a8a239161f694e7d380dfc9c388751875075316bc74e0286e0d85b13"}


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def cli(*args):
    result = subprocess.run([sys.executable, "-B", "-m", "q1_graph", *args],
                            check=True, capture_output=True)
    return json.loads(result.stdout)


def present(original, package, title):
    case = deepcopy(original)
    case["case_id"] = f"r2_{package}_{original['case_id']}"
    case["title"] = f"{case['case_id']} · {title}"
    scope = HERE / "inputs" / package

    def locate(value):
        if isinstance(value, list):
            for child in value:
                locate(child)
        elif isinstance(value, dict):
            for key, child in value.items():
                if key == "source_ref":
                    file = child.partition("#")[0].partition(":")[0]
                    resolved = (scope / file).resolve()
                    if not resolved.is_relative_to(scope) or not resolved.is_file():
                        raise ValueError(f"Unresolved evidence file {file}")
                    value[key] = f"{scope.relative_to(ROOT)}/{child}"
                else:
                    locate(child)
    locate(case)
    return case


def summarize(report):
    rows = []
    for edge in report["checked_edges"]:
        proofs = {json.dumps({k: v for k, v in proof.items() if k != "when"}, sort_keys=True)
                  for proof in edge["coverage_proof"]}
        row = {"edge_id": edge["edge_id"], "status": edge["status"],
               "proofs": [json.loads(s) for s in sorted(proofs)]}
        if witness := edge["counterexample"]:
            row["witness"] = {"reach": witness["reach"], "missing_reason": witness["missing_reason"]}
            row["diagnostics"] = sorted({r["code"] for r in edge["diagnostic_breaks"]})
        rows.append(row)
    return {"verdict": report["verdict"], "checked_edges": rows, "non_q1_edges": report["non_q1_edges"]}


def rebuild():
    data = read(BASE)
    registry = {row["case_id"]: row for row in read(REGISTRY)["cases"]}
    data.update(suite_id="q1-reval-full-context-r2",
                title="Q1 授权建模 · 373 冻结案例、374 跨合约路径与 375 完整上下文复验")
    group = {"label": "375 完整上下文盲抽复验", "show_partial_graph": True,
             "case_ids": [], "display_expectations": {}, "original_cases": {}}
    results = {}
    for package, (benchmark, label) in PACKAGES.items():
        path = HERE / "models" / f"r2_{package}_paths.json"
        assert digest(path) == SEALS[package], f"Changed raw model: {path}"
        snapshot = read(path)["cases"]
        run = cli("suite", str(path), "--json")
        assert len(snapshot) == len(run["cases"])
        for original, item in zip(snapshot, run["cases"], strict=True):
            key = original["case_id"]
            single = cli("case", str(path), "--case-id", key, "--format", "json")
            assert item == single and single["case_id"] == key, (package, key)
            case = present(original, package, label)
            web_id = case["case_id"]
            group["original_cases"][web_id] = original
            group["case_ids"].append(web_id)
            expected = registry[benchmark]["expected_verdict"]
            group["display_expectations"][web_id] = {
                "verdict": expected, "reason": f"对照来自实验 373 的 {benchmark}。本条判定限于已编码部分。"}
            results[web_id] = {"package": package, "raw_case_id": key, "benchmark": benchmark,
                               "reference_verdict": expected, "extraction_status": original["extraction_status"],
                               **summarize(single["report"])}
            data["cases"].append(case)
        assert digest(path) == SEALS[package]
    data["case_groups"].append(group)
    directory = HERE / "results"
    directory.mkdir(exist_ok=True)
    for name, obj in [("combined_suite", data), ("round2_results", results)]:
        (directory / (name + ".json")).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    rebuild()
