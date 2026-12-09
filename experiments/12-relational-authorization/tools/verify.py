#!/usr/bin/env python3
"""Read-only integrity and isolation checks for experiment 12.

This verifier never runs a model, changes files, or feeds evaluation material to
the detector. It checks frozen manifests, source-only inputs, request
provenance, the Yield dependency-only boundary, CLI budgets, usage accounting,
and any saved structured outputs.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sys
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]


def sha256(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def _read_json(path: Path, errors: list[str], label: str) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        errors.append(f"{label}: cannot read valid JSON ({exc})")
        return None
    if not isinstance(value, dict):
        errors.append(f"{label}: expected JSON object")
        return None
    return value


def _safe_repo_path(root: Path, relative: str, errors: list[str], label: str) -> Path | None:
    candidate = Path(relative)
    if not relative or candidate.is_absolute():
        errors.append(f"{label}: invalid repository-relative path {relative!r}")
        return None
    resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError:
        errors.append(f"{label}: path escapes repository: {relative}")
        return None
    if not resolved.is_file():
        errors.append(f"{label}: file missing: {relative}")
        return None
    return resolved


def _check_digest(path: Path, expected: Any, errors: list[str], label: str) -> bytes | None:
    try:
        data = path.read_bytes()
    except OSError as exc:
        errors.append(f"{label}: cannot read bytes ({exc})")
        return None
    actual = sha256(data)
    if not isinstance(expected, str) or actual != expected:
        errors.append(f"{label}: SHA-256 mismatch (expected {expected!r}, got {actual})")
    return data


def _check_dependency_scope(source: dict[str, Any], content: bytes, errors: list[str], label: str) -> None:
    scope = source.get("target_scope")
    if scope is None:
        return
    if not isinstance(scope, dict) or scope.get("schema_version") != 1:
        errors.append(f"{label}: unsupported target_scope schema")
        return
    if scope.get("source_sha256") != source.get("sha256"):
        errors.append(f"{label}: target_scope is not bound to source SHA")
    lines = content.splitlines(keepends=True)
    for section in scope.get("dependency_only_sections", []):
        start, end = section.get("start_line"), section.get("end_line")
        if not isinstance(start, int) or not isinstance(end, int) or start < 1 or end < start or end > len(lines):
            errors.append(f"{label}: invalid dependency-only line bounds")
            continue
        actual = sha256(b"".join(lines[start - 1:end]))
        if actual != section.get("sha256"):
            errors.append(f"{label}: dependency-only bytes mismatch at {section.get('original_path')}")


def _scan_for_leaks(text: str, case_ids: set[str], label: str, errors: list[str]) -> None:
    """Reject direct case identities and common case/finding labels in prompts."""
    lowered = text.lower()
    for case_id in sorted(case_ids):
        if case_id.lower() in lowered:
            errors.append(f"{label}: case identity leaked: {case_id}")
    # These are audit-reference-shaped IDs, not ordinary source symbols.
    # Check prompts/instructions only; raw Solidity may legitimately contain
    # protocol names or strings that resemble short report labels.
    if re.search(r"(?<![A-Za-z0-9])(?:H|M|L|F)-\d{1,3}(?![A-Za-z0-9])", text):
        errors.append(f"{label}: audit finding-style identifier leaked")
    if re.search(r"(?i)ground[ _-]?truth|evaluation-reference|actaint|original audit report", text):
        errors.append(f"{label}: evaluation-only material marker leaked")


def _load_source_registry(root: Path, exp_manifest: dict[str, Any], errors: list[str]) -> tuple[dict[str, dict[str, Any]], set[str]]:
    dataset_cfg = exp_manifest.get("dataset", {})
    dataset_path = _safe_repo_path(root, dataset_cfg.get("manifest_path", ""), errors, "dataset manifest")
    if dataset_path is None:
        return {}, set()
    dataset_bytes = _check_digest(dataset_path, dataset_cfg.get("manifest_sha256"), errors, "dataset manifest")
    if dataset_bytes is None:
        return {}, set()
    dataset = _read_json(dataset_path, errors, "dataset manifest")
    if dataset is None:
        return {}, set()
    if dataset.get("registry_version") != dataset_cfg.get("registry_version"):
        errors.append("dataset manifest: registry version differs from frozen experiment")
    by_case = {item.get("case_id"): item for item in dataset.get("cases", []) if isinstance(item, dict)}
    case_ids: set[str] = set()
    sources: dict[str, dict[str, Any]] = {}
    for group in exp_manifest.get("groups", []):
        for case_id in group.get("case_ids", []):
            case_ids.add(case_id)
            case = by_case.get(case_id)
            if case is None or case.get("status") != "classified":
                errors.append(f"dataset selection: missing/non-classified case {case_id}")
                continue
            bucket = f"datasets/test_cases/{case_id}/buggy/"
            for source in case.get("source_files", []):
                rel = source.get("path", "")
                if not rel.startswith(bucket):
                    errors.append(f"dataset selection: source outside selected buggy tree: {rel}")
                    continue
                path = _safe_repo_path(root, rel, errors, f"source {case_id}")
                if path is None:
                    continue
                content = _check_digest(path, source.get("sha256"), errors, f"source {case_id}/{rel}")
                if content is None:
                    continue
                try:
                    line_count = len(content.decode("utf-8", errors="strict").splitlines())
                except UnicodeError:
                    errors.append(f"source {case_id}/{rel}: invalid UTF-8")
                    continue
                if line_count != source.get("line_count"):
                    errors.append(f"source {case_id}/{rel}: line count mismatch")
                _check_dependency_scope(source, content, errors, f"source {case_id}/{rel}")
                key = source.get("sha256")
                prior = sources.get(key)
                record = {"source": source, "content": content, "case_id": case_id}
                if prior and (prior["content"] != content or prior["source"].get("target_scope") != source.get("target_scope")):
                    errors.append(f"dataset selection: inconsistent duplicate source SHA {key}")
                else:
                    sources.setdefault(key, record)
    return sources, case_ids


def _check_bundle(root: Path, group: dict[str, Any], sources: dict[str, dict[str, Any]], errors: list[str]) -> None:
    label = group.get("sample_id", "unknown sample")
    bundle_path = _safe_repo_path(root, group.get("bundle_path", ""), errors, f"{label} bundle")
    scope_path = _safe_repo_path(root, group.get("scope_path", ""), errors, f"{label} scope")
    if bundle_path is None or scope_path is None:
        return
    bundle_data = _check_digest(bundle_path, group.get("bundle_sha256"), errors, f"{label} bundle")
    scope_doc = _read_json(scope_path, errors, f"{label} scope")
    if bundle_data is None or scope_doc is None:
        return
    if sha256(bundle_data) != scope_doc.get("bundle_sha256"):
        errors.append(f"{label}: scope sidecar bundle hash mismatch")
    text = bundle_data.decode("utf-8", errors="replace")
    if "not independent audit targets" not in text:
        errors.append(f"{label}: dependency-role notice missing from neutral source bundle")
    side_sources = scope_doc.get("sources", [])
    group_sources = group.get("sources", [])
    if len(side_sources) != len(group_sources):
        errors.append(f"{label}: scope sidecar source count differs from input index")
    by_hash = {item.get("sha256"): item for item in side_sources}
    for item in group_sources:
        record = sources.get(item.get("sha256"))
        if record is None:
            errors.append(f"{label}: input references unregistered source {item.get('sha256')}")
            continue
        registered = record["source"]
        if item.get("registered_path") != registered.get("path"):
            errors.append(f"{label}: registered source path mismatch for {item.get('sha256')}")
        if item.get("target_scope") != registered.get("target_scope"):
            errors.append(f"{label}: target_scope differs from live frozen manifest")
        scope_item = by_hash.get(item.get("sha256"))
        if scope_item is None or scope_item.get("target_scope") != item.get("target_scope"):
            errors.append(f"{label}: target_scope sidecar mismatch for {item.get('sha256')}")
        content = record["content"].decode("utf-8", errors="strict")
        marker = f"BEGIN SOLIDITY SOURCE {item.get('display_name')} SHA256 {item.get('sha256')}\n"
        end_marker = "\nEND SOLIDITY SOURCE\n"
        if marker not in text:
            errors.append(f"{label}: source marker missing for {item.get('display_name')}")
            continue
        body = text.split(marker, 1)[1].split(end_marker, 1)[0]
        if body != content:
            errors.append(f"{label}: bundled source bytes differ for {item.get('display_name')}")
        if item.get("target_scope"):
            for section in item["target_scope"].get("dependency_only_sections", []):
                if section.get("original_path", "").lower().find("mock") >= 0:
                    if section.get("contracts") and not all(name in text for name in section["contracts"]):
                        errors.append(f"{label}: dependency-only mock contract missing from context")


def _check_request(request_path: Path, root: Path, case_ids: set[str], errors: list[str]) -> dict[str, Any] | None:
    rel = request_path.relative_to(root).as_posix()
    request = _read_json(request_path, errors, rel)
    if request is None:
        return None
    for field in ("prompt", "instructions"):
        value, digest = request.get(field), request.get(field + "_sha256")
        if not isinstance(value, str) or sha256(value) != digest:
            errors.append(f"{rel}: {field} SHA-256 mismatch")
        elif field == "prompt":
            _scan_for_leaks(value, case_ids, rel, errors)
    schema = request.get("schema")
    if not isinstance(schema, dict) or sha256(json.dumps(schema, sort_keys=True, separators=(",", ":"))) != request.get("schema_sha256"):
        errors.append(f"{rel}: schema SHA-256 mismatch")
    if request.get("tools") is not False or request.get("automatic_retries") != 0:
        errors.append(f"{rel}: tools/retry policy differs from frozen no-tool, no-retry protocol")
    source_bundle_path = _safe_repo_path(root, request.get("source_bundle_path", ""), errors, f"{rel} source bundle")
    if source_bundle_path:
        bundle = _check_digest(source_bundle_path, request.get("source_bundle_sha256"), errors, f"{rel} source bundle")
        if bundle is not None and request.get("stage") == "policy" and request.get("prompt") != bundle.decode("utf-8"):
            errors.append(f"{rel}: policy prompt is not exactly the neutral source bundle")
        if bundle is not None and request.get("stage") == "detect" and not str(request.get("prompt", "")).startswith(bundle.decode("utf-8")):
            errors.append(f"{rel}: detect prompt does not begin with the neutral source bundle")
    stage = request.get("stage")
    sample_id = request.get("sample_id")
    if stage not in {"policy", "detect"} or sample_id not in {f"sample-{i:02d}" for i in range(1, 6)}:
        errors.append(f"{rel}: unknown stage or non-neutral sample identity")
    return request


def _usage_present(usage: Any) -> bool:
    if not isinstance(usage, dict) or not usage:
        return False
    # Codex event schema may report token values under input_tokens/output_tokens
    # or under a nested total-token detail object. At least one numeric counter
    # is required; mere presence of an empty object does not count as accounting.
    def has_numeric(value: Any) -> bool:
        if isinstance(value, dict):
            return any(has_numeric(child) for child in value.values())
        if isinstance(value, list):
            return any(has_numeric(child) for child in value)
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return has_numeric(usage)


def _process_alive(pid: Any) -> bool | None:
    """Return True/False when observable; None means process status is unknown."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return None


def _check_result_schema(parsed_path: Path, request: dict[str, Any], errors: list[str]) -> None:
    value = _read_json(parsed_path, errors, parsed_path.relative_to(ROOT).as_posix())
    if value is None:
        return
    schema = request.get("schema")
    if not isinstance(schema, dict):
        errors.append(f"{parsed_path.relative_to(ROOT)}: frozen request schema missing")
        return
    try:
        _validate_schema(value, schema)
    except ValueError as exc:
        errors.append(f"{parsed_path.relative_to(ROOT)}: output schema invalid ({exc})")


def _validate_schema(value: Any, schema: dict[str, Any], path: str = "$") -> None:
    kind = schema.get("type")
    if kind == "object":
        if not isinstance(value, dict):
            raise ValueError(f"{path} expected object")
        properties = schema.get("properties", {})
        missing = sorted(set(schema.get("required", [])) - set(value))
        extra = sorted(set(value) - set(properties)) if schema.get("additionalProperties") is False else []
        if missing or extra:
            raise ValueError(f"{path} missing={missing}, extra={extra}")
        for key, child in value.items():
            if key in properties:
                _validate_schema(child, properties[key], f"{path}.{key}")
    elif kind == "array":
        if not isinstance(value, list):
            raise ValueError(f"{path} expected array")
        for i, child in enumerate(value):
            _validate_schema(child, schema["items"], f"{path}[{i}]")
    elif kind == "string" and not isinstance(value, str):
        raise ValueError(f"{path} expected string")
    elif kind == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"{path} expected integer")
        if "minimum" in schema and value < schema["minimum"]:
            raise ValueError(f"{path} below minimum")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path} value outside enum")


def verify(root: Path = ROOT, experiment_dir: Path = HERE) -> dict[str, Any]:
    errors: list[str] = []
    manifest_path = experiment_dir / "manifest.json"
    exp = _read_json(manifest_path, errors, "experiment manifest")
    if exp is None:
        return {"status": "failed", "checks": 0, "errors": errors}
    if exp.get("id") != "12-relational-authorization":
        errors.append("experiment manifest: wrong experiment id")
    if exp.get("detector", {}).get("automatic_retries") != 0:
        errors.append("experiment manifest: automatic retries must remain zero")
    if exp.get("dataset", {}).get("selection_kind") != "known development regression; not blind validation":
        errors.append("experiment manifest: Quick-5 must remain identified as known development data")

    sources, case_ids = _load_source_registry(root, exp, errors)
    index_path = root / exp.get("input", {}).get("prepared_index", "")
    index = _read_json(index_path, errors, "prepared input index")
    if index is not None:
        dataset_hash = exp.get("dataset", {}).get("manifest_sha256")
        if index.get("dataset_manifest_sha256") != dataset_hash:
            errors.append("prepared input index: dataset manifest SHA differs")
        groups = index.get("groups", [])
        if len(groups) != exp.get("budget", {}).get("initial_planned_tasks", 10) // 2:
            # Each sample is intended to have a policy and detect task.
            errors.append("prepared input index: expected five source groups")
        if len(groups) != 5 or index.get("canonical_gt_count") != exp.get("evaluation", {}).get("canonical_gt_total"):
            errors.append("prepared input index: sample or canonical GT totals differ")
        expected_samples = {g.get("sample_id") for g in exp.get("groups", [])}
        if {g.get("sample_id") for g in groups} != expected_samples:
            errors.append("prepared input index: selected sample identities differ from experiment manifest")
        for group in groups:
            _check_bundle(root, group, sources, errors)

    request_paths = sorted((experiment_dir / "requests").glob("*.json"))
    requests: dict[str, dict[str, Any]] = {}
    for path in request_paths:
        request = _check_request(path, root, case_ids, errors)
        if request:
            request_id = request.get("request_id")
            if request_id in requests:
                errors.append(f"duplicate request_id: {request_id}")
            requests[request_id] = request
    # A detection stage may consume only its own sample's source-grounded policy
    # result. It cannot consume reference/evaluation documents.
    for request_id, request in requests.items():
        if request.get("stage") == "detect":
            dependency = request.get("dependencies", {})
            path_value = dependency.get("policy_result_path", "")
            if "results/raw/" not in path_value or "policy" not in path_value or "evaluation" in path_value:
                errors.append(f"{request_id}: detect stage has invalid policy dependency path")
            prompt = request.get("prompt", "")
            if "BEGIN RECOVERED POLICY MODEL" not in prompt or "END RECOVERED POLICY MODEL" not in prompt:
                errors.append(f"{request_id}: detect stage policy model delimiters missing")
            if dependency.get("candidate_result_path"):
                candidate_value = dependency.get("candidate_result_path", "")
                candidate_path = _safe_repo_path(root, candidate_value, errors, f"{request_id} candidates")
                candidate_prefix = "experiments/12-relational-authorization/results/candidates-"
                if not candidate_value.startswith(candidate_prefix) or "evaluation" in candidate_value:
                    errors.append(f"{request_id}: invalid structural candidate dependency path")
                if candidate_path:
                    raw = _check_digest(
                        candidate_path,
                        dependency.get("candidate_result_sha256"),
                        errors,
                        f"{request_id} candidates",
                    )
                    if raw is not None:
                        try:
                            candidate_data = json.loads(raw)
                        except json.JSONDecodeError:
                            candidate_data = None
                            errors.append(f"{request_id}: invalid structural candidate JSON")
                        if (not isinstance(candidate_data, dict)
                                or candidate_data.get("sample_id") != request.get("sample_id")
                                or candidate_data.get("input_bundle_sha256") != request.get("source_bundle_sha256")):
                            errors.append(f"{request_id}: structural candidates do not bind to request sample/bundle")
                if ("BEGIN STRUCTURAL RELATION CANDIDATES" not in prompt
                        or "END STRUCTURAL RELATION CANDIDATES" not in prompt):
                    errors.append(f"{request_id}: structural candidate delimiters missing")

    raw_root = experiment_dir / "results" / "raw"
    metadata_paths = sorted(raw_root.glob("*/metadata.json")) if raw_root.exists() else []
    if len(metadata_paths) > exp.get("budget", {}).get("max_cli_tasks", 0):
        errors.append("CLI task count exceeds frozen budget")
    completed_attempts = 0
    pending_attempts = []
    for meta_path in metadata_paths:
        meta = _read_json(meta_path, errors, meta_path.relative_to(root).as_posix())
        if meta is None:
            continue
        completed_attempts += 1
        request_id = meta.get("request_id")
        request = requests.get(request_id)
        if request is None:
            errors.append(f"{request_id}: result has no frozen request")
            continue
        expected_request_sha = sha256((experiment_dir / "requests" / f"{request_id}.json").read_bytes())
        if meta.get("request_sha256") != expected_request_sha:
            errors.append(f"{request_id}: result/request hash mismatch")
        if meta.get("sample_id") != request.get("sample_id") or meta.get("stage") != request.get("stage"):
            errors.append(f"{request_id}: result identity differs from frozen request")
        if meta.get("automatic_retries") != 0 or meta.get("attempt") != 1:
            errors.append(f"{request_id}: unexpected retry/attempt count")
        status = meta.get("status")
        if status not in {"starting", "running", "ok", "failed", "refused", "insufficient_input"}:
            errors.append(f"{request_id}: unknown attempt status {status!r}")
        events_path = meta_path.parent / "events.jsonl"
        events: list[dict[str, Any]] = []
        if events_path.exists():
            for line_no, line in enumerate(events_path.read_text(encoding="utf-8").splitlines(), 1):
                try:
                    event = json.loads(line)
                    if isinstance(event, dict):
                        events.append(event)
                except json.JSONDecodeError:
                    errors.append(f"{request_id}: malformed events.jsonl line {line_no}")
        started = any(event.get("type") == "turn.started" for event in events)
        usage_event = next((event.get("usage") for event in reversed(events) if event.get("type") == "turn.completed"), None)
        usage = meta.get("usage") or usage_event
        if status == "ok":
            if not _usage_present(usage):
                errors.append(f"{request_id}: successful model task has no usage accounting")
            parsed_path = meta_path.parent / "parsed.json"
            output_path = meta_path.parent / "output.txt"
            if not parsed_path.is_file() or not output_path.is_file():
                errors.append(f"{request_id}: successful task missing parsed/raw output")
            else:
                raw = _check_digest(output_path, meta.get("output_sha256"), errors, f"{request_id} output")
                _check_result_schema(parsed_path, request, errors)
        elif status == "failed":
            # Failures are preserved as valid accounting records; they are not
            # silently counted as no finding. A preflight failure before
            # turn.started may have no model usage.
            if not isinstance(meta.get("errors"), list) or not meta.get("errors"):
                errors.append(f"{request_id}: failed task has no recorded failure reason")
            if started and not _usage_present(usage):
                errors.append(f"{request_id}: failed after model start with unknown usage")
        elif status in {"running", "starting"}:
            alive = _process_alive(meta.get("child_pid"))
            if alive is False:
                errors.append(f"{request_id}: attempt is marked {status} but recorded child process is not alive")
            else:
                pending_attempts.append({
                    "request_id": request_id,
                    "status": status,
                    "process_observation": "alive" if alive else "unknown",
                    "turn_started": started,
                    "usage_pending": started and not _usage_present(usage),
                })

    return {
        "status": "failed" if errors else ("incomplete" if pending_attempts else "passed"),
        "checks": len(sources) + len(request_paths) + len(metadata_paths) + (len(index.get("groups", [])) if index else 0),
        "selected_cases": len(case_ids),
        "unique_sources": len(sources),
        "requests": len(request_paths),
        "cli_tasks": completed_attempts,
        "cli_task_budget": exp.get("budget", {}).get("max_cli_tasks"),
        "pending_attempts": pending_attempts,
        "errors": errors,
    }


def main() -> int:
    report = verify()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())

