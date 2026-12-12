from pathlib import Path
import sys

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from report import RESULTS, build_response, read, sha


@pytest.fixture(scope="module")
def response():
    return build_response(read(RESULTS / "report_catalog.json"))


def test_frozen_models_and_outputs():
    evaluation = read(HERE / "manifest.json")["evaluation"]
    assert evaluation["models"] == {p.name: sha(p) for p in (HERE / "models").glob("*.json")}
    assert evaluation["models_sol56"] == {p.name: sha(p) for p in (HERE / "models_sol56").glob("*.json")}
    assert evaluation["models_r2"] == {p.name: sha(p) for p in (HERE / "models_r2").glob("*.json")}
    assert evaluation["r1_archive"] == {p.name: sha(p) for p in (RESULTS / "r1").iterdir()}
    assert evaluation["results_sha256"] == {p.name: sha(p) for p in RESULTS.glob("*.json")}


def test_completed_delivery_is_separate_from_complete_ir():
    summary = read(RESULTS / "eval_summary.json")
    assert summary["status_counts"] == {"delivered": 42, "held": 2}
    first = read(RESULTS / "astra/eval_summary.json")
    assert summary["first_round_status_counts"] == first["status_counts"] == {"delivered": 27, "refused": 6, "truncated": 9, "held": 2}
    assert summary["path_counts"] == {"completed": 46, "incomplete": 167}
    groups = summary["by_group"]
    assert [(g["matched"], g["scored"]) for g in [groups[k] for k in ("q1_gt_buggy","q1_gt_fixed","standard_protocol")]] == [(25,25),(5,5),(12,12)]
    assert sum(g["all_paths_completed"] for g in groups.values()) == 15


def test_raw_inputs_and_unscored_provenance(response):
    views = response["report_views"]
    latest = {r["sample"]: r for r in views["latest"]["cases"]}
    snapshot = views["376"]["cases"]
    assert len(latest) == 47 and len(snapshot) == 44
    assert [len(views[i]["cases"]) for i in ("373", "374", "375")] == [48,5,14]
    assert sum(r["match"] for r in latest.values()) == 47
    assert not any(not v["match"] for v in latest.values())
    for e in snapshot:
        current = latest[e["sample"]]
        if e["status"] == "delivered":
            assert current["run"] == "376" and e["match"] == current["match"]
        else:
            assert e["match"] is None and current["run"] != "376"
            assert current["stage376"] == e["status"]
            assert all("376" in p["note"] for p in current["paths"])
        if e["status"] in {"refused","held"}:
            assert e["paths"] == [] and e["actual"] is None and e["entry_lines"]
            continue
        if e["model"] == "gpt-5.6-sol":
            assert current["model"] == e["model"] and (e.get("round") == "R2" or e["first_attempt"]["status"] in {"refused","truncated"})
            assert all(p["receipt_only"] for p in e["paths"])
            continue
        original = read(HERE / ("models_r2" if e.get("round")=="R2" else "models") / (e["package"]+"_paths.json"))["cases"]
        assert [response["case_groups"][-1]["original_cases"][p["id"]] for p in e["paths"]] == original


def test_price_proofs_and_zero_edge_limit():
    rows = {r["sample"]:r for r in read(RESULTS / "eval_summary.json")["packages"]}
    assert len(rows["C48"]["paths"]) == 2
    for path in rows["C48"]["paths"]:
        assert path["verdict"] == "SAFE" and path["extraction_status"] == "incomplete"
        assert set(path["coverage"]) == {"R0","A2_CONSIDERATION_SWAP"}
    r1 = read(RESULTS / "r1/eval_summary.json")
    assert not any(p["checked_edges"] for r in r1["packages"] if r["sample"] == "C09" for p in r["paths"])
    assert sum(r["first_attempt"]["path_count"] for r in rows.values() if r["first_attempt"]["status"] == "truncated") == 31


def test_followup_receipts():
    samples = [r for r in read(RESULTS / "eval_summary.json")["packages"] if r["model_dir"] == "models_sol56"]
    assert len(samples) == 15 and all(r["verdict"] == "SUSPICIOUS" for r in samples)
    paths = [p for r in samples for p in r["paths"]]
    assert len(paths) == 70 and sum(p["verdict"] == "SUSPICIOUS" for p in paths) == 69
    assert all(len(p["checked_edge_ids"]) == p["checked_edges"] for p in paths)


def test_r2_matches_and_provenance(response):
    rows = {r["package"]:r for r in read(RESULTS / "eval_summary.json")["packages"]}
    r1 = read(RESULTS / "r1/eval_summary.json")
    assert sum(r["match"] is True for r in r1["packages"]) == 39
    for key, count, flagged, edges, alarmed in [("u01",24,6,39,9), ("u23",21,7,21,7), ("u24",4,4,4,4)]:
        row = rows[key]
        assert row["match"] and row["r1_result"]["match"] is False
        paths = row["paths"]
        assert (len(paths), sum(p["verdict"] == "SUSPICIOUS" for p in paths)) == (count, flagged)
        assert sum(p["checked_edges"] for p in paths) == edges
        assert sum(p["edge_statuses"].get("SUSPICIOUS", 0) for p in paths) == alarmed
        for view in ("latest", "376"):
            entry = next(r for r in response["report_views"][view]["cases"] if r["sample"] == row["sample"])
            assert entry["round"] == "R2" and entry["r2_attempts"] == row["r2_attempts"]
    assert rows["u24"]["r2_attempts"][0] == dict(model="gpt-6.2-astra", status="refused", path_count=0, scored=False)
