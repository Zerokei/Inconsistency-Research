"""Check the published R2 results, provenance and separation from editable trials."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import runpy
import sys

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "372-q1-minimal-auth-graph"))
from replay_r2 import OUT, evaluate, read, verified_index
from q1_graph.loader import run_case_dict

app = runpy.run_path(str(HERE / "serve.py"))


@pytest.fixture(scope="module")
def archive():
    return read(OUT / "eval_summary.json")


@pytest.mark.parametrize("key,n,verdict", [
    ("m02", 6, "SAFE"), ("m06", 2, "SAFE"), ("m10", 3, "SAFE"), ("m05", 8, "SUSPICIOUS")])
def test_dual_cli_and_frozen_edges(archive, key, n, verdict):
    row = next(p for p in archive["packages"] if p["package"] == key)
    assert evaluate(key) == row
    assert row["counts"] == {verdict: n}
    if key == "m05":
        for p in row["paths"]:
            assert p["extraction_status"] == "incomplete"
            assert [e["edge_id"] for e in p["checked_edges"] if e["status"] == verdict] == ["entry.collateralDebit"]


def test_review_does_not_extend_to_edited_input():
    index = verified_index()
    assert len(index) == 8 and sum(map(len, index.values())) == 12
    for review in read(OUT / "use_review.json")["reviews"]:
        cases = read(HERE / "models_r2" / (review["package"] + "_paths.json"))["cases"]
        case = next(c for c in cases if c["case_id"] == review["path"])
        assert run_case_dict(case).report.verdict == "SUSPICIOUS"
        edited = deepcopy(case)
        edited["case_id"] += "_edited"
        assert run_case_dict(edited, verified_uses=index).report.verdict == "SUSPICIOUS"


def test_case_scores_and_snapshot_isolation(archive):
    data = app["build_response"](read(OUT / "report_catalog.json"))
    views = data["report_views"]
    assert list(views) == ["latest", "373", "374", "375", "376", "377", "377r2"]
    assert views["377"] == read(HERE / "results/report_catalog.json")["snapshot"]
    latest = views["latest"]["cases"]
    assert len(set(c["sample"] for c in latest)) == len(latest) == 59
    assert Counter(c["group"] for c in latest if c["match"]) == {
        "q1_gt_buggy":26, "q1_gt_fixed":9, "standard_protocol":23}
    assert [c["id"] for c in latest if not c["match"]] == ["m05"]
    assert len(views["377r2"]["cases"]) == 12 and archive["matched"] == 11
    assert archive["path_counts"] == {"SAFE":53, "SUSPICIOUS":8}
    assert sum(len(c["paths"]) for c in views["377r2"]["cases"]) == 61


def test_trial_displays_unverified_use_on_the_source_line():
    data = app["build_response"](read(OUT / "report_catalog.json"))
    row = next(r for r in data["cases"] if r["case_id"] == "r2_m02__m02_p3")
    result = app["previous_report"].webapp.analyze_payload(row["case"])
    assert result["report"]["verdict"] == "SUSPICIOUS"
    lines = [s for s in result["source_view"]["fact_summaries"] if s["kind"] == "delegation"]
    assert len(lines) == 2
    assert all(s["status"] == "REJECTED" and s["rejection_codes"] for s in lines)
    assert all("different operation occurrence" not in e["message"] for e in result["graph"]["rejected_evidence"])
