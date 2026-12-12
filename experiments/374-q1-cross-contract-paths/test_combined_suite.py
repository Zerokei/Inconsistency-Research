"""Regression checks for serving partial graphs beside the frozen single-frame suite."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from q1_graph.webapp import analyze_payload, build_suite_payload


EXPERIMENT = Path(__file__).resolve().parent
MODEL = EXPERIMENT / "models/cc01_paths.json"
COMBINED = EXPERIMENT / "results/combined_suite.json"
HISTORICAL = EXPERIMENT.parent / "373-q1-blind-astra-eval/results/blind_suite.json"


def test_suite_preserves_both_sources_and_the_prior_web_responses():
    rows = build_suite_payload(COMBINED)["cases"]
    assert rows[:48] == build_suite_payload(HISTORICAL)["cases"]
    assert [row["case"] for row in rows[48:]] == json.loads(MODEL.read_text())["cases"]
    assert len(rows) == len({row["case_id"] for row in rows}) == 53
    digest = sha256()
    for row in rows[:48]:
        response = analyze_payload(row["case"])
        if row["case_id"] == "C17":
            assert response["report"]["verdict"] == "SUSPICIOUS"
            assert [(e["edge_id"], e["status"]) for e in response["report"]["checked_edges"]] == [
                ("m1", "SUSPICIOUS")
            ]
            continue
        digest.update(json.dumps(response, sort_keys=True, ensure_ascii=False).encode())
    assert digest.hexdigest() == "2513e4ea574d672f4dd926b130424990f71b11b49eb0efd73a72627b51c05632"


def test_partial_graphs_remain_unscored_and_can_be_recalculated():
    rows = build_suite_payload(COMBINED)["cases"][48:]
    for index, row in enumerate(rows):
        assert row["partial_graph"] and row["extraction_status"] == "incomplete"
        assert row["expected_verdict"] is None and row["passed_expectations"] is None
        scenario = row["display_expectation"]
        assert scenario["verdict"] == ("PATH_INFEASIBLE" if index == 0 else "SAFE")
        assert row["case_id"] in row["title"] and row["case"]["title"] in row["title"]
        assert "display_expectation" not in row["case"]
        case = deepcopy(row["case"])
        for closed in (True, False):
            for membership in case["execution_context"]["deployment"]["lists"].values():
                membership["closed"] = closed
            data = analyze_payload(case)
            report = data["report"]
            assert len(data["graph"]["money_edges"]) == 1
            assert len(data["graph"]["execution_context"]["frames"]) == (1, 4, 6, 10, 11)[index]
            expected = ("PATH_INFEASIBLE" if closed else "SUSPICIOUS") if index == 0 else "SAFE"
            assert report["verdict"] == expected
            if closed:
                assert row["verdict"] == scenario["verdict"] == expected
            if index:
                assert {proof["rule"] for proof in report["checked_edges"][0]["coverage_proof"]} == {"R0"}
            view = data["source_view"]["views_v2"]
            assert view["formal"]["has_real_source"] and view["functions"]["has_real_entry"]
            assert len({node["file"] for node in view["functions"]["nodes"]}) == (1 if index == 0 else 4)
