#!/usr/bin/env python3
"""Run the remaining J tasks with exact nonfatal diagnostic handling."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
from typing import Any

from common46 import EXP_DIR, load_json, relative, repo_path, sha256_file, write_json
import run_model as v1


DEFAULT_CONFIG = EXP_DIR / "config/run-v1.1.json"
ALLOWED_PREFIXES = (
    "Under-development features enabled: skip_host_skill_discovery.",
    "Exceeded skills context budget.",
)


class RunnerV11Error(v1.RunnerError):
    pass


def config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    value = load_json(path)
    if value.get("schema_version") != "j-only-run-v1.1" or value.get("status") != "frozen_before_first_model_turn":
        raise RunnerV11Error("run-v1.1 config is not frozen")
    if value.get("model") != "gpt-6-luna" or value.get("reasoning_effort") != "high":
        raise RunnerV11Error("model must remain gpt-6-luna / high")
    if value.get("concurrency") != 1 or value.get("automatic_semantic_retries") != 0:
        raise RunnerV11Error("concurrency or retry policy changed")
    if value.get("planned_main_tasks") != 22 or value.get("max_cli_tasks") != 44:
        raise RunnerV11Error("v1.1 task cardinality changed")
    if value.get("allowed_tools"):
        raise RunnerV11Error("J-only tasks must expose no tools")
    for binding in value["bindings"].values():
        if sha256_file(repo_path(binding["path"])) != binding["sha256"]:
            raise RunnerV11Error(f"frozen binding changed: {binding['path']}")
    if sha256_file(repo_path(value["parent_run"]["path"])) != value["parent_run"]["sha256"]:
        raise RunnerV11Error("parent run changed")
    if sha256_file(repo_path(value["recovered_completed_turns"]["path"])) != value["recovered_completed_turns"]["sha256"]:
        raise RunnerV11Error("recovery changed")
    rows = value["execution_order"]
    if len(rows) != 22 or len({row["attempt_id"] for row in rows}) != 22:
        raise RunnerV11Error("v1.1 must contain 22 unique remaining attempts")
    return value


def config_path(value: str | None) -> Path:
    if value is None:
        return DEFAULT_CONFIG
    path = repo_path(value)
    path.relative_to((EXP_DIR / "config").resolve())
    return path


def request_id(attempt_id: str, retry_suffix: str | None = None) -> str:
    value = f"run-v1.1-{attempt_id}"
    if retry_suffix:
        if retry_suffix != "preturn1":
            raise RunnerV11Error("only preturn1 retry is allowed")
        value += f"-{retry_suffix}"
    return value


@contextmanager
def bindings():
    original_config = v1.config
    original_request_id = v1.request_id
    original_parse_events = v1.parse_events

    def parse_events(path: Path, metadata: dict[str, Any]) -> None:
        original_parse_events(path, metadata)
        retained = []
        for item in metadata["item_errors"]:
            message = str(item.get("message", ""))
            if message.startswith(ALLOWED_PREFIXES):
                metadata["nonfatal_interface_diagnostics"].append(item)
            else:
                retained.append(item)
        metadata["item_errors"] = retained

    v1.config = config
    v1.request_id = request_id
    v1.parse_events = parse_events
    try:
        yield
    finally:
        v1.config = original_config
        v1.request_id = original_request_id
        v1.parse_events = original_parse_events


def prepare_request(attempt_id: str, path: Path = DEFAULT_CONFIG, retry_suffix: str | None = None) -> Path:
    with bindings():
        return v1.prepare_request(attempt_id, path, retry_suffix)


def prepare_all(path: Path = DEFAULT_CONFIG) -> list[Path]:
    with bindings():
        return v1.prepare_all(path)


def run_request(path: Path, config_path_value: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    with bindings():
        metadata = v1.run_request(path, config_path_value)
    metadata["runner_revision"] = "v1.1"
    metadata_path = v1.result_root(config(config_path_value)) / metadata["request_id"] / "metadata.json"
    write_json(metadata_path, metadata)
    return metadata


def compact(metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        "logical_attempt_id": metadata["logical_attempt_id"],
        "request_id": metadata["request_id"],
        "task_kind": metadata["task_kind"],
        "status": metadata["status"],
        "turn_started": metadata["turn_started"],
        "verdict": metadata.get("model_verdict"),
        "findings": metadata.get("finding_count"),
        "usage": metadata.get("usage"),
        "errors": metadata["errors"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare-all")
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--attempt-id", required=True)
    prepare.add_argument("--retry-suffix")
    run = sub.add_parser("run")
    run.add_argument("request")
    sub.add_parser("run-all")
    args = parser.parse_args()
    path = config_path(args.config)
    if args.command == "prepare-all":
        for value in prepare_all(path):
            print(relative(value))
        return 0
    if args.command == "prepare":
        print(relative(prepare_request(args.attempt_id, path, args.retry_suffix)))
        return 0
    if args.command == "run":
        with v1.exclusive_slot():
            metadata = run_request(repo_path(args.request), path)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1

    failures = 0
    for request in prepare_all(path):
        with v1.exclusive_slot():
            metadata = run_request(request, path)
        print(json.dumps(compact(metadata), ensure_ascii=False), flush=True)
        if metadata["status"] == "ok":
            continue
        if not metadata["turn_started"] and not metadata.get("retry_of"):
            retry = prepare_request(metadata["logical_attempt_id"], path, "preturn1")
            with v1.exclusive_slot():
                retry_metadata = run_request(retry, path)
            print(json.dumps(compact(retry_metadata), ensure_ascii=False), flush=True)
            failures += retry_metadata["status"] != "ok"
        else:
            failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

