import copy
from pathlib import Path
import sys

import pytest


TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import judge_batch_reports_v1 as reports  # noqa: E402


EXP = TOOLS.parent


@pytest.fixture(scope="module")
def assembled():
    return reports.assemble_cases(
        EXP / "results/sink-format-compat-v1/index.json",
        EXP / "plan.ready-v2.json",
        EXP / "prepared/20261030-v1/provenance/source-map.json",
    )


def test_full_batch_assembly_preserves_all_roots_and_reports(assembled):
    bundles = assembled["case_bundles"]
    index = assembled["source_evidence_index"]
    assert len(bundles) == 120
    assert index["root_count"] == 173
    assert index["case_count"] == 120
    assert index["selected_call_count"] == 549
    assert index["taint_report_count"] == 225
    assert index["tx_origin_report_count"] == 13
    assert index["report_block_count"] == 238
    assert len(index["roots"]) == 173
    assert len(index["files"]) > 238
    assert sum(root["status_class"] == "no_candidates" for root in index["roots"]) == 45
    assert all(case["case_complete"] and case["expected_root_count"] == len(case["roots"])
               for case in index["cases"])
    block_ids = [block["id"] for bundle in bundles for block in bundle["report_blocks"]]
    assert len(block_ids) == len(set((bundle["case_id"], block["id"])
                                     for bundle in bundles for block in bundle["report_blocks"]))
    # Empty-report cases remain complete and are not silently omitted.
    assert any(not bundle["report_blocks"] for bundle in bundles)


def test_portable_verifier_reconstructs_every_case(assembled):
    index = assembled["source_evidence_index"]
    by_case = {case["case_id"]: case for case in index["cases"]}
    loader = lambda path: (reports.ROOT / path).read_bytes()
    for bundle in assembled["case_bundles"]:
        assert reports.verify_case_reports(bundle, by_case[bundle["case_id"]], loader)


def test_portable_verifier_rejects_modified_report_text(assembled):
    bundle = copy.deepcopy(next(item for item in assembled["case_bundles"] if item["report_blocks"]))
    lineage = next(case for case in assembled["source_evidence_index"]["cases"]
                   if case["case_id"] == bundle["case_id"])
    bundle["report_blocks"][0]["text"] += " altered"
    with pytest.raises(ValueError, match="report blocks differ"):
        reports.verify_case_reports(bundle, lineage, lambda path: (reports.ROOT / path).read_bytes())


def test_portable_verifier_rejects_tampered_artifact(assembled):
    bundle = assembled["case_bundles"][0]
    lineage = next(case for case in assembled["source_evidence_index"]["cases"]
                   if case["case_id"] == bundle["case_id"])

    def tampering_loader(path):
        raw = (reports.ROOT / path).read_bytes()
        if path.endswith("index.json"):
            return raw + b" "
        return raw

    # Use a case with reports to force result/response artifact loading.
    bundle = next(item for item in assembled["case_bundles"] if item["report_blocks"])
    lineage = next(case for case in assembled["source_evidence_index"]["cases"]
                   if case["case_id"] == bundle["case_id"])

    def tamper_report_response(path):
        raw = (reports.ROOT / path).read_bytes()
        if any(call.get("response_path") == path for root in lineage["roots"]
               for call in root.get("selected_calls", [])):
            return raw + b" "
        return raw

    with pytest.raises(ValueError, match="artifact hash mismatch"):
        reports.verify_case_reports(bundle, lineage, tamper_report_response)


def test_no_candidates_are_retained_as_evidence_not_findings(assembled):
    index = assembled["source_evidence_index"]
    no_candidates = [root for root in index["roots"] if root["status_class"] == "no_candidates"]
    assert len(no_candidates) == 45
    assert all(root["status_class"] == "no_candidates"
               and root["effective_result"]["path"].endswith("preflight/output/result.json")
               and root["original_result"] is None and root["selected_calls"] == []
               for root in no_candidates)
    assert sum(len(case["roots"]) for case in index["cases"]) == 173
