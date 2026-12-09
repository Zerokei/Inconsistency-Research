from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile

import pytest


MODULE_PATH = Path(__file__).with_name("detector_result_compat_v1.py")
SPEC = importlib.util.spec_from_file_location("detector_result_compat_v1", MODULE_PATH)
compat = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(compat)

RUNS = MODULE_PATH.parents[1] / "runs"
REAL = {
    "root-a696d76463ae2aae6e08": "20261030T024311Z-detect-all-v1",
    "root-dea6ebbad4d8ad500a74": "20261030T024311Z-detect-all-v1",
    "root-f3fd7a46ac6108f4c965": "20261030T054223Z-detect-retry-v2",
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _original(root_id: str) -> Path:
    path = RUNS / REAL[root_id] / "roots" / root_id / "detect/output/result.json"
    assert path.is_file()
    return path


def _copy_case(source: Path, base: Path, *, copy_responses: bool = True) -> Path:
    root_id = source.parents[2].name
    dest = base / "runs" / root_id / "detect/output/result.json"
    dest.parent.mkdir(parents=True)
    shutil.copyfile(source, dest)
    if copy_responses:
        shutil.copytree(source.parent / "calls", dest.parent / "calls")
    return dest


@pytest.mark.parametrize("root_id", list(REAL))
def test_exact_three_real_parser_cases_are_projected_without_touching_sources(root_id, tmp_path):
    source = _original(root_id)
    original_bytes = source.read_bytes()
    result = compat.load_effective_result(source)
    issue_contract = compat.ALLOWED_CASES[root_id]["contract"]
    before = json.loads(original_bytes)
    after = result
    assert source.read_bytes() == original_bytes
    assert after["issues"] == []
    patched = next(row for row in after["contracts"] if row["contract"] == issue_contract)
    assert patched["parsed_sinks"] == "no sinks"
    assert patched["taint_report"] == next(row for row in before["contracts"]
                                           if row["contract"] == issue_contract)["taint_report"]
    for row in before["contracts"]:
        if row["contract"] != issue_contract:
            assert next(item for item in after["contracts"] if item["contract"] == row["contract"]) == row


def test_inline_marker_is_allowed_but_canonical_newline_is_not():
    compat._validate_sink_evidence("Reasoning before the conclusion.\n--Sink--: no sinks")
    with pytest.raises(compat.CompatibilityError, match="Canonical newline"):
        compat._validate_sink_evidence("Reasoning before the conclusion.\n--Sink--:\nno sinks")
    with pytest.raises(compat.CompatibilityError):
        compat._validate_sink_evidence("--Sink--: no sinks\nadditional conclusion")


def test_unknown_identity_or_content_is_not_a_general_no_sinks_exemption(tmp_path):
    source = _original("root-a696d76463ae2aae6e08")
    copied = _copy_case(source, tmp_path)
    result = json.loads(copied.read_text())
    result["issues"][0]["contract"] = "OtherContract"
    copied.write_text(json.dumps(result))
    with pytest.raises(compat.CompatibilityError, match="allowlist"):
        compat.load_effective_result(copied)

    copied = _copy_case(source, tmp_path / "content")
    sink_call = next(c for c in json.loads(copied.read_text())["calls"] if c["contract"] == "NukeFund" and c["stage"] == "sink")
    response = copied.parent / "calls" / f"{sink_call['number']:04d}.response.json"
    doc = json.loads(response.read_text())
    doc["choices"][0]["message"]["content"] += "\n--Sink--: no sinks"
    response.write_text(json.dumps(doc))
    with pytest.raises(compat.CompatibilityError):
        compat.load_effective_result(copied)


@pytest.mark.parametrize("mutation", ["incomplete", "multiple_calls", "taint_mismatch", "missing_response"])
def test_incomplete_conflicting_or_unverifiable_evidence_is_rejected(tmp_path, mutation):
    source = _original("root-a696d76463ae2aae6e08")
    copied = _copy_case(source, tmp_path, copy_responses=mutation != "missing_response")
    result = json.loads(copied.read_text())
    if mutation == "incomplete":
        result["status"] = "failed"
    elif mutation == "multiple_calls":
        result["calls"].append(copy.deepcopy(next(c for c in result["calls"] if c["contract"] == "NukeFund" and c["stage"] == "sink")))
    elif mutation == "taint_mismatch":
        next(c for c in result["contracts"] if c["contract"] == "NukeFund")["taint_report"] += " "
    copied.write_text(json.dumps(result))
    with pytest.raises(compat.CompatibilityError):
        compat.load_effective_result(copied)


def test_resolution_file_is_exclusive_and_contains_response_hashes(tmp_path):
    source = _original("root-dea6ebbad4d8ad500a74")
    audit = tmp_path / "resolution.json"
    effective = compat.load_effective_result(source, resolution_path=audit)
    saved = json.loads(audit.read_text())
    assert effective["issues"] == []
    assert saved["resolutions"][0]["responses"]["sink"]["content_sha256"] == compat.ALLOWED_CASES[
        "root-dea6ebbad4d8ad500a74"]["sink_sha256"]
    with pytest.raises(FileExistsError):
        compat.load_effective_result(source, resolution_path=audit)


def _ref(path: Path) -> dict:
    return {"path": str(path), "exists": True, "sha256": _sha(path), "bytes": path.stat().st_size}


def _summary_for_prepare(tmp_path: Path) -> Path:
    rows = []
    parent_roots: dict[str, list[dict]] = {"first": [], "retry": []}
    for root_id in REAL:
        source = _original(root_id)
        root_copy = _copy_case(source, tmp_path / "case-copies")
        doc = json.loads(root_copy.read_text())
        target_contract = compat.ALLOWED_CASES[root_id]["contract"]
        call_rows = []
        for call in doc["calls"]:
            if call.get("contract") != target_contract or call.get("stage") not in ("sink", "taint"):
                continue
            response = root_copy.parent / "calls" / f"{call['number']:04d}.response.json"
            call_rows.append({"number": call["number"], "contract": target_contract, "stage": call["stage"],
                              "artifacts": {"response.json": _ref(response)}})
        raw_root = {"root_id": root_id, "artifacts": {"detect_result": _ref(root_copy)}, "calls": call_rows}
        parent_roots["retry" if root_id == "root-f3fd7a46ac6108f4c965" else "first"].append(raw_root)
        # Copy-to-fixture preserves exact result bytes and the response directory.
        selected = {"status": "completed", "status_class": "success",
                    "artifact_lineage": {"detect_result": _ref(root_copy)}}
        if root_id == "root-f3fd7a46ac6108f4c965":
            rows.append({"root_id": root_id, "sample_id": f"sample-{root_id}",
                         "first_attempt": {"status": "failed", "status_class": "failure", "artifact_lineage": {}},
                         "retry_attempt": selected})
        else:
            rows.append({"root_id": root_id, "sample_id": f"sample-{root_id}",
                         "first_attempt": selected, "retry_attempt": None})
    no_candidate_evidence = tmp_path / "preflight-empty.json"
    no_candidate_evidence.write_text('{"status":"preflight_no_model_candidates"}\n')
    for i in range(compat.EXPECTED_ROOTS - len(rows)):
        root_id = f"root-synthetic-{i:03d}"
        rows.append({"root_id": root_id, "sample_id": f"sample-synthetic-{i:03d}",
                     "first_attempt": {"status": "preflight_no_model_candidates", "status_class": "no_candidates",
                                       "artifact_lineage": {"preflight_result": _ref(no_candidate_evidence)}},
                     "retry_attempt": None})
    parent_paths = {}
    for name in ("first", "retry"):
        parent_path = tmp_path / f"{name}-raw-summary.json"
        parent_path.write_text(json.dumps({"case_results_host_only": [{"roots": parent_roots[name]}]}))
        parent_paths[f"{name}_summary"] = _ref(parent_path)
    summary = {"purpose": "Operational-only merge of first-attempt and retry statuses; no vulnerability judgement or TP/FP/FN metrics.",
               "inputs": {**parent_paths, "first_plan": {"sha256": "a" * 64}, "retry_plan": {"sha256": "b" * 64}},
               "roots": rows}
    path = tmp_path / "merged-summary.json"
    path.write_text(json.dumps(summary))
    return path


def test_prepare_and_verify_replay_three_patches_and_preserve_no_candidates(tmp_path):
    summary = _summary_for_prepare(tmp_path)
    output = tmp_path / "projection"
    compat.prepare(summary, output)
    verified = compat.verify(output)
    assert verified == {"status": "verified", "root_count": 173, "derived_result_count": 3, "model_calls": 0}
    index = json.loads((output / "index.json").read_text())
    assert len(index["roots"]) == 173
    projected = [row for row in index["roots"] if row["effective_result"]["kind"] == "derived_compatibility_result"]
    assert len(projected) == 3
    no_candidates = next(row for row in index["roots"] if row["status_class"] == "no_candidates")
    assert no_candidates["effective_result"]["kind"] == "no_candidates_evidence"
    derived = output / projected[0]["effective_result"]["path"]
    doc = json.loads(derived.read_text())
    assert len(doc["contracts"]) > 1
    assert doc["issues"] == []


def test_verify_detects_derived_hash_tampering(tmp_path):
    summary = _summary_for_prepare(tmp_path)
    output = tmp_path / "projection"
    compat.prepare(summary, output)
    index = json.loads((output / "index.json").read_text())
    path = output / next(row["effective_result"]["path"] for row in index["roots"]
                         if row["effective_result"]["kind"] == "derived_compatibility_result")
    path.write_text(path.read_text() + " ")
    with pytest.raises(compat.CompatibilityError):
        compat.verify(output)


def test_verify_rejects_changed_response_wrapper_even_when_content_is_identical(tmp_path):
    summary = _summary_for_prepare(tmp_path)
    output = tmp_path / "projection"
    compat.prepare(summary, output)
    index = json.loads((output / "index.json").read_text())
    patched = next(row for row in index["roots"]
                   if row["effective_result"]["kind"] == "derived_compatibility_result")
    response_ref = patched["resolutions"][0]["responses"]["sink"]
    response_path = Path(response_ref["path"])
    response = json.loads(response_path.read_text())
    response["id"] += "-tampered"
    response_path.write_text(json.dumps(response))
    with pytest.raises(compat.CompatibilityError, match="allowlist"):
        compat.verify(output)


def test_prepare_requires_exactly_the_three_approved_resolutions(tmp_path):
    summary_path = _summary_for_prepare(tmp_path)
    summary = json.loads(summary_path.read_text())
    row = next(row for row in summary["roots"] if row["root_id"] == "root-f3fd7a46ac6108f4c965")
    row["retry_attempt"] = {"status": "preflight_no_model_candidates", "status_class": "no_candidates",
                            "artifact_lineage": {"preflight_result": _ref(tmp_path / "preflight-empty.json")}}
    summary_path.write_text(json.dumps(summary))
    with pytest.raises(compat.CompatibilityError, match="three approved roots"):
        compat.prepare(summary_path, tmp_path / "projection")
