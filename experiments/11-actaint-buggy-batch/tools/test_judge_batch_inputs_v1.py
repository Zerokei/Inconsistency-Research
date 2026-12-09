from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import judge_batch_inputs_v1 as packer
import judge_batch_reports_v1 as reports


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_write_case_emits_v9_prepared_layout_with_exact_inventory(tmp_path, monkeypatch):
    baseline = tmp_path / "10-actaint-baseline"
    prompts = baseline / "evaluation" / "prompts"
    schemas = baseline / "evaluation" / "schemas-v9"
    prompts.mkdir(parents=True)
    schemas.mkdir(parents=True)
    (baseline / "evaluation" / "protocol-v9.json").write_text("{}")
    (baseline / "evaluation" / "calibration-examples-v2.json").write_text(
        json.dumps({"schema_version": 2, "version": "fixture", "examples": []}))
    monkeypatch.setattr(packer, "BASELINE", baseline)
    monkeypatch.setattr(packer.v9, "STAGES", {"normalize": "normalize.txt", "match": "match.txt",
        "match_lenient": "match-lenient.txt", "align": "align.txt", "screen": "screen.txt"})
    monkeypatch.setattr(packer.v9, "PROMPT_AUXILIARY", ("legacy-strict.txt", "legacy-lenient.txt", "reuse.json"))
    for name in (*packer.v9.STAGES.values(), *packer.v9.PROMPT_AUXILIARY):
        (prompts / name).write_text("frozen prompt " + name)
    for stage in packer.v9.STAGES:
        (schemas / f"{stage}.json").write_text(json.dumps({"type": "object", "stage": stage}))
    code = {}
    for name in ("llm_judge_v9.py", "judge_core_v9.py", "judge_inputs_v9.py"):
        path = tmp_path / name
        path.write_text("# frozen " + name)
        code[name] = path
    monkeypatch.setattr(packer.v9, "code_sources", lambda: code)
    monkeypatch.setattr(packer.v9, "verify_legacy_reuse", lambda _path: None)
    monkeypatch.setattr(packer, "verify_reference_snapshot", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(packer, "_validate_bundle", lambda _bundle: None)

    def verify_written_case(path):
        manifest = json.loads((path / "prepared.json").read_text())
        assert manifest["schema_version"] == 4
        actual = packer.inventory(path)
        actual.pop("prepared.json")
        assert manifest["files_sha256"] == actual
        assert manifest["status"] == "prepared_no_inference"

    monkeypatch.setattr(packer.v9, "verify_prepared", verify_written_case)
    monkeypatch.setattr(packer.v9, "review_distribution", lambda _bundle: {})
    bundle = {"case_id": "case-fixture", "sample_id": "sample-fixture", "identity": {},
              "reference_registry": [], "gt_readiness": {"status": "ready"}}
    library = {"schema_version": 2, "version": "fixture", "examples": []}
    destination = tmp_path / "case"
    packer.write_case(destination, bundle, {"fixture": True}, json.dumps(library).encode())

    assert {p.name for p in destination.iterdir()} == {
        "bundle.json", "reference-snapshot.json", "protocol.json", "calibration-examples.json",
        "prepared.json", "runner", "prompts", "schemas"}
    assert {p.name for p in (destination / "runner").iterdir()} == set(code)
    assert set(json.loads((destination / "prepared.json").read_text())["files_sha256"]) == \
        {p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file()
         and p.name != "prepared.json"}


def test_frozen_evidence_loader_detects_blob_tampering(tmp_path):
    store = tmp_path / "evidence"
    blob = b"immutable report artifact"
    blob_path = store / "blobs" / sha(blob)
    blob_path.parent.mkdir(parents=True)
    blob_path.write_bytes(blob)
    (store / "index.host-only.json").write_text(json.dumps({"schema_version": 1, "files": [
        {"path": "experiments/run/result.json", "sha256": sha(blob), "bytes": len(blob),
         "blob": "blobs/" + sha(blob)}]}))
    _, load = packer.verify_evidence(store)
    assert load("experiments/run/result.json") == blob
    blob_path.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="differs from index"):
        packer.verify_evidence(store)


@pytest.mark.parametrize("document, field, value, error", [
    ("prepared.json", "schema_version", 999, "package protocol"),
    ("index.host-only.json", "schema_version", 999, "index protocol/schema"),
    ("source-contexts.host-only.json", "schema_version", 999, "index protocol/schema"),
    ("detector-evidence.host-only.json", "host_only", False, "evidence index schema"),
    ("input-protocol.json", "screen_access_protocol_id", "actaint-screen-local-read-v1",
     "runtime/scoring protocol mismatch"),
    ("input-protocol.json", "screen_prompt_sha256", "0" * 64,
     "Frozen screen prompt differs"),
    ("runtime/11-actaint-buggy-batch/evaluation/protocol-screen-local-read-v2.json",
     "protocol_id", "tampered-screen-protocol", "runtime/scoring protocol mismatch"),
])
def test_outer_verifier_rejects_wrong_schema_and_metadata_even_for_empty_package(
        tmp_path, document, field, value, error):
    (tmp_path / "dataset-manifest.snapshot.json").write_bytes(b"frozen")
    (tmp_path / "evidence").mkdir()
    (tmp_path / "evidence" / "index.host-only.json").write_text(
        json.dumps({"schema_version": 1, "files": []}))
    (tmp_path / "index.host-only.json").write_text(json.dumps({"schema_version": 1,
        "protocol_id": packer.PROTOCOL_ID, "host_only": True, "cases": []}))
    (tmp_path / "source-contexts.host-only.json").write_text(json.dumps({"schema_version": 1,
        "protocol_id": packer.PROTOCOL_ID, "host_only": True, "cases": []}))
    (tmp_path / "detector-evidence.host-only.json").write_text(
        json.dumps({"schema_version": 1, "host_only": True, "cases": []}))
    runtime_eval = tmp_path / "runtime/11-actaint-buggy-batch/evaluation"
    runtime_eval.mkdir(parents=True)
    runtime_prompt = tmp_path / "runtime/11-actaint-buggy-batch/evaluation/prompts/screen-local-read-v2.txt"
    runtime_prompt.parent.mkdir(parents=True)
    runtime_prompt.write_text("frozen screen prompt")
    local_protocol = {"protocol_id": packer.screen_runtime.PROTOCOL_ID}
    (runtime_eval / "protocol-screen-local-read-v2.json").write_text(json.dumps(local_protocol))
    (tmp_path / "input-protocol.json").write_text(json.dumps({
        "protocol_id": packer.PROTOCOL_ID,
        "scoring_protocol_id": packer.v9.PROTOCOL_ID,
        "screen_access_protocol_id": packer.screen_runtime.PROTOCOL_ID,
        "screen_prompt_sha256": sha(runtime_prompt.read_bytes()),
        "inference_authorized": False,
    }))
    schema_version = 999 if document == "prepared.json" else 1
    manifest = {"schema_version": schema_version, "protocol_id": packer.PROTOCOL_ID,
                "status": "prepared_no_inference", "files_sha256": {}, "counts": {},
                "evaluation_dataset_manifest_sha256": sha(b"frozen"), "inference_authorized": False,
                "model_calls": 0, "judge_calls": 0}
    if document != "prepared.json":
        data_path = tmp_path / document
        data = json.loads(data_path.read_text())
        data[field] = value
        data_path.write_text(json.dumps(data))
    (tmp_path / "prepared.json").write_text(json.dumps(manifest))
    manifest["files_sha256"] = packer.inventory(tmp_path)
    manifest["files_sha256"].pop("prepared.json")
    (tmp_path / "prepared.json").write_text(json.dumps(manifest))

    with pytest.raises(ValueError, match=error):
        packer.verify_batch(tmp_path)


def _report_fixture(root_id: str, source: str, report: str):
    response = json.dumps({"choices": [{"message": {"content": report}}]}).encode()
    result = json.dumps({"issues": [], "contracts": [
        {"contract": "MainContract", "taint_report": report, "tx_origin_reports": []}]}).encode()
    result_path, response_path = f"{root_id}/result.json", f"{root_id}/response.json"
    artifacts = {result_path: result, response_path: response}
    call = {"number": 1, "contract": "MainContract", "stage": "taint", "status": "completed",
            "response_path": response_path, "response_sha256": sha(response),
            "response_bytes": len(response), "response_content_sha256": sha(report.encode())}
    root = {"root_id": root_id, "status_class": "success",
            "effective_result": {"path": result_path, "sha256": sha(result), "bytes": len(result)},
            "registered_source": {"relative_path": source}, "selected_calls": [call]}
    block = {"id": "B-1", "text": report,
             "contract": f"{root_id}::{source}::MainContract", "source": source, "root_id": root_id}
    def load(path):
        return artifacts[path]
    return root, block, load


def test_report_replay_allows_empty_no_candidate_but_rejects_dropped_report():
    result = json.dumps({"issues": [], "contracts": []}).encode()
    no_candidate = {"root_id": "root-22222222222222222222", "status_class": "no_candidates",
        "effective_result": {"path": "empty.json", "sha256": sha(result), "bytes": len(result)},
        "registered_source": {"relative_path": "src/Empty.sol"}, "selected_calls": []}
    empty_bundle = {"case_id": "fixture", "report_blocks": []}
    empty_lineage = {"case_id": "fixture", "roots": [no_candidate]}
    assert reports.verify_case_reports(empty_bundle, empty_lineage, lambda path: result)

    root, block, load = _report_fixture("root-11111111111111111111", "src/Main.sol", "final report")
    lineage = {"case_id": "fixture", "roots": [root]}
    bundle = {"case_id": "fixture", "report_blocks": [block]}
    assert reports.verify_case_reports(bundle, lineage, load)
    with pytest.raises(ValueError, match="differ from source artifacts"):
        reports.verify_case_reports({**bundle, "report_blocks": []}, lineage, load)


def test_report_replay_namespaces_repeated_contract_names_by_root():
    root_a, block_a, load_a = _report_fixture("root-11111111111111111111", "src/A.sol", "report A")
    root_b, block_b, load_b = _report_fixture("root-22222222222222222222", "src/B.sol", "report B")
    artifacts = {"root-11111111111111111111/result.json": load_a("root-11111111111111111111/result.json"),
                 "root-11111111111111111111/response.json": load_a("root-11111111111111111111/response.json"),
                 "root-22222222222222222222/result.json": load_b("root-22222222222222222222/result.json"),
                 "root-22222222222222222222/response.json": load_b("root-22222222222222222222/response.json")}
    block_b["id"] = "B-2"
    bundle = {"case_id": "fixture", "report_blocks": [block_a, block_b]}
    lineage = {"case_id": "fixture", "roots": [root_a, root_b]}
    assert reports.verify_case_reports(bundle, lineage, artifacts.__getitem__)
    assert block_a["contract"] != block_b["contract"]
    assert block_a["id"] != block_b["id"]  # Both roots emitted a local B-1; case aggregation renames them.
