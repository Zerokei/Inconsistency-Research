"""A report counts samples or paths within one run, independent of solver scoring."""

from collections import Counter
from pathlib import Path

from q1_graph.report_views import assemble_views, default_catalog
from q1_graph.webapp import build_suite_payload


def test_current_and_historical_report_units():
    experiments = Path(__file__).resolve().parents[2]
    suite = build_suite_payload(experiments / "375-q1-blind-reval-full-context/results/combined_suite.json")
    rows = {row["case_id"] for row in suite["cases"]}
    catalog = default_catalog(suite, experiments)
    views = assemble_views(catalog["runs"], catalog["excluded"], rows)
    assert {key: (len(v["cases"]), sum(r["match"] for r in v["cases"])) for key, v in views.items()} == {
        "latest": (47, 46), "373": (48, 43), "374": (5, 5), "375": (14, 12)}
    current = {case["id"]: case for case in views["latest"]["cases"]}
    assert len(current) == 47 and not {"C16", "C21"} & current.keys()
    assert Counter(c["group"] for c in current.values()) == {
        "q1_gt_buggy": 26, "q1_gt_fixed": 9, "standard_protocol": 12}
    assert [len(current[k]["paths"]) for k in ("C02", "C29", "C01-fixed", "C48")] == [6, 4, 5, 4]
    assert current["C17"]["actual"] == "SUSPICIOUS"
    assert next(c for c in views["373"]["cases"] if c["id"] == "C17")["actual"] == "PATH_INFEASIBLE"
    assert {c["id"] for c in current.values() if not c["match"]} == {"C48"}


def test_later_run_replaces_a_whole_sample_and_retains_snapshots():
    path = dict(id="old", sample="sample", title="Sample", actual="SAFE", expected="SAFE",
                match=True, group="controls", branch="full")
    old = dict(id="one", label="First", unit="案例", paths=[path])
    later = dict(id="two", label="Second", unit="路径",
                 paths=[dict(path, id="left", branch="left"),
                        dict(path, id="right", branch="right", actual="SUSPICIOUS", match=False)])
    views = assemble_views([old, later], [], {"old", "left", "right"})
    sample, = views["latest"]["cases"]
    assert sample["run"] == "two" and not sample["match"]
    assert [p["id"] for p in sample["paths"]] == ["left", "right"]
    assert views["one"]["cases"][0]["match"]


def test_implicit_entry_is_only_a_report_projection():
    from q1_graph.webapp import analyze_payload

    case = {"case_id": "simple", "caller": "Caller", "users": ["User"], "contracts": ["S"],
            "facts": [{"kind": "transfer_from", "src": "Caller", "dst": "User", "asset": "Token"}]}
    legacy = analyze_payload(case)
    projected = analyze_payload(case, report_view=True)
    frame, = projected["graph"].pop("execution_context")["frames"]
    assert (frame["kind"], frame["sender"], frame["storage"]) == ("ENTRY", "Caller", "S")
    assert projected == legacy
