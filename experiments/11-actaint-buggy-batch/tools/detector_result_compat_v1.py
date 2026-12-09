"""Offline, evidence-bound compatibility projection for three ACTaint sink parses.

This adapter repairs only the known upstream parser failure where ACTaint stores
an empty parsed_sinks field despite an explicit terminal ``--Sink--: no sinks``
response and an exact no-vulnerability Taint response. Original artifacts are
never modified. No ground truth is read.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

EXPERIMENT = Path(__file__).resolve().parents[1]
REPOSITORY = EXPERIMENT.parents[1]
SCHEMA_VERSION = 1
EXPECTED_ROOTS = 173
TARGET_ISSUE = "upstream_sink_parser_returned_empty"
INLINE_SINK_MARKER = "--Sink--: no sinks"
NO_VULNERABILITY = re.compile(r"\A--Vulnerability--:[ \t]*\nno vulnerability\Z")
# Explicit evidence allowlist: root identity, contract name and original
# detector-result/Sink/Taint content hashes. This is deliberately not a
# general-purpose interpretation of "no sinks" responses.
ALLOWED_CASES = {
    "root-a696d76463ae2aae6e08": {
        "contract": "NukeFund",
        "result_sha256": "bd6e9ba8ae50934e93c7e6e267d0eea45152e283d7a05aa0c1e02197a842e55b",
        "sink_sha256": "1b93e2325f5c8e99161e20a94f0a5419aeb4c1cd353d4d6cbd99d790c7244676",
        "sink_response_file_sha256": "18c7cedf19a3a76d5d4500288932611ff3021ae50b6918cf9f84c538b3b13e22",
        "taint_response_file_sha256": "fedabbbaf6c68aa4b914113639f392fdb65378a49c2edb526ca27815621b6ad8",
        "taint_sha256": "e3512e61a90eda99bc74b581102af53f3a0f7aafe909431ac1ca094d2620fd7d",
    },
    "root-dea6ebbad4d8ad500a74": {
        "contract": "RootPort",
        "result_sha256": "af517b99e9bb2b49592b8f80e7b82019405f90c35c8e0f01f3763a15110f15cc",
        "sink_sha256": "e6120eddc5d818e57973b45329100bacc46b2aa4f317ba2952bfc7b6e808c9c5",
        "sink_response_file_sha256": "7ec85677e3bdb961ddab38f4a780035bdf2ae14dbbd0293df3a5543fff46e2e1",
        "taint_response_file_sha256": "b19565084e4dc31ae3c21a6d89d1d32d0c24d27ddf294626ec63428aeda7e04e",
        "taint_sha256": "e3512e61a90eda99bc74b581102af53f3a0f7aafe909431ac1ca094d2620fd7d",
    },
    "root-f3fd7a46ac6108f4c965": {
        "contract": "UniswapV2ERC20",
        "result_sha256": "35a3d3c9d725242ee4699190e1981e07949d87802fdf2edfe0e1d817cd1c276b",
        "sink_sha256": "1d1626e80e10335ec1874f32f5edb550a975d802c236684849058924292af30c",
        "sink_response_file_sha256": "ffc9a55bf0e5ed6ace43015b1e5280e2a1df2402b8d60cf0ef08a720983d81e8",
        "taint_response_file_sha256": "17220813e829ee6460c9918c8d8d16033ed790b58259efbf8f523090f0921245",
        "taint_sha256": "e3512e61a90eda99bc74b581102af53f3a0f7aafe909431ac1ca094d2620fd7d",
    },
}


class CompatibilityError(ValueError):
    """Input cannot be safely projected under the narrow compatibility rule."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CompatibilityError(f"Cannot read JSON artifact: {path}") from exc


def _write_new(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def _path_from_ref(ref: Any, *, base: Path = REPOSITORY) -> Path:
    if isinstance(ref, dict):
        ref = ref.get("path")
    if not isinstance(ref, str) or not ref:
        raise CompatibilityError("Missing artifact path reference")
    path = Path(ref)
    if not path.is_absolute():
        path = base / path
    resolved = path.resolve(strict=True)
    if not resolved.is_file():
        raise CompatibilityError(f"Artifact path is not a file: {resolved}")
    return resolved


def _artifact_ref(path: Path) -> dict[str, Any]:
    resolved = path.resolve(strict=True)
    try:
        display = resolved.relative_to(REPOSITORY).as_posix()
    except ValueError:
        display = str(resolved)
    return {"path": display, "sha256": sha256_file(resolved), "bytes": resolved.stat().st_size}


def _response_text(path: Path) -> str:
    response = _read_json(path)
    choices = response.get("choices") if isinstance(response, dict) else None
    if not isinstance(choices, list) or len(choices) != 1:
        raise CompatibilityError(f"Response must contain exactly one choice: {path}")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise CompatibilityError(f"Response has no textual message content: {path}")
    return content


def _validate_sink_evidence(content: str) -> None:
    # The parser bug is specifically the same-line marker. The canonical
    # two-line form is valid upstream output and must not enter this exception.
    if re.search(r"(?m)^--Sink--:[ \t]*\n[ \t]*no sinks[ \t]*$", content):
        raise CompatibilityError("Canonical newline sink marker is not a parser-compatibility case")
    if content.count(INLINE_SINK_MARKER) != 1 or not content.rstrip().endswith(INLINE_SINK_MARKER):
        raise CompatibilityError("Sink response does not end in one unique inline no-sinks marker")


def _issue_rows(doc: dict[str, Any]) -> list[dict[str, Any]]:
    issues = doc.get("issues")
    if issues is None:
        return []
    if not isinstance(issues, list) or any(not isinstance(row, dict) for row in issues):
        raise CompatibilityError("Detector issues must be a list of objects")
    for issue in issues:
        if set(issue) != {"contract", "issue"}:
            raise CompatibilityError("Issue has unknown or missing fields")
        if issue["issue"] != TARGET_ISSUE:
            raise CompatibilityError(f"Unsupported detector issue: {issue['issue']!r}")
        if not isinstance(issue["contract"], str) or not issue["contract"]:
            raise CompatibilityError("Issue contract must be a non-empty string")
    keys = [(row["contract"], row["issue"]) for row in issues]
    if len(keys) != len(set(keys)):
        raise CompatibilityError("Duplicate detector issue")
    return issues


def _resolve_result(result_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    result_path = result_path.resolve(strict=True)
    original = _read_json(result_path)
    if not isinstance(original, dict) or original.get("mode") != "detect":
        raise CompatibilityError("Expected an ACTaint detect result object")
    if original.get("status") != "completed":
        raise CompatibilityError("Incomplete detector result cannot be compatibility-projected")
    effective = copy.deepcopy(original)
    issues = _issue_rows(original)
    audit: list[dict[str, Any]] = []
    contracts = original.get("contracts")
    calls = original.get("calls")
    if not isinstance(contracts, list) or not isinstance(calls, list):
        raise CompatibilityError("Detect result lacks contracts/calls arrays")

    for issue in issues:
        name = issue["contract"]
        root_id = result_path.parents[2].name if len(result_path.parents) > 2 else ""
        allow = ALLOWED_CASES.get(root_id)
        if allow is None or allow["contract"] != name:
            raise CompatibilityError(f"No versioned allowlist approval for {root_id}/{name}")
        if sha256_file(result_path) != allow["result_sha256"]:
            raise CompatibilityError(f"Original detector result is outside the compatibility allowlist: {root_id}")
        matching_contracts = [row for row in contracts
                              if isinstance(row, dict) and row.get("contract") == name]
        if len(matching_contracts) != 1:
            raise CompatibilityError(f"Issue contract must match exactly one result contract: {name}")
        contract = matching_contracts[0]
        if contract.get("parsed_sinks") != "":
            raise CompatibilityError(f"Parser issue is not backed by an exactly empty parsed_sinks: {name}")
        if not isinstance(contract.get("taint_report"), str):
            raise CompatibilityError(f"Missing Taint report for issue contract: {name}")

        found: dict[str, list[dict[str, Any]]] = {"sink": [], "taint": []}
        for call in calls:
            if isinstance(call, dict) and call.get("contract") == name and call.get("stage") in found:
                found[call["stage"]].append(call)
        if any(len(found[stage]) != 1 for stage in found):
            raise CompatibilityError(f"Expected exactly one Sink and one Taint call: {name}")
        call_records: dict[str, dict[str, Any]] = {}
        response_paths: dict[str, Path] = {}
        response_texts: dict[str, str] = {}
        for stage, records in found.items():
            call = records[0]
            if call.get("status") != "completed" or type(call.get("number")) is not int or call["number"] < 1:
                raise CompatibilityError(f"{stage} call is not uniquely completed: {name}")
            response_path = result_path.parent / "calls" / f"{call['number']:04d}.response.json"
            if not response_path.is_file():
                raise CompatibilityError(f"Missing saved {stage} response: {response_path}")
            call_records[stage] = call
            response_paths[stage] = response_path.resolve(strict=True)
            if sha256_file(response_paths[stage]) != allow[f"{stage}_response_file_sha256"]:
                raise CompatibilityError(f"Saved {stage} response file is outside the compatibility allowlist: {root_id}")
            response_texts[stage] = _response_text(response_path)
        if contract["taint_report"] != response_texts["taint"]:
            raise CompatibilityError(f"Taint report differs from saved Taint response: {name}")
        _validate_sink_evidence(response_texts["sink"])
        if not NO_VULNERABILITY.fullmatch(response_texts["taint"]):
            raise CompatibilityError(f"Taint response is not solely the no-vulnerability conclusion: {name}")
        if sha256_bytes(response_texts["sink"].encode("utf-8")) != allow["sink_sha256"]:
            raise CompatibilityError(f"Sink response content is outside the compatibility allowlist: {root_id}")
        if sha256_bytes(response_texts["taint"].encode("utf-8")) != allow["taint_sha256"]:
            raise CompatibilityError(f"Taint response content is outside the compatibility allowlist: {root_id}")

        effective_contracts = [row for row in effective["contracts"]
                               if isinstance(row, dict) and row.get("contract") == name]
        if len(effective_contracts) != 1:
            raise CompatibilityError(f"Effective contract became ambiguous: {name}")
        effective_contracts[0]["parsed_sinks"] = "no sinks"
        before = {"parsed_sinks": contract["parsed_sinks"], "issue": copy.deepcopy(issue)}
        effective["issues"] = [row for row in effective["issues"] if row != issue]
        audit.append({
            "contract": name,
            "root_id": root_id,
            "rule_id": "sink-inline-no-sinks-parser-fallback-v1",
            "original_result": _artifact_ref(result_path),
            "responses": {stage: {**_artifact_ref(path),
                                  "content_sha256": sha256_bytes(response_texts[stage].encode("utf-8"))}
                          for stage, path in response_paths.items()},
            "response_call_numbers": {stage: call_records[stage]["number"] for stage in ("sink", "taint")},
            "before": before,
            "after": {"parsed_sinks": "no sinks", "issue_removed": copy.deepcopy(issue)},
            "report_text_changed": False,
        })
    return effective, audit


def load_effective_result(result_path: Path, *, resolution_path: Path | None = None) -> dict[str, Any]:
    """Return a compatibility projection; optionally write its audit record.

    `resolution_path`, when supplied, is created exclusively and contains only
    the rule/evidence audit. The source result and call artifacts stay untouched.
    """
    effective, audit = _resolve_result(result_path)
    if resolution_path is not None:
        _write_new(resolution_path, {"schema_version": SCHEMA_VERSION, "resolutions": audit})
    return effective


def _selected_attempt(row: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    retry = row.get("retry_attempt")
    if retry is not None:
        if not isinstance(retry, dict):
            raise CompatibilityError("retry_attempt must be an object or null")
        return "retry_attempt", retry
    first = row.get("first_attempt")
    if not isinstance(first, dict):
        raise CompatibilityError("Missing first_attempt")
    return "first_attempt", first


def _parent_summaries(summary: dict[str, Any]) -> dict[str, dict[str, Any]]:
    inputs = summary.get("inputs")
    if not isinstance(inputs, dict):
        raise CompatibilityError("Merged summary has no input lineage")
    parents: dict[str, dict[str, Any]] = {}
    for name in ("first_summary", "retry_summary"):
        ref = inputs.get(name)
        if not isinstance(ref, dict) or not isinstance(ref.get("sha256"), str):
            raise CompatibilityError(f"Merged summary lacks {name} identity")
        path = _path_from_ref(ref)
        if sha256_file(path) != ref["sha256"]:
            raise CompatibilityError(f"Upstream {name} SHA-256 mismatch")
        document = _read_json(path)
        rows = document.get("case_results_host_only") if isinstance(document, dict) else None
        if not isinstance(rows, list):
            raise CompatibilityError(f"Upstream {name} has no host-only root inventory")
        root_map: dict[str, dict[str, Any]] = {}
        for case in rows:
            for root in case.get("roots", []) if isinstance(case, dict) else []:
                if not isinstance(root, dict) or not isinstance(root.get("root_id"), str):
                    continue
                if root["root_id"] in root_map:
                    raise CompatibilityError(f"Duplicate root in upstream {name}: {root['root_id']}")
                root_map[root["root_id"]] = root
        parents[name.removesuffix("_summary")] = {"document": document, "roots": root_map}
    return parents


def _verify_parent_call_evidence(parent: dict[str, Any], root_id: str, result_ref: dict[str, Any],
                                 resolution: dict[str, Any]) -> None:
    raw_root = parent["roots"].get(root_id)
    if not isinstance(raw_root, dict):
        raise CompatibilityError(f"Root missing from parent raw summary: {root_id}")
    raw_result = raw_root.get("artifacts", {}).get("detect_result", {})
    if raw_result.get("sha256") != result_ref.get("sha256"):
        raise CompatibilityError(f"Parent summary detect-result SHA mismatch: {root_id}")
    for stage in ("sink", "taint"):
        number = resolution.get("response_call_numbers", {}).get(stage)
        calls = [call for call in raw_root.get("calls", []) if isinstance(call, dict)
                 and call.get("number") == number and call.get("contract") == resolution.get("contract")
                 and call.get("stage") == stage]
        if len(calls) != 1:
            raise CompatibilityError(f"Parent summary has no unique {stage} call: {root_id}")
        response_ref = calls[0].get("artifacts", {}).get("response.json", {})
        audited = resolution.get("responses", {}).get(stage, {})
        if not response_ref.get("exists") or response_ref.get("sha256") != audited.get("sha256"):
            raise CompatibilityError(f"Parent summary {stage} response SHA mismatch: {root_id}")
        response_path = _path_from_ref(response_ref)
        if response_path != _path_from_ref(audited):
            raise CompatibilityError(f"Parent summary {stage} response path mismatch: {root_id}")


def _verify_lineage_files(lineage: Any, root_id: str) -> None:
    if not isinstance(lineage, dict):
        return
    for label, ref in lineage.items():
        if not isinstance(ref, dict) or ref.get("exists") is not True:
            continue
        path = _path_from_ref(ref)
        if not isinstance(ref.get("sha256"), str) or sha256_file(path) != ref["sha256"]:
            raise CompatibilityError(f"Artifact lineage hash mismatch for {root_id}/{label}")


def prepare(merged_summary: Path, output: Path) -> Path:
    """Build a new 173-root index plus only evidence-backed derived results."""
    merged_summary = merged_summary.resolve(strict=True)
    output = output.resolve()
    if output.exists():
        raise CompatibilityError(f"Output must be a new directory: {output}")
    summary = _read_json(merged_summary)
    if not isinstance(summary, dict):
        raise CompatibilityError("Merged summary must be an object")
    roots = summary.get("roots")
    if summary.get("purpose") != "Operational-only merge of first-attempt and retry statuses; no vulnerability judgement or TP/FP/FN metrics.":
        raise CompatibilityError("Input is not the expected operational merged summary")
    if not isinstance(roots, list) or len(roots) != EXPECTED_ROOTS:
        raise CompatibilityError(f"Expected exactly {EXPECTED_ROOTS} merged root rows")
    root_ids = [row.get("root_id") for row in roots if isinstance(row, dict)]
    if len(root_ids) != len(roots) or len(root_ids) != len(set(root_ids)):
        raise CompatibilityError("Merged summary has invalid or duplicate root IDs")
    if not summary.get("inputs", {}).get("first_plan", {}).get("sha256") or not summary.get("inputs", {}).get("retry_plan", {}).get("sha256"):
        raise CompatibilityError("Merged summary lacks frozen parent plan hashes")
    parents = _parent_summaries(summary)

    output.mkdir(parents=True, exist_ok=False)
    index_rows: list[dict[str, Any]] = []
    file_hashes: dict[str, str] = {}
    repaired_roots: set[str] = set()
    for row in roots:
        attempt_name, attempt = _selected_attempt(row)
        status_class = attempt.get("status_class")
        entry: dict[str, Any] = {"root_id": row["root_id"], "sample_id": row.get("sample_id"),
                                 "selected_attempt": attempt_name, "status": attempt.get("status"),
                                 "status_class": status_class}
        lineage = attempt.get("artifact_lineage")
        entry["artifact_lineage"] = copy.deepcopy(lineage)
        _verify_lineage_files(lineage, row["root_id"])
        if status_class == "no_candidates":
            if not isinstance(lineage, dict):
                raise CompatibilityError("no_candidates row lacks artifact lineage")
            proof = _path_from_ref(lineage.get("preflight_result"))
            ref = _artifact_ref(proof)
            supplied = lineage["preflight_result"].get("sha256")
            if supplied != ref["sha256"]:
                raise CompatibilityError(f"Preflight evidence hash mismatch for {row['root_id']}")
            entry["effective_result"] = {"kind": "no_candidates_evidence", **ref}
        elif status_class == "success":
            if not isinstance(lineage, dict):
                raise CompatibilityError("Successful row lacks artifact lineage")
            original_path = _path_from_ref(lineage.get("detect_result"))
            original_ref = _artifact_ref(original_path)
            if lineage["detect_result"].get("sha256") != original_ref["sha256"]:
                raise CompatibilityError(f"Detect result hash mismatch for {row['root_id']}")
            original_doc = _read_json(original_path)
            effective_doc, resolutions = _resolve_result(original_path)
            entry["original_result"] = {"kind": "detector_result", **original_ref}
            if resolutions:
                repaired_roots.add(row["root_id"])
                parent_key = "first" if attempt_name == "first_attempt" else "retry"
                _verify_parent_call_evidence(parents[parent_key], row["root_id"], original_ref, resolutions[0])
                relative = Path("derived") / row["root_id"] / "result.json"
                target = output / relative
                _write_new(target, effective_doc)
                rel = relative.as_posix()
                file_hashes[rel] = sha256_file(target)
                entry["effective_result"] = {"kind": "derived_compatibility_result", "path": rel,
                                             "sha256": file_hashes[rel], "bytes": target.stat().st_size}
                entry["resolutions"] = resolutions
            else:
                # Unknown issues already fail in _resolve_result; otherwise the
                # exact original artifact is itself the effective result.
                entry["effective_result"] = {"kind": "original_detector_result", **original_ref}
            entry["original_result"] = {**entry["original_result"], "issues": original_doc.get("issues", [])}
        else:
            # Preserve incomplete analysis as incomplete, with the relevant
            # artifact reference if one exists. Never turn it into an empty result.
            entry["effective_result"] = {"kind": "incomplete_attempt", "status_class": status_class}
            if isinstance(lineage, dict) and lineage.get("detect_result", {}).get("exists"):
                result_path = _path_from_ref(lineage["detect_result"])
                ref = _artifact_ref(result_path)
                if lineage["detect_result"].get("sha256") != ref["sha256"]:
                    raise CompatibilityError(f"Incomplete result hash mismatch for {row['root_id']}")
                entry["effective_result"]["evidence"] = ref
        index_rows.append(entry)

    if repaired_roots != set(ALLOWED_CASES):
        raise CompatibilityError(f"Resolved issue set must equal the three approved roots; got {sorted(repaired_roots)}")

    source = _artifact_ref(merged_summary)
    _write_new(output / "index.json", {"schema_version": SCHEMA_VERSION, "roots": index_rows})
    file_hashes["index.json"] = sha256_file(output / "index.json")
    manifest = {"schema_version": SCHEMA_VERSION, "rule_id": "sink-inline-no-sinks-parser-fallback-v1",
                "source_summary": source, "source_plan_hashes": summary["inputs"],
                "root_count": len(index_rows), "derived_result_count": len(file_hashes) - 1,
                "files_sha256": file_hashes,
                "purpose": "Offline compatibility projection only; no ground truth or detection judgments."}
    _write_new(output / "compatibility-manifest.json", manifest)
    return output


def verify(output: Path) -> dict[str, Any]:
    """Replay every projection and verify all original/derived artifact hashes."""
    output = output.resolve(strict=True)
    manifest = _read_json(output / "compatibility-manifest.json")
    index_doc = _read_json(output / "index.json")
    if manifest.get("schema_version") != SCHEMA_VERSION or index_doc.get("schema_version") != SCHEMA_VERSION:
        raise CompatibilityError("Unsupported compatibility bundle schema")
    summary_path = _path_from_ref(manifest.get("source_summary"))
    if _artifact_ref(summary_path) != manifest.get("source_summary"):
        raise CompatibilityError("Merged summary changed since preparation")
    summary = _read_json(summary_path)
    parents = _parent_summaries(summary)
    summary_rows = {row["root_id"]: row for row in summary.get("roots", [])}
    entries = index_doc.get("roots")
    if not isinstance(entries, list) or len(entries) != manifest.get("root_count"):
        raise CompatibilityError("Compatibility index root count mismatch")
    entry_ids = [entry.get("root_id") for entry in entries if isinstance(entry, dict)]
    if (len(entry_ids) != len(entries) or len(entry_ids) != len(set(entry_ids))
            or set(entry_ids) != set(summary_rows)):
        raise CompatibilityError("Compatibility index roots differ from source summary roots")
    for entry in entries:
        root_id = entry.get("root_id")
        row = summary_rows.get(root_id)
        if row is None:
            raise CompatibilityError(f"Index root absent from source summary: {root_id}")
        attempt_name, attempt = _selected_attempt(row)
        if entry.get("selected_attempt") != attempt_name or entry.get("status_class") != attempt.get("status_class"):
            raise CompatibilityError(f"Selected attempt/status mismatch for {root_id}")
        lineage = attempt.get("artifact_lineage")
        if entry.get("artifact_lineage") != lineage:
            raise CompatibilityError(f"Artifact lineage changed for {root_id}")
        _verify_lineage_files(lineage, root_id)
        if attempt.get("status_class") == "success":
            original_lineage_ref = lineage.get("detect_result")
            original = _path_from_ref(original_lineage_ref)
            original_ref = _artifact_ref(original)
            if (original_lineage_ref.get("sha256") != original_ref["sha256"]
                    or entry.get("original_result", {}).get("sha256") != original_ref["sha256"]):
                raise CompatibilityError(f"Original result reference changed for {root_id}")
            derived = entry.get("effective_result", {}).get("kind") == "derived_compatibility_result"
            expected, audit = _resolve_result(original)
            if bool(audit) != derived:
                raise CompatibilityError(f"Projection presence mismatch for {root_id}")
            if audit:
                parent_key = "first" if entry.get("selected_attempt") == "first_attempt" else "retry"
                _verify_parent_call_evidence(parents[parent_key], root_id, original_ref, audit[0])
                if entry.get("resolutions") != audit:
                    raise CompatibilityError(f"Resolution audit mismatch for {root_id}")
                rel = entry["effective_result"].get("path")
                target = (output / rel).resolve(strict=True)
                target.relative_to(output)
                actual = _read_json(target)
                if actual != expected or sha256_file(target) != entry["effective_result"].get("sha256"):
                    raise CompatibilityError(f"Derived result differs from replayed projection: {root_id}")
        elif attempt.get("status_class") == "no_candidates":
            preflight_ref = attempt.get("artifact_lineage", {}).get("preflight_result")
            proof = _path_from_ref(preflight_ref)
            if (entry.get("effective_result", {}).get("sha256") != sha256_file(proof)
                    or preflight_ref.get("sha256") != sha256_file(proof)):
                raise CompatibilityError(f"no_candidates evidence changed for {root_id}")
    repaired_roots = {entry["root_id"] for entry in entries
                      if entry.get("effective_result", {}).get("kind") == "derived_compatibility_result"}
    if repaired_roots != set(ALLOWED_CASES):
        raise CompatibilityError(f"Resolved issue set differs from approved roots: {sorted(repaired_roots)}")
    expected_files = manifest.get("files_sha256", {})
    actual_files = {path.relative_to(output).as_posix() for path in output.rglob("*") if path.is_file()
                    and path.name != "compatibility-manifest.json"}
    if actual_files != set(expected_files):
        raise CompatibilityError("Compatibility output inventory differs from manifest")
    for relative, digest in expected_files.items():
        if sha256_file(output / relative) != digest:
            raise CompatibilityError(f"Compatibility output hash mismatch: {relative}")
    return {"status": "verified", "root_count": len(entries),
            "derived_result_count": sum(e.get("effective_result", {}).get("kind") == "derived_compatibility_result" for e in entries),
            "model_calls": 0}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--merged-summary", type=Path, required=True)
    prep.add_argument("--output", type=Path, required=True)
    check = sub.add_parser("verify")
    check.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = prepare(args.merged_summary, args.output) if args.command == "prepare" else verify(args.output)
    print(json.dumps(result if isinstance(result, dict) else {"output": str(result)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
