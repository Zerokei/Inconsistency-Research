import json
from pathlib import Path
import runpy
import sys
from collections import Counter

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
app = runpy.run_path(str(HERE / "serve.py"))
read, sha = app["read"], app["sha"]
RESULTS = HERE / "results"


@pytest.fixture(scope="module")
def suite():
    return app["build_response"](read(RESULTS / "report_catalog.json"))


def test_frozen_inputs_and_results():
    evaluation = read(HERE / "manifest.json")["evaluation"]
    pins = {p.name:sha(p) for p in (HERE / "models").glob("*.json")}
    assert len(pins) == 12 and pins == read(RESULTS / "model_hashes.json") == evaluation["models"]
    assert evaluation["results_sha256"] == {p.name:sha(p) for p in RESULTS.glob("*.json")}
    assert app["make_catalog"]() == read(RESULTS / "report_catalog.json")


def test_denominators_and_flags():
    summary = read(RESULTS / "eval_summary.json")
    assert summary["matched"] == 8 and summary["cases"] == 12
    assert summary["false_positive_cases"] == ["m02", "m05", "m06", "m10"]
    assert set(summary["adjudication"]) == set(summary["false_positive_cases"])
    assert summary["path_counts"] == {"SAFE":46,"SUSPICIOUS":9,"PATH_INFEASIBLE":2}
    assert summary["checked_edge_statuses"] == {"COVERED_REACH":51,"COVERED_SHIELD":4,"SUSPICIOUS":13,"EDGE_INFEASIBLE":4}
    assert summary["extraction_counts"] == {"incomplete":48,"completed":9}
    for entry in summary["packages"]:
        for path in entry["paths"]:
            for e in path["checked_edges"]:
                if e["status"] == "SUSPICIOUS":
                    assert e["counterexample"]["missing_reason"] and e["counterexample"]["reach"] == ["U"]


def test_preserve_old_views_and_mixed_case_units(suite):
    old = app["previous_report"].build_response(read(app["OLD_CATALOG"]))
    views = suite["report_views"]
    for v in ("373","374","375","376"):
        assert views[v] == old["report_views"][v]
    entries = views["latest"]["cases"]
    assert entries[:47] == old["report_views"]["latest"]["cases"]
    assert entries[47:] == views["377"]["cases"]
    assert len(entries) == len({e["sample"] for e in entries}) == 59
    assert sum(e["match"] is True for e in entries) == 55
    assert Counter(e["group"] for e in entries) == {"q1_gt_buggy":26, "q1_gt_fixed":9, "standard_protocol":24}


@pytest.mark.parametrize("idx", range(12))
def test_paths_have_original_json_and_resolved_sources(suite, idx):
    entry = suite["report_views"]["377"]["cases"][idx]
    originals = read(HERE / "models" / (entry["id"] + "_paths.json"))["cases"]
    rows = {r["case_id"]:r for r in suite["cases"]}
    raw = suite["case_groups"][-1]["original_cases"]
    for p, original in zip(entry["paths"], originals, strict=True):
        assert raw[p["id"]] == original
        assert rows[p["id"]]["verdict"] == p["actual"]
        rel, line = rows[p["id"]]["case"]["source_refs"][0].split(":")
        assert (HERE.parents[1]/rel).is_file() and int(line) > 0
