#!/usr/bin/env python3
"""Run remaining pipelines with a Schema-consistent non-positive finding validator."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
from typing import Any

from common47 import EXP_DIR, load_json, relative, repo_path, sha256_file
import run_model as v1


DEFAULT_CONFIG = EXP_DIR / "config/run-v1.1.json"


class RunnerV11Error(v1.RunnerError):
    pass


def config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    value = load_json(path)
    if value.get("schema_version") != "actaint-closure-run-v1.1":
        raise RunnerV11Error("unexpected run-v1.1 schema")
    if value.get("status") != "frozen_before_first_v1_1_model_turn":
        raise RunnerV11Error("run-v1.1 config is not frozen")
    if value.get("model") != "gpt-6-luna" or value.get("reasoning_effort") != "high":
        raise RunnerV11Error("model changed")
    if value.get("concurrency") != 1 or value.get("automatic_semantic_retries") != 0:
        raise RunnerV11Error("execution policy changed")
    if value.get("planned_pipelines") != 47 or value.get("planned_sink_tasks") != 47:
        raise RunnerV11Error("remaining pipeline count changed")
    if value.get("max_taint_tasks") != 47 or value.get("max_cli_tasks") != 188:
        raise RunnerV11Error("remaining task bound changed")
    if value.get("allowed_tools"):
        raise RunnerV11Error("tools are not allowed")
    for binding in value["bindings"].values():
        if sha256_file(repo_path(binding["path"])) != binding["sha256"]:
            raise RunnerV11Error(f"frozen binding changed: {binding['path']}")
    rows = value["execution_order"]
    if len(rows) != 47 or len({row["pipeline_id"] for row in rows}) != 47:
        raise RunnerV11Error("remaining execution order changed")
    return value


def request_id(pipeline_id: str, stage: str, retry_suffix: str | None = None) -> str:
    if stage not in {"sink", "taint"}:
        raise RunnerV11Error("invalid stage")
    value = f"run-v1.1-{pipeline_id}-{stage}"
    if retry_suffix:
        if retry_suffix != "preturn1":
            raise RunnerV11Error("only preturn1 retry is allowed")
        value += "-preturn1"
    return value


def validate_taint_output(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if parsed.get("schema_version") != "actaint-closure-taint-output-v1":
        raise RunnerV11Error("unexpected taint output schema")
    if parsed.get("task_id") != request["task_id"]:
        raise RunnerV11Error("taint task identity mismatch")
    verdict = parsed.get("verdict")
    findings = parsed.get("findings")
    if verdict not in {"vulnerability_supported", "no_vulnerability_supported", "insufficient_evidence"}:
        raise RunnerV11Error("invalid taint verdict")
    if not isinstance(findings, list):
        raise RunnerV11Error("findings must be an array")
    if verdict == "vulnerability_supported" and not findings:
        raise RunnerV11Error("positive verdict requires at least one finding")
    sink_binding = request.get("sink_result")
    if not isinstance(sink_binding, dict):
        raise RunnerV11Error("taint request lacks sink binding")
    sink_path = repo_path(sink_binding["parsed_path"])
    if sha256_file(sink_path) != sink_binding["sha256"]:
        raise RunnerV11Error("bound sink result changed")
    known_sinks = {sink["sink_id"] for sink in load_json(sink_path)["sinks"]}
    for finding in findings:
        if not set(finding.get("sink_ids", [])).issubset(known_sinks):
            raise RunnerV11Error("taint finding refers to unknown sink")
        refs = list(finding.get("source_refs", []))
        refs.extend(step.get("source_ref", "") for step in finding.get("call_path", []))
        refs.extend(guard.get("source_ref", "") for guard in finding.get("guards", []))
        v1.validate_refs(request, [ref for ref in refs if ref])
    if not isinstance(parsed.get("review_summary"), str) or not parsed["review_summary"].strip():
        raise RunnerV11Error("taint review summary is empty")


@contextmanager
def bindings():
    original_config = v1.config
    original_request_id = v1.request_id
    original_validate = v1.validate_taint_output
    v1.config = config
    v1.request_id = request_id
    v1.validate_taint_output = validate_taint_output
    try:
        yield
    finally:
        v1.config = original_config
        v1.request_id = original_request_id
        v1.validate_taint_output = original_validate


def prepare_all_sinks(path: Path = DEFAULT_CONFIG) -> list[Path]:
    with bindings():
        return v1.prepare_all_sinks(path)


def run_pipeline(pipeline_id: str, path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    with bindings():
        return v1.run_pipeline(pipeline_id, path)


def compact(result: dict[str, Any]) -> dict[str, Any]:
    return v1.compact(result)


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare-all-sinks")
    pipeline = sub.add_parser("run-pipeline")
    pipeline.add_argument("--pipeline-id", required=True)
    sub.add_parser("run-all")
    args = parser.parse_args()
    if args.command == "prepare-all-sinks":
        for path in prepare_all_sinks():
            print(relative(path))
        return 0
    if args.command == "run-pipeline":
        result = run_pipeline(args.pipeline_id)
        print(json.dumps(compact(result), ensure_ascii=False, indent=2))
        return 0 if result["status"] in {"complete", "sink_filtered", "sink_insufficient"} else 1
    failures = 0
    for row in config()["execution_order"]:
        result = run_pipeline(row["pipeline_id"])
        print(json.dumps(compact(result), ensure_ascii=False), flush=True)
        failures += result["status"] == "failed"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
