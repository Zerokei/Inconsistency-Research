"""V8 Judge input adapter for compact case metadata v2 records.

This module reads the current dataset only during capture. Verification uses
the embedded, hash-checked snapshot and never consults the mutable dataset.
It intentionally does not import the legacy GT description builder.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import tempfile
from typing import Any

import llm_judge as legacy

EXPERIMENT = legacy.EXPERIMENT
TOOLS = Path(__file__).resolve().parent
CONTRACT_PATH = Path(__file__).resolve().parents[3] / "misc/dataset-workbench/evaluation_references.py"
METADATA_CONTRACT_PATH = Path(__file__).resolve().parents[3] / "misc/dataset-workbench/case_metadata.py"
HELPER_FILENAME = "evaluation_reference_contract_v1.py"
METADATA_HELPER_FILENAME = "case_metadata.py"
ALLOWED_REVIEW_STATUSES = {"source_checked", "human_reviewed"}
SNAPSHOT_SCHEMA_VERSION = 2
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _contract(helper_dir: Path | None = None):
    candidates = ([helper_dir / HELPER_FILENAME] if helper_dir is not None else
                  [TOOLS / "judge_v8_helpers" / HELPER_FILENAME])
    candidates.append(CONTRACT_PATH)
    path = next((item for item in candidates if item.is_file()), None)
    _require(path is not None, f"Missing frozen evaluation-reference contract: {HELPER_FILENAME}")
    spec = importlib.util.spec_from_file_location("evaluation_reference_contract_v1", path)
    _require(spec is not None and spec.loader is not None, "Cannot load evaluation-reference contract")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _metadata_contract(helper_dir: Path | None = None):
    candidates = ([helper_dir / METADATA_HELPER_FILENAME] if helper_dir is not None else [])
    candidates.extend([TOOLS / "judge_v8_helpers" / METADATA_HELPER_FILENAME, METADATA_CONTRACT_PATH])
    path = next((item for item in candidates if item.is_file()), None)
    _require(path is not None, f"Missing frozen case-metadata contract: {METADATA_HELPER_FILENAME}")
    spec = importlib.util.spec_from_file_location("case_metadata_v2", path)
    _require(spec is not None and spec.loader is not None, "Cannot load case-metadata contract")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_detector_bundle(run: Path, experiment: Path = legacy.EXPERIMENT) -> dict:
    """Load a completed detector run and its exact source/report snapshots.

    The old dataset snapshot is used only to validate detector input identity;
    no old summary/reason is converted into a Judge reference.
    """
    run = run.resolve()
    manifest_path = run / "manifest.json"
    result_path = run / "output/result.json"
    manifest, result = _read_json(manifest_path), _read_json(result_path)
    host = _read_json(run / "host-status.json")
    _require(manifest["mode"] == result["mode"] == "detect", "Preflight is not a detection result")
    _require(host["status"] == result["status"] == "completed" and host["exit_code"] == 0,
             "Failed/incomplete detection cannot be scored as a normal negative")
    _require(not result.get("issues"), "Detector issues require resolution before normal scoring")

    snapshot_path = experiment / "evaluation/dataset-manifest.snapshot.json"
    snapshot_hash = legacy.digest(snapshot_path)
    _require(snapshot_hash == manifest["dataset_manifest_sha256"], "Detector snapshot mismatch")
    old_snapshot = _read_json(snapshot_path)
    case_id = manifest["case_id"]
    registered = [row for row in old_snapshot["cases"] if row.get("case_id") == case_id]
    _require(len(registered) == 1 and registered[0].get("status") == "classified"
             and registered[0].get("directory") == f"datasets/test_cases/{case_id}",
             "Case must be a classified member of the frozen test_cases snapshot")

    index_path = experiment / "inputs/source-index.json"
    _require(legacy.digest(index_path) == manifest["source_index_sha256"], "Frozen source index mismatch")
    index = _read_json(index_path)
    _require(index["dataset_manifest_sha256"] == snapshot_hash, "Source index/dataset snapshot mismatch")
    indexed_rows = [item for item in index["cases"] if item.get("case_id") == case_id]
    _require(len(indexed_rows) == 1, "Source index case identity is missing or ambiguous")
    eligible = {row["path"]: row for row in indexed_rows[0]["source_files"]
                if row.get("input_disposition") == "protocol_source"}
    sources: list[dict] = []
    seen_source_paths: set[str] = set()
    source_filesystem_paths: set[Path] = set()
    case_prefix = f"datasets/test_cases/{case_id}/buggy/"
    for entry in manifest.get("sources", []):
        source_path = entry.get("path")
        _require(isinstance(source_path, str) and source_path in eligible,
                 "Detector source is not an eligible frozen protocol source")
        _require(entry.get("sha256") == eligible[source_path].get("sha256"),
                 "Detector source hash differs from frozen source index")
        _require(source_path.startswith(case_prefix), "Detector source is outside this case's buggy directory")
        relative = PurePosixPath(source_path[len(case_prefix):])
        _require(relative.as_posix() == source_path[len(case_prefix):] and not relative.is_absolute()
                 and ".." not in relative.parts and bool(relative.parts), "Invalid detector source path")
        path = (run / "input" / relative.as_posix()).resolve()
        path.relative_to((run / "input").resolve())
        _require(path not in source_filesystem_paths and _sha(path.read_bytes()) == entry["sha256"],
                 "Detector source hash mismatch or duplicate")
        source_filesystem_paths.add(path)
        relative_name = relative.as_posix()
        _require(relative_name not in seen_source_paths, "Ambiguous detector source path")
        seen_source_paths.add(relative_name)
        sources.append({"path": relative_name, "sha256": entry["sha256"],
                        "text": path.read_bytes().decode("utf-8")})
    _require(bool(sources), "Missing detector source snapshot")
    actual_input_files = {path.resolve() for path in (run / "input").rglob("*") if path.is_file()}
    _require(actual_input_files == source_filesystem_paths,
             "Unregistered files in detector source snapshot")

    blocks = []
    for contract in result["contracts"]:
        taint = contract.get("taint_report", "")
        if taint:
            calls = [call for call in result["calls"]
                     if call["contract"] == contract["contract"] and call["stage"] == "taint"]
            _require(len(calls) == 1 and calls[0]["status"] == "completed",
                     "Missing completed Taint response")
            number = calls[0]["number"]
            _require(type(number) is int and number > 0, "Invalid detector call number")
            response_path = run / "output/calls" / f"{number:04d}.response.json"
            response = _read_json(response_path)
            _require(response["choices"][0]["message"]["content"] == taint,
                     "Final report differs from saved model response")
            blocks.append({"id": f"B-{len(blocks) + 1}", "contract": contract["contract"],
                           "kind": "taint_final", "text": taint})
        if contract.get("tx_origin_reports"):
            tx = "--Tx.origin Vulnerability--:\n" + "".join(
                f"{{Function: {name}, Explanation: Uses tx.origin as condition.}}\n"
                for name in contract["tx_origin_reports"])
            blocks.append({"id": f"B-{len(blocks) + 1}", "contract": contract["contract"],
                           "kind": "tx_origin_final", "text": tx})

    return {
        "schema_version": 1, "case_id": case_id, "detector_run_id": manifest["run_id"],
        "report_blocks": blocks, "sources": sources,
        "references": [], "reference_registry": [],
        "gt_readiness": {"status": "not_ready", "total": 0, "accepted": 0, "withheld": 0,
                         "accepted_review_statuses": []},
        "neutral_context": f"Solidity compiler version used by the detector: {manifest['compiler_version']}.",
        "provenance": {
            "detector_run_path": str(run), "detector_manifest_sha256": legacy.digest(manifest_path),
            "detector_result_sha256": legacy.digest(result_path),
            "dataset_manifest_sha256": snapshot_hash, "source_index_sha256": legacy.digest(index_path),
            "detector_source_identity": [{"path": source["path"], "sha256": source["sha256"]}
                                          for source in sources],
            "blind_evaluation": False,
        },
    }


def _validated_statuses(accepted_review_statuses: list[str]) -> list[str]:
    _require(isinstance(accepted_review_statuses, list), "accepted_review_statuses must be explicit list")
    _require(len(accepted_review_statuses) == len(set(accepted_review_statuses)),
             "accepted_review_statuses contains duplicates")
    _require(set(accepted_review_statuses) <= ALLOWED_REVIEW_STATUSES,
             "accepted_review_statuses may contain only source_checked/human_reviewed")
    return sorted(accepted_review_statuses)


def _case_manifest(document: dict, case_id: str) -> dict:
    cases = document.get("cases")
    _require(isinstance(cases, list), "dataset manifest cases must be a list")
    matches = [row for row in cases if isinstance(row, dict) and row.get("case_id") == case_id]
    _require(len(matches) == 1, "Current dataset manifest case identity is missing or ambiguous")
    row = matches[0]
    _require(row.get("status") == "classified"
             and row.get("directory") == f"datasets/test_cases/{case_id}",
             "Evaluation references are accepted only for classified test_cases")
    return row


def _canonical_case_json_path(row: dict, case_id: str) -> str:
    expected = f"datasets/test_cases/{case_id}/description/case.json"
    _require(row.get("case_json") == expected,
             "Manifest case_json path is not the canonical target case path")
    for alias in ("metadata_path",):
        if alias in row:
            _require(row[alias] == expected, f"Manifest {alias} alias disagrees with canonical case_json path")
    if "case_json_sha256" in row and "metadata_sha256" in row:
        _require(row["case_json_sha256"] == row["metadata_sha256"],
                 "Manifest case_json_sha256/metadata_sha256 aliases disagree")
    return expected


def _validate_embedded_reference(case_id: str, case_json: dict, manifest_row: dict,
                                  frozen_files: dict[str, str], contract: Any) -> dict:
    reference = case_json.get("evaluation_reference")
    _require(isinstance(reference, dict), "Missing evaluation_reference; no legacy summary/reason fallback")
    case_dir = PurePosixPath(manifest_row["directory"])
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / case_id
        for relpath, text in frozen_files.items():
            path = PurePosixPath(relpath)
            _require(not path.is_absolute() and ".." not in path.parts and path.as_posix() == relpath,
                     "Invalid frozen reference path")
            target = root / path.as_posix()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8"))
        registered_sources = {}
        for source in manifest_row.get("source_files", []):
            global_path = source.get("path")
            _require(isinstance(global_path, str) and global_path.startswith(str(case_dir) + "/"),
                     "Manifest source path escapes case directory")
            relative = global_path[len(str(case_dir) + "/"):]
            registered_sources[relative] = source.get("sha256")
        errors = contract.validate_reference(root, reference, registered_sources)
    _require(not errors, "Invalid evaluation_reference: " + "; ".join(errors))
    return reference


def _project_reference(finding: dict, detector_sources: dict[str, dict], contract: Any) -> tuple[dict, list[str]]:
    projected = contract.judge_projection(finding)
    mismatch: list[str] = []
    for scoped in finding["source_scope"]["files"]:
        path = scoped["path"]
        if path.startswith("buggy/"):
            detector_path = path[len("buggy/"):]
            actual = detector_sources.get(detector_path)
            if actual is not None and scoped["sha256"] != actual["sha256"]:
                mismatch.append(f"scope_conflict: detector input has a different SHA-256 for {detector_path}")
    # Judge locations/source evidence/bindings must point at the detector's exact
    # frozen input path. The dataset's case-relative path includes the prefix.
    path_fields = []
    for location in projected["structured_context"]["locations"]:
        path_fields.append((location, "path", "location"))
    for evidence in projected["structured_context"]["evidence"]:
        if evidence.get("kind") == "source":
            path_fields.append((evidence, "path", "source evidence"))
    for binding in projected["structured_context"].get("bindings", []):
        path_fields.append((binding, "path", "binding"))
    for row, key, label in path_fields:
        original = row.get(key)
        if not isinstance(original, str) or not original.startswith("buggy/"):
            mismatch.append(f"{label} path is not under buggy/: {original}")
            continue
        detector_path = original[len("buggy/"):]
        if detector_path not in detector_sources:
            mismatch.append(f"{label} path is absent from detector input: {detector_path}")
            continue
        row[key] = detector_path
    return projected, mismatch


def _build_from_snapshot(bundle: dict, snapshot_document: dict, accepted: list[str], contract: Any,
                         metadata_contract: Any) -> dict:
    _require(snapshot_document.get("schema_version") == SNAPSHOT_SCHEMA_VERSION,
             "Unsupported reference snapshot schema")
    ds = snapshot_document.get("dataset_manifest")
    _require(isinstance(ds, dict), "Snapshot is missing dataset_manifest")
    ds_text = ds.get("text")
    _require(isinstance(ds_text, str) and _sha(ds_text.encode("utf-8")) == ds.get("sha256"),
             "Frozen dataset manifest SHA-256 mismatch")
    dataset_manifest = json.loads(ds_text)
    case_id = bundle.get("case_id")
    _require(case_id == snapshot_document.get("case_id"), "Reference snapshot case_id mismatch")
    row = _case_manifest(dataset_manifest, case_id)
    canonical_metadata_path = _canonical_case_json_path(row, case_id)
    metadata = snapshot_document.get("case_json")
    _require(isinstance(metadata, dict), "Snapshot is missing target case.json")
    metadata_text = metadata.get("text")
    _require(isinstance(metadata_text, str) and _sha(metadata_text.encode("utf-8")) == metadata.get("sha256"),
             "Frozen target case.json SHA-256 mismatch")
    _require(metadata.get("path") == canonical_metadata_path, "case.json path differs from manifest")
    expected_metadata_hash = row.get("case_json_sha256", row.get("metadata_sha256"))
    _require(isinstance(expected_metadata_hash, str) and metadata["sha256"] == expected_metadata_hash,
             "Target case.json hash differs from dataset manifest")
    if "metadata_sha256" in row:
        _require(metadata["sha256"] == row["metadata_sha256"],
                 "Target case.json hash differs from manifest metadata_sha256 alias")
    compact_metadata = json.loads(metadata_text)
    _require(compact_metadata.get("case_id") == case_id, "Target case.json case_id differs from detector case")
    _require(compact_metadata.get("metadata_schema_version") == 2,
             "V8 requires compact metadata schema version 2")
    expected_details = set(metadata_contract.detail_paths(compact_metadata).values())
    detail_rows = snapshot_document.get("metadata_details")
    _require(isinstance(detail_rows, list), "Snapshot is missing metadata detail assets")
    metadata_details: dict[str, str] = {}
    for item in detail_rows:
        _require(isinstance(item, dict), "Metadata detail entry must be an object")
        path, text = item.get("path"), item.get("text")
        _require(isinstance(path, str) and isinstance(text, str), "Metadata detail path/text invalid")
        posix = PurePosixPath(path)
        _require(not posix.is_absolute() and ".." not in posix.parts and posix.as_posix() == path
                 and path.startswith("assets/"), "Metadata detail path is unsafe or outside description/assets")
        _require(path not in metadata_details, "Duplicate/ambiguous metadata detail path")
        _require(SHA256_RE.fullmatch(item.get("sha256", "")) is not None
                 and _sha(text.encode("utf-8")) == item["sha256"], f"Metadata detail hash mismatch: {path}")
        _require(type(item.get("bytes")) is int and item["bytes"] == len(text.encode("utf-8")),
                 f"Metadata detail byte count mismatch: {path}")
        metadata_details[path] = text
    _require(set(metadata_details) == expected_details,
             "Snapshot metadata detail inventory differs from compact metadata pointers")
    declared_assets = row.get("assets", [])
    _require(isinstance(declared_assets, list), "Manifest assets must be a list")
    declared_by_description_path = {}
    case_prefix = row["directory"] + "/description/"
    for item in declared_assets:
        if isinstance(item, dict) and isinstance(item.get("path"), str) and item["path"].startswith(case_prefix):
            _require(item["path"][len(case_prefix):] not in declared_by_description_path,
                     "Duplicate metadata detail asset registration")
            declared_by_description_path[item["path"][len(case_prefix):]] = item
    _require(set(metadata_details) <= set(declared_by_description_path),
             "Metadata detail is absent from manifest asset registry")
    for path, text in metadata_details.items():
        record = declared_by_description_path[path]
        raw = text.encode("utf-8")
        _require(record.get("sha256") == _sha(raw) and record.get("bytes") == len(raw),
                 "Metadata detail hash/bytes differ from manifest asset registry: " + path)
    with tempfile.TemporaryDirectory(prefix="actaint-v8-metadata-") as temporary:
        case_root = Path(temporary) / row["directory"]
        description_root = case_root / "description"
        description_root.mkdir(parents=True)
        for path, text in metadata_details.items():
            target = (description_root / path).resolve()
            target.relative_to(description_root.resolve())
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        expanded = metadata_contract.expand_metadata(compact_metadata, case_root, row)
    reference = expanded.get("evaluation_reference")
    _require(isinstance(reference, dict), "Missing evaluation_reference details; no legacy fallback")
    _require(row.get("evaluation_reference") == contract.summary(reference),
             "Manifest evaluation_reference summary is stale or inconsistent")
    frozen_rows = snapshot_document.get("frozen_files")
    _require(isinstance(frozen_rows, list) and bool(frozen_rows), "Snapshot has no frozen reference files")
    frozen_files: dict[str, str] = {}
    for item in frozen_rows:
        _require(isinstance(item, dict), "Frozen file entry must be an object")
        path, text = item.get("path"), item.get("text")
        _require(isinstance(path, str) and isinstance(text, str), "Frozen file path/text invalid")
        posix = PurePosixPath(path)
        _require(not posix.is_absolute() and ".." not in posix.parts and posix.as_posix() == path,
                 "Frozen file path is unsafe or ambiguous")
        _require(path not in frozen_files, "Duplicate/ambiguous frozen file path")
        _require(SHA256_RE.fullmatch(item.get("sha256", "")) is not None
                 and _sha(text.encode("utf-8")) == item["sha256"], f"Frozen file hash mismatch: {path}")
        frozen_files[path] = text
    reference = _validate_embedded_reference(case_id, expanded, row, frozen_files, contract)
    detector_sources = {}
    for source in bundle.get("sources", []):
        _require(source.get("path") not in detector_sources, "Duplicate/ambiguous detector source path")
        actual_sha = _sha(source["text"].encode("utf-8"))
        _require(actual_sha == source.get("sha256"), "Detector source snapshot hash mismatch")
        detector_sources[source["path"]] = source

    registry = []
    accepted_findings = []
    accepted_set = set(accepted)
    for finding in reference["findings"]:
        status = finding["review"]["status"]
        projection, scope_errors = _project_reference(finding, detector_sources, contract)
        admitted = status in accepted_set and not scope_errors
        if admitted:
            accepted_findings.append(projection)
        reasons = []
        if status not in accepted_set:
            reasons.append("review_status_not_accepted")
        reasons.extend("scope_mismatch: " + problem for problem in scope_errors)
        review = finding["review"]
        registry.append({"id": finding["id"], "schema_version": reference["schema_version"],
                         "revision": reference["revision"], "review_status": status,
                         "review_type": review["review_type"], "reviewer": review["reviewer"],
                         "reviewed_at": review["reviewed_at"],
                         "reviewed_content_sha256": review["reviewed_content_sha256"],
                         "finding_sha256": contract.digest(finding), "admitted": admitted,
                         "withheld_reasons": reasons})
    total, accepted_count = len(registry), len(accepted_findings)
    readiness_status = "ready" if total > 0 and accepted_count == total else (
        "partial" if accepted_count else "not_ready")
    readiness = {"status": readiness_status, "total": total, "accepted": accepted_count,
                 "withheld": total - accepted_count, "accepted_review_statuses": list(accepted)}
    detector_identity = snapshot_document.get("detector_identity")
    _require(isinstance(detector_identity, dict), "Snapshot missing detector identity")
    current_identity = {"detector_run_id": bundle.get("detector_run_id"),
                        "detector_manifest_sha256": bundle.get("provenance", {}).get("detector_manifest_sha256"),
                        "detector_result_sha256": bundle.get("provenance", {}).get("detector_result_sha256"),
                        "source_index_sha256": bundle.get("provenance", {}).get("source_index_sha256"),
                        "sources": [{"path": row["path"], "sha256": row["sha256"]}
                                    for row in bundle.get("sources", [])]}
    _require(detector_identity == current_identity, "Frozen snapshot is bound to a different detector run/input")
    provenance = {"evaluation_dataset_manifest_sha256": ds["sha256"],
                  "evaluation_case_json_sha256": metadata["sha256"],
                  "evaluation_metadata_detail_sha256": {path: _sha(text.encode("utf-8"))
                                                         for path, text in sorted(metadata_details.items())},
                  "evaluation_reference_sha256": contract.digest(reference),
                  "evaluation_reference_schema_version": reference["schema_version"],
                  "evaluation_reference_revision": reference["revision"],
                  "evaluation_reference_finding_hashes": {f["id"]: contract.digest(f) for f in reference["findings"]}}
    neutral = {key: row[key] for key in ("case_id", "directory", "project", "dataset", "audit", "status")
               if key in row}
    out = deepcopy(bundle)
    out["references"] = accepted_findings
    out["reference_registry"] = registry
    out["gt_readiness"] = readiness
    out["provenance"].update(provenance)
    return out


def capture_references(bundle: dict, dataset_manifest: Path,
                       accepted_review_statuses: list[str]) -> tuple[dict, dict]:
    """Capture and project current canonical references; never use legacy GT text."""
    accepted = _validated_statuses(accepted_review_statuses)
    manifest_path = dataset_manifest.resolve()
    manifest_bytes = manifest_path.read_bytes()
    manifest_text = manifest_bytes.decode("utf-8")
    manifest = json.loads(manifest_text)
    row = _case_manifest(manifest, bundle.get("case_id"))
    canonical_metadata_path = _canonical_case_json_path(row, bundle.get("case_id"))
    root = (manifest_path.parent.parent if manifest_path.parent.name == "datasets"
            else Path(__file__).resolve().parents[3])
    metadata_path = root / canonical_metadata_path
    metadata_bytes = metadata_path.read_bytes()
    metadata = json.loads(metadata_bytes.decode("utf-8"))
    metadata_module = _metadata_contract()
    _require(metadata.get("metadata_schema_version") == 2,
             "V8 requires compact metadata schema version 2")
    expanded = metadata_module.expand_metadata(metadata, root / row["directory"], row)
    reference = expanded.get("evaluation_reference")
    _require(isinstance(reference, dict), "Missing evaluation_reference details; no legacy fallback")
    metadata_detail_paths = {value for value in (
        metadata.get("source_records"), metadata.get("fixed_version"),
        (metadata.get("evaluation_reference") or {}).get("details")
    ) if isinstance(value, str)}
    metadata_detail_rows = []
    description_root = root / row["directory"] / "description"
    declared_assets = {item.get("path"): item for item in row.get("assets", []) if isinstance(item, dict)}
    for relative in sorted(metadata_detail_paths):
        posix = PurePosixPath(relative)
        _require(not posix.is_absolute() and ".." not in posix.parts and posix.as_posix() == relative
                 and relative.startswith("assets/"), "Unsafe metadata detail path")
        path = (description_root / relative).resolve()
        path.relative_to(description_root.resolve())
        raw = path.read_bytes()
        record = declared_assets.get(row["directory"] + "/description/" + relative)
        _require(record is not None and record.get("sha256") == _sha(raw)
                 and record.get("bytes") == len(raw),
                 "Metadata detail is not hash-bound by manifest assets: " + relative)
        metadata_detail_rows.append({"path": relative, "sha256": _sha(raw),
                                     "bytes": len(raw), "text": raw.decode("utf-8")})
    frozen_paths: set[str] = set()
    for finding in reference.get("findings", []):
        scope = finding.get("source_scope", {})
        frozen_paths.update(file.get("path", "") for file in scope.get("files", []))
        frozen_paths.update(loc.get("path", "") for loc in finding.get("locations", []))
        frozen_paths.update(ev.get("path", "") for ev in finding.get("evidence", []))
        frozen_paths.update(binding.get("path", "") for binding in scope.get("bindings", []))
    frozen_paths.discard("")
    frozen_rows = []
    case_dir = root / row["directory"]
    for relative in sorted(frozen_paths):
        posix = PurePosixPath(relative)
        _require(not posix.is_absolute() and ".." not in posix.parts and posix.as_posix() == relative,
                 "Unsafe/ambiguous path in evaluation_reference")
        path = (case_dir / relative).resolve()
        path.relative_to(case_dir.resolve())
        content = path.read_bytes()
        text = content.decode("utf-8")
        frozen_rows.append({"path": relative, "sha256": _sha(content), "text": text})
    detector_identity = {"detector_run_id": bundle.get("detector_run_id"),
                         "detector_manifest_sha256": bundle.get("provenance", {}).get("detector_manifest_sha256"),
                         "detector_result_sha256": bundle.get("provenance", {}).get("detector_result_sha256"),
                         "source_index_sha256": bundle.get("provenance", {}).get("source_index_sha256"),
                         "sources": [{"path": item["path"], "sha256": item["sha256"]}
                                     for item in bundle.get("sources", [])]}
    snapshot = {"schema_version": SNAPSHOT_SCHEMA_VERSION, "case_id": bundle.get("case_id"),
                "accepted_review_statuses": list(accepted),
                "dataset_manifest": {"sha256": _sha(manifest_bytes), "text": manifest_text},
                "case_json": {"path": row["case_json"], "sha256": _sha(metadata_bytes),
                              "text": metadata_bytes.decode("utf-8")},
                "metadata_details": metadata_detail_rows,
                "frozen_files": frozen_rows, "detector_identity": detector_identity,
                "snapshot_case": {key: row[key] for key in
                                  ("case_id", "directory", "project", "dataset", "audit", "status") if key in row}}
    output = _build_from_snapshot(bundle, snapshot, accepted, _contract(), _metadata_contract())
    return output, snapshot


def verify_reference_snapshot(bundle: dict, snapshot_document: dict, *, helper_dir: Path | None = None) -> dict:
    """Rebuild reference projection from frozen bytes and compare exact fields."""
    accepted = _validated_statuses(snapshot_document.get("accepted_review_statuses"))
    rebuilt = _build_from_snapshot(bundle, snapshot_document, accepted, _contract(helper_dir),
                                   _metadata_contract(helper_dir))
    for key in ("references", "reference_registry", "gt_readiness"):
        _require(bundle.get(key) == rebuilt.get(key), f"Frozen bundle {key} differs from reference snapshot")
    for key, value in rebuilt["provenance"].items():
        if key.startswith("evaluation_"):
            _require(bundle.get("provenance", {}).get(key) == value,
                     f"Frozen bundle provenance {key} differs from reference snapshot")
    return rebuilt

