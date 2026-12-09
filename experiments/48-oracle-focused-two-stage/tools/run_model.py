#!/usr/bin/env python3
"""Run isolated Sink -> Taint pipelines over experiment 48 focused packets."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any

from common48 import EXP_DIR, REPO_ROOT, load_json, parse_anchor, relative, repo_path, sha256_file


P47_TOOLS = REPO_ROOT / "experiments/47-actaint-closure-consumption/tools"
sys.path.insert(0, str(P47_TOOLS))
SPEC = importlib.util.spec_from_file_location("experiment47_isolated_runner", P47_TOOLS / "run_model.py")
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load frozen experiment 47 runner")
BASE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = BASE
SPEC.loader.exec_module(BASE)


DEFAULT_CONFIG = EXP_DIR / "config/run-v1.json"
LOCK = EXP_DIR / "results/.runner.lock"
RunnerError = BASE.RunnerError


def config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    value = load_json(path)
    if value.get("schema_version") != "oracle-focused-run-v1":
        raise RunnerError("unexpected run config schema")
    if value.get("status") != "frozen_before_first_model_turn":
        raise RunnerError("run config is not frozen")
    if value.get("model") != "gpt-6-luna" or value.get("reasoning_effort") != "high":
        raise RunnerError("model must remain gpt-6-luna / high")
    if value.get("concurrency") != 1 or value.get("automatic_semantic_retries") != 0:
        raise RunnerError("concurrency or retry policy changed")
    if value.get("planned_pipelines") != 24 or value.get("planned_sink_tasks") != 24:
        raise RunnerError("pipeline cardinality changed")
    if value.get("max_taint_tasks") != 24 or value.get("max_cli_tasks") != 96:
        raise RunnerError("task bound changed")
    if value.get("allowed_tools"):
        raise RunnerError("formal tasks must expose no tools")
    for binding in value["bindings"].values():
        if sha256_file(repo_path(binding["path"])) != binding["sha256"]:
            raise RunnerError(f"frozen binding changed: {binding['path']}")
    rows = value["execution_order"]
    if len(rows) != 24 or len({row["pipeline_id"] for row in rows}) != 24:
        raise RunnerError("execution order must contain 24 unique pipelines")
    if {row["arm"] for row in rows} != {"FOCUS"}:
        raise RunnerError("arm set changed")
    if len({row["task_id"] for row in rows}) != 24:
        raise RunnerError("each focused relation must run exactly once")
    return value


def config_path(value: str | None) -> Path:
    if value is None:
        return DEFAULT_CONFIG
    path = repo_path(value)
    path.relative_to((EXP_DIR / "config").resolve())
    return path


def request_id(pipeline_id: str, stage: str, retry_suffix: str | None = None) -> str:
    if stage not in {"sink", "taint"}:
        raise RunnerError("invalid stage")
    value = f"run-v1-{pipeline_id}-{stage}"
    if retry_suffix:
        if retry_suffix != "preturn1":
            raise RunnerError("only preturn1 retry is allowed")
        value += "-preturn1"
    return value


def citation_in_packet(request: dict[str, Any], value: str) -> bool:
    source_id, start, end = parse_anchor(value)
    if source_id not in request["source_line_counts"] or end > request["source_line_counts"][source_id]:
        return False
    # Model citations sometimes span a surrounding signature or closing brace.
    # At least one cited line must be in supplied evidence, and every cited line
    # must still be a valid line of the same frozen source.
    return any(
        window["source_id"] == source_id and start <= window["end"] and end >= window["start"]
        for window in request["source_windows"]
    )


def validate_refs(request: dict[str, Any], refs: list[str]) -> None:
    if not refs:
        raise RunnerError("output lacks source references")
    for ref in refs:
        if not citation_in_packet(request, ref):
            raise RunnerError(f"citation does not intersect supplied evidence: {ref}")


def validate_sink_output(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if parsed.get("schema_version") != "actaint-closure-sink-output-v1":
        raise RunnerError("unexpected sink output schema")
    if parsed.get("task_id") != request["task_id"]:
        raise RunnerError("sink task identity mismatch")
    status = parsed.get("status")
    sinks = parsed.get("sinks")
    if status not in {"sinks_identified", "no_sink", "insufficient_evidence"} or not isinstance(sinks, list):
        raise RunnerError("invalid sink status")
    if (status == "sinks_identified") != bool(sinks):
        raise RunnerError("sink status and cardinality disagree")
    ids: set[str] = set()
    for sink in sinks:
        sink_id = sink.get("sink_id")
        if sink_id in ids:
            raise RunnerError("duplicate sink id")
        ids.add(sink_id)
        validate_refs(request, sink.get("source_refs", []))
    if not isinstance(parsed.get("review_summary"), str) or not parsed["review_summary"].strip():
        raise RunnerError("sink review summary is empty")


def validate_taint_output(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if parsed.get("schema_version") != "actaint-closure-taint-output-v1":
        raise RunnerError("unexpected taint output schema")
    if parsed.get("task_id") != request["task_id"]:
        raise RunnerError("taint task identity mismatch")
    verdict = parsed.get("verdict")
    findings = parsed.get("findings")
    if verdict not in {"vulnerability_supported", "no_vulnerability_supported", "insufficient_evidence"}:
        raise RunnerError("invalid taint verdict")
    if not isinstance(findings, list) or (verdict == "vulnerability_supported" and not findings):
        raise RunnerError("positive verdict requires at least one finding")
    sink_binding = request.get("sink_result")
    if not isinstance(sink_binding, dict):
        raise RunnerError("taint request lacks sink binding")
    sink_path = repo_path(sink_binding["parsed_path"])
    if sha256_file(sink_path) != sink_binding["sha256"]:
        raise RunnerError("bound sink result changed")
    known_sinks = {sink["sink_id"] for sink in load_json(sink_path)["sinks"]}
    for finding in findings:
        if not set(finding.get("sink_ids", [])).issubset(known_sinks):
            raise RunnerError("taint finding refers to unknown sink")
        refs = list(finding.get("source_refs", []))
        refs.extend(step.get("source_ref", "") for step in finding.get("call_path", []))
        refs.extend(guard.get("source_ref", "") for guard in finding.get("guards", []))
        validate_refs(request, [ref for ref in refs if ref])
    if not isinstance(parsed.get("review_summary"), str) or not parsed["review_summary"].strip():
        raise RunnerError("taint review summary is empty")


def configure_base() -> None:
    BASE.DEFAULT_CONFIG = DEFAULT_CONFIG
    BASE.LOCK = LOCK
    BASE.config = config
    BASE.request_id = request_id
    BASE.citation_in_packet = citation_in_packet
    BASE.validate_refs = validate_refs
    BASE.validate_sink_output = validate_sink_output
    BASE.validate_taint_output = validate_taint_output


configure_base()

# Re-export the deterministic helpers used by preflight and evaluation.
input_index = BASE.input_index
input_rows = BASE.input_rows
request_root = BASE.request_root
result_root = BASE.result_root
execution_row = BASE.execution_row
packet_row = BASE.packet_row
packet_bytes = BASE.packet_bytes
prepare_sink_request = BASE.prepare_sink_request
prepare_taint_request = BASE.prepare_taint_request
prepare_all_sinks = BASE.prepare_all_sinks
materialize_workspace = BASE.materialize_workspace
effective_stage_result = BASE.effective_stage_result
run_request = BASE.run_request
run_with_transport_policy = BASE.run_with_transport_policy
run_pipeline = BASE.run_pipeline
compact = BASE.compact


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare-all-sinks")
    prepare_sink = sub.add_parser("prepare-sink")
    prepare_sink.add_argument("--pipeline-id", required=True)
    prepare_taint = sub.add_parser("prepare-taint")
    prepare_taint.add_argument("--pipeline-id", required=True)
    run = sub.add_parser("run-request")
    run.add_argument("request")
    pipeline = sub.add_parser("run-pipeline")
    pipeline.add_argument("--pipeline-id", required=True)
    sub.add_parser("run-all")
    args = parser.parse_args()
    run_config_path = config_path(args.config)
    if args.command == "prepare-all-sinks":
        for path in prepare_all_sinks(run_config_path):
            print(relative(path))
        return 0
    if args.command == "prepare-sink":
        print(relative(prepare_sink_request(args.pipeline_id, run_config_path)))
        return 0
    if args.command == "prepare-taint":
        print(relative(prepare_taint_request(args.pipeline_id, run_config_path)))
        return 0
    if args.command == "run-request":
        request_path = repo_path(args.request)
        request = load_json(request_path)
        metadata = run_with_transport_policy(
            request_path, run_config_path, request["pipeline_id"], request["stage"]
        )
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1
    if args.command == "run-pipeline":
        result = run_pipeline(args.pipeline_id, run_config_path)
        print(json.dumps(compact(result), ensure_ascii=False, indent=2))
        return 0 if result["status"] in {"complete", "sink_filtered", "sink_insufficient"} else 1
    failures = 0
    for row in config(run_config_path)["execution_order"]:
        result = run_pipeline(row["pipeline_id"], run_config_path)
        print(json.dumps(compact(result), ensure_ascii=False), flush=True)
        failures += result["status"] == "failed"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
