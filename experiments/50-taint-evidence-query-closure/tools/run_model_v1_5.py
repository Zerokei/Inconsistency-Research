#!/usr/bin/env python3
"""Run v1.5 with closed evidence views and audited citation normalization."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
from typing import Any

from common50 import EXP_DIR, load_json, parse_anchor, relative, repo_path, write_json
import run_model as base
import run_model_v1_4 as previous


DEFAULT_CONFIG = EXP_DIR / "config/smoke-run-v1.5.json"
NEW_ALLOWED_TOOLS = set(previous.NEW_ALLOWED_TOOLS)
MAX_RECOVERABLE_TOOL_ERRORS = previous.MAX_RECOVERABLE_TOOL_ERRORS

base.ALLOWED_TOOLS = NEW_ALLOWED_TOOLS
base.LAUNCHER = EXP_DIR / "tools/codex_launcher_v1_1.py"
base.MCP_SERVER = EXP_DIR / "tools/mcp_server_v1_1.py"
base.QUERY_TOOL = EXP_DIR / "tools/query_evidence_v1_3.py"


def _visible_intervals(request: dict[str, Any], audits: list[dict[str, Any]]) -> dict[str, list[tuple[int, int]]]:
    intervals = base._intervals_from_packet(request)
    for audit in audits:
        if audit.get("is_error"):
            continue
        for ref in audit.get("source_refs", []):
            try:
                source_id, start, end = parse_anchor(ref)
            except Exception:
                continue
            intervals.setdefault(source_id, []).append((start, end))
    return intervals


def normalize_array_citations(
    request: dict[str, Any],
    parsed: dict[str, Any],
    audits: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Drop unsupported optional-array citations while preserving an audit trail.

    The raw model output remains untouched on disk. Required scalar path/guard
    citations are deliberately outside this policy and remain strict.
    """

    intervals = _visible_intervals(request, audits)
    line_counts = request["source_line_counts"]
    normalizations: list[dict[str, Any]] = []
    collections = (
        "evidence_obligations",
        "candidate_assessments",
        "findings",
    )
    for collection in collections:
        for index, value in enumerate(parsed.get(collection, [])):
            refs = value.get("source_refs", [])
            if not isinstance(refs, list):
                continue
            retained: list[str] = []
            for ref in refs:
                try:
                    allowed = previous._ref_allowed_with_blank_gaps(request, ref, line_counts, intervals)
                except Exception:
                    allowed = False
                if allowed:
                    retained.append(ref)
                else:
                    normalizations.append({
                        "location": f"{collection}[{index}].source_refs",
                        "source_ref": ref,
                        "action": "dropped_unsupported_optional_array_citation",
                    })
            if refs and not retained:
                raise base.RunnerError(
                    f"citation normalization would remove all references from {collection}[{index}]"
                )
            value["source_refs"] = retained
    return normalizations


def validate_output_v2_5(
    request: dict[str, Any],
    parsed: dict[str, Any],
    audits: list[dict[str, Any]],
    normalizations: list[dict[str, Any]],
) -> None:
    normalizations.extend(normalize_array_citations(request, parsed, audits))
    previous.validate_output_v2_4(request, parsed, audits)


@contextmanager
def bindings(recovered: list[dict[str, Any]], normalizations: list[dict[str, Any]]):
    previous_validator = base.validate_output
    previous_loader = base.load_audits

    def filtered_loader(path: Path) -> list[dict[str, Any]]:
        values = previous_loader(path)
        candidates = [value for value in values if value.get("is_error") and previous._is_recoverable(value)]
        allowed = {value["query_id"] for value in candidates[:MAX_RECOVERABLE_TOOL_ERRORS]}
        recovered.extend(
            {**value, "message": previous._error_message(value)}
            for value in candidates[:MAX_RECOVERABLE_TOOL_ERRORS]
        )
        return [value for value in values if value.get("query_id") not in allowed]

    base.validate_output = lambda request, parsed, audits: validate_output_v2_5(
        request, parsed, audits, normalizations
    )
    base.load_audits = filtered_loader
    try:
        yield
    finally:
        base.validate_output = previous_validator
        base.load_audits = previous_loader


def config_path(value: str | None) -> Path:
    return base.config_path(value) if value else DEFAULT_CONFIG


def run_one(request_path: Path, selected_config: Path) -> dict[str, Any]:
    recovered: list[dict[str, Any]] = []
    normalizations: list[dict[str, Any]] = []
    with bindings(recovered, normalizations), base.exclusive_slot():
        metadata = base.run_request(request_path, selected_config)
    request = load_json(request_path)
    destination = base.result_root(base.config(selected_config)) / request["request_id"]
    normalization_path = destination / "citation-normalization.json"
    if normalization_path.is_file() and not normalizations:
        normalization_audit = load_json(normalization_path)
        normalizations = normalization_audit.get("normalizations", [])
    else:
        write_json(normalization_path, {
            "schema_version": "taint-citation-normalization-v1",
            "request_id": request["request_id"],
            "policy": (
                "Unsupported citations are removed only from optional source_refs arrays. "
                "Raw output is preserved; required call_path and guard citations remain strict."
            ),
            "normalizations": normalizations,
        })

    all_audits = base.load_audits(destination / "tool-audit.jsonl")
    metadata["tool_audit_count"] = len(all_audits)
    metadata["tool_error_count"] = sum(value["is_error"] for value in all_audits)
    metadata["recoverable_tool_error_count"] = len(recovered)
    metadata["recoverable_tool_errors"] = [
        {"query_id": value["query_id"], "tool": value["tool"], "message": value["message"]}
        for value in recovered
    ]
    metadata["fatal_tool_error_count"] = metadata["tool_error_count"] - len(recovered)
    metadata["tool_result_bytes"] = sum(value["result_bytes"] for value in all_audits)
    metadata["citation_normalization_count"] = len(normalizations)
    metadata["citation_normalization_path"] = relative(normalization_path)
    write_json(destination / "metadata.json", metadata)
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare-all")
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--pipeline-id", required=True)
    prepare.add_argument("--retry-suffix")
    run = commands.add_parser("run")
    run.add_argument("request")
    commands.add_parser("run-all")
    args = parser.parse_args()
    selected_config = config_path(args.config)
    if args.command == "prepare-all":
        for path in base.prepare_all(selected_config):
            print(relative(path))
        return 0
    if args.command == "prepare":
        print(relative(base.prepare_request(args.pipeline_id, selected_config, args.retry_suffix)))
        return 0
    if args.command == "run":
        metadata = run_one(repo_path(args.request), selected_config)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1
    failures = 0
    for path in base.prepare_all(selected_config):
        metadata = run_one(path, selected_config)
        print(json.dumps({
            "logical_attempt_id": metadata["logical_attempt_id"],
            "status": metadata["status"],
            "verdict": metadata.get("model_verdict"),
            "mechanism": metadata.get("mechanism_verdict"),
            "direction": metadata.get("direction"),
            "tool_calls": metadata.get("tool_audit_count"),
            "recoverable_tool_errors": metadata.get("recoverable_tool_error_count"),
            "citation_normalizations": metadata.get("citation_normalization_count"),
            "usage": metadata.get("usage"),
            "errors": metadata["errors"],
        }, ensure_ascii=False), flush=True)
        failures += metadata["status"] != "ok"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
