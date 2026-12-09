#!/usr/bin/env python3
"""Run two first-attempt Taint turns from citation-recovered Sink outputs."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
from typing import Any

from common47 import EXP_DIR, load_json, relative, repo_path, sha256_file
import run_model as v1
import run_model_v1_1 as v11


DEFAULT_CONFIG = EXP_DIR / "config/run-v1.2.json"


class RunnerV12Error(v1.RunnerError):
    pass


def config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    value = load_json(path)
    if value.get("schema_version") != "actaint-closure-run-v1.2":
        raise RunnerV12Error("unexpected run-v1.2 schema")
    if value.get("status") != "frozen_before_first_v1_2_model_turn":
        raise RunnerV12Error("run-v1.2 config is not frozen")
    if value.get("model") != "gpt-6-luna" or value.get("reasoning_effort") != "high":
        raise RunnerV12Error("model changed")
    if value.get("concurrency") != 1 or value.get("automatic_semantic_retries") != 0:
        raise RunnerV12Error("execution policy changed")
    if value.get("planned_sink_tasks") != 0 or value.get("planned_taint_tasks") != 2:
        raise RunnerV12Error("stage cardinality changed")
    if value.get("max_cli_tasks") != 2 or value.get("allowed_tools"):
        raise RunnerV12Error("task bound or tool policy changed")
    if len(value.get("execution_order", [])) != 2:
        raise RunnerV12Error("execution order changed")
    for binding in value["bindings"].values():
        if sha256_file(repo_path(binding["path"])) != binding["sha256"]:
            raise RunnerV12Error(f"frozen binding changed: {binding['path']}")
    for sink in value["recovered_sinks"].values():
        if sha256_file(repo_path(sink["path"])) != sink["sha256"]:
            raise RunnerV12Error("recovered sink changed")
    return value


def request_id(pipeline_id: str, stage: str, retry_suffix: str | None = None) -> str:
    if stage != "taint" or retry_suffix is not None:
        raise RunnerV12Error("run-v1.2 permits only first-attempt Taint requests")
    return f"run-v1.2-{pipeline_id}-taint"


@contextmanager
def bindings():
    original_config = v1.config
    original_request_id = v1.request_id
    original_validate = v1.validate_taint_output
    v1.config = config
    v1.request_id = request_id
    v1.validate_taint_output = v11.validate_taint_output
    try:
        yield
    finally:
        v1.config = original_config
        v1.request_id = original_request_id
        v1.validate_taint_output = original_validate


def execution_row(run_config: dict[str, Any], pipeline_id: str) -> dict[str, Any]:
    rows = {row["pipeline_id"]: row for row in run_config["execution_order"]}
    if pipeline_id not in rows:
        raise RunnerV12Error("pipeline is not frozen")
    return rows[pipeline_id]


def prepare_taint_request(pipeline_id: str, path: Path = DEFAULT_CONFIG) -> Path:
    run_config = config(path)
    pipeline = execution_row(run_config, pipeline_id)
    with bindings():
        row = v1.packet_row(run_config, pipeline["task_id"])
        sink_binding = run_config["recovered_sinks"][pipeline_id]
        sink_output = load_json(repo_path(sink_binding["path"]))
        if sink_output.get("status") != "sinks_identified" or not sink_output.get("sinks"):
            raise RunnerV12Error("recovered result is not a usable Sink output")
        payload = v1.build_taint_payload(pipeline["task_id"], row, sink_output)
        rid = request_id(pipeline_id, "taint")
        payload_path = v1.request_root(run_config) / "payloads" / f"{rid}.txt"
        request = v1.request_common(path, pipeline, row, "taint", payload_path, payload, None)
        request["sink_result"] = {
            "request_id": f"citation-recovery:{pipeline_id}",
            "parsed_path": sink_binding["path"],
            "sha256": sink_binding["sha256"],
        }
        return v1.write_payload_and_request(run_config, request, payload)


def run_pipeline(pipeline_id: str, path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    request = prepare_taint_request(pipeline_id, path)
    with bindings(), v1.exclusive_slot():
        metadata = v1.run_request(request, path)
    return {
        "pipeline_id": pipeline_id,
        "status": "complete" if metadata["status"] == "ok" else "failed",
        "verdict": metadata.get("model_verdict"),
        "findings": metadata.get("finding_count"),
        "usage": metadata.get("usage"),
        "errors": metadata.get("errors", []),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pipeline-id")
    args = parser.parse_args()
    rows = config()["execution_order"]
    if args.pipeline_id:
        rows = [execution_row(config(), args.pipeline_id)]
    failures = 0
    for row in rows:
        result = run_pipeline(row["pipeline_id"])
        print(json.dumps(result, ensure_ascii=False), flush=True)
        failures += result["status"] == "failed"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
