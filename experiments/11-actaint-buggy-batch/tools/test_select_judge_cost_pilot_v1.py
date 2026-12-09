import copy
import hashlib
import json
from pathlib import Path
import sys

import pytest


TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import select_judge_cost_pilot_v1 as pilot  # noqa: E402


INDEX = pilot.DEFAULT_INDEX


def _write_synthetic_frame(base: Path, *, tamper_bundle=False):
    cases = []
    for i in range(120):
        sample = f"sample-{i:020x}"
        directory = base / "cases" / sample
        directory.mkdir(parents=True)
        # 30 empty, then 90 report cases with three report-length strata.
        empty = i < 30
        block_count = 0 if empty else 1
        length = 0 if empty else 10 + (i - 30)
        kind = "tx_origin_final" if i == 30 else "taint_final"
        bundle = {"report_blocks": ([] if empty else [{"id": "B-1", "text": "x" * length,
                                                         "kind": kind}])}
        bundle_bytes = json.dumps(bundle, sort_keys=True).encode()
        (directory / "bundle.json").write_bytes(bundle_bytes)
        prepared = {"files_sha256": {"bundle.json": hashlib.sha256(bundle_bytes).hexdigest()}}
        prepared_bytes = json.dumps(prepared, sort_keys=True).encode()
        (directory / "prepared.json").write_bytes(prepared_bytes)
        if tamper_bundle and i == 40:
            (directory / "bundle.json").write_text("{}");
        cases.append({"case_id": f"case-{i:03}", "sample_id": sample,
                      "prepared": f"cases/{sample}",
                      "prepared_sha256": hashlib.sha256(prepared_bytes).hexdigest(),
                      "root_count": 2 if i % 7 == 0 else 1,
                      "screen_source_count": 80 if i == 119 else 1,
                      "report_block_count": block_count,
                      "gt_readiness": {"accepted": 1 if not empty else 0}})
    index = {"schema_version": 1, "host_only": True,
             "protocol_id": "actaint-case-inputs-v1", "cases": cases}
    path = base / "index.json"
    path.write_text(json.dumps(index))
    return path


def test_real_frame_is_reproducibly_stratified_and_costed():
    first = pilot.select(INDEX)
    second = pilot.select(INDEX)
    assert first == second
    assert first["frame"] == {"case_count": 120, "empty_report_cases": 30,
                              "nonempty_report_cases": 90}
    assert len(first["sample"]) == 10
    assert first["coverage"]["selected_empty_count"] == 2
    assert first["coverage"]["selected_nonempty_count"] == 8
    assert first["task_estimate"]["base_tasks"] == 32
    assert first["task_estimate"]["remaining_for_screen_tasks"] == 28
    assert first["coverage"]["multi_root_case_count"] >= 1
    assert first["coverage"]["tx_origin_case_count"] == 0
    assert first["coverage"]["max_screen_source_count_nonempty_selected"] >= 50
    assert first["selection"]["ground_truth_used_for_selection"] is False
    assert first["selection"]["estimator_status"].startswith("Simple stratified random sample")
    assert "cannot estimate" in first["coverage"]["coverage_limitations"]
    assert {row["stratum"] for row in first["sample"]} == {"empty", "small", "medium", "large"}


def test_sampling_is_independent_of_gt_fields(tmp_path):
    path = _write_synthetic_frame(tmp_path)
    first = pilot.select(path, seed=5)
    document = json.loads(path.read_text())
    for row in document["cases"]:
        row["gt_readiness"] = {"accepted": 99, "status": "changed"}
    path.write_text(json.dumps(document))
    second = pilot.select(path, seed=5)
    assert [(row["case_id"], row["stratum"], row["sample_role"]) for row in first["sample"]] == [
        (row["case_id"], row["stratum"], row["sample_role"]) for row in second["sample"]]


def test_frozen_prepared_hash_mismatch_is_rejected(tmp_path):
    path = _write_synthetic_frame(tmp_path, tamper_bundle=True)
    with pytest.raises(ValueError, match="Prepared bundle hash mismatch"):
        pilot.select(path, seed=5)


def test_seed_changes_the_random_draw(tmp_path):
    path = _write_synthetic_frame(tmp_path)
    a = pilot.select(path, seed=1)
    b = pilot.select(path, seed=2)
    assert [row["case_id"] for row in a["sample"]] != [row["case_id"] for row in b["sample"]]
