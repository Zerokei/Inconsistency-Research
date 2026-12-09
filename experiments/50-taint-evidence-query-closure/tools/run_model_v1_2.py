#!/usr/bin/env python3
"""Run smoke v1.2 with separated candidate and confirmed-finding semantics."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path

from common50 import EXP_DIR, load_json, parse_anchor, relative, repo_path
import run_model as base


DEFAULT_CONFIG = EXP_DIR / "config/smoke-run-v1.2.json"


def _merged_intervals(values: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[list[int]] = []
    for start, end in sorted(values):
        if not merged or start > merged[-1][1] + 1:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    return [(start, end) for start, end in merged]


def _ref_allowed(ref: str, line_counts: dict[str, int], intervals: dict[str, list[tuple[int, int]]]) -> bool:
    source_id, start, end = parse_anchor(ref)
    if source_id not in line_counts or end > line_counts[source_id]:
        return False
    return any(left <= start and right >= end for left, right in _merged_intervals(intervals.get(source_id, [])))


def validate_output_v2_2(request: dict, parsed: dict, audits: list[dict]) -> None:
    if parsed.get("schema_version") != "taint-evidence-output-v2.2" or parsed.get("task_id") != request["task_id"]:
        raise base.RunnerError("output schema or task identity mismatch")

    final = parsed["final_verdict"]
    mechanism = parsed["mechanism_verdict"]
    direction = parsed["direction"]
    findings = parsed["findings"]
    candidates = parsed["candidate_assessments"]
    dispositions = [item["disposition"] for item in candidates]

    if final == "vulnerability_supported":
        if mechanism != "supported" or direction not in {"escape", "blocked", "mixed"} or not findings:
            raise base.RunnerError("positive verdict lacks supported mechanism, violation direction, or finding")
        if "vulnerability_supported" not in dispositions:
            raise base.RunnerError("positive verdict lacks a supported candidate assessment")
    elif findings:
        raise base.RunnerError("non-positive verdict must not emit confirmed findings")

    if final == "no_vulnerability_supported":
        if mechanism != "refuted" or direction != "none":
            raise base.RunnerError("negative verdict must refute the mechanism with violation direction none")
        if not candidates or any(value != "refuted" for value in dispositions):
            raise base.RunnerError("negative verdict requires every material candidate to be refuted")

    if final == "insufficient_evidence":
        if mechanism == "refuted" or direction == "none":
            raise base.RunnerError("insufficient verdict cannot claim all mechanisms are refuted")
        if "vulnerability_supported" in dispositions:
            raise base.RunnerError("insufficient verdict cannot contain a final supported candidate")
        if not any(value in {"mechanism_supported_verdict_unresolved", "unresolved"} for value in dispositions):
            raise base.RunnerError("insufficient verdict lacks an unresolved candidate assessment")
        if mechanism == "supported" and direction not in {"escape", "blocked", "mixed"}:
            raise base.RunnerError("supported mechanism requires a concrete source-level direction")
        if mechanism == "unresolved" and direction != "unknown":
            raise base.RunnerError("unresolved mechanism requires unknown violation direction")

    query_ids = {item["query_id"] for item in audits if not item["is_error"]}
    visible_intervals = base._intervals_from_packet(request)
    for audit in audits:
        if audit["is_error"]:
            continue
        for ref in audit.get("source_refs", []):
            source_id, start, end = parse_anchor(ref)
            visible_intervals.setdefault(source_id, []).append((start, end))

    obligations = parsed["evidence_obligations"]
    unresolved_material = []
    obligation_ids: set[str] = set()
    for obligation in obligations:
        identity = obligation["obligation_id"]
        if identity in obligation_ids:
            raise base.RunnerError("duplicate obligation id")
        obligation_ids.add(identity)
        if not set(obligation["query_ids"]).issubset(query_ids):
            raise base.RunnerError("obligation cites missing or failed query")
        if obligation["status"] in {"ambiguous", "unavailable"}:
            if obligation["evidence_ceiling"] == "source_confirmable":
                raise base.RunnerError("unresolved obligation has source-confirmable ceiling")
            if obligation["materiality"] == "material":
                unresolved_material.append(obligation)
        for ref in obligation["source_refs"]:
            if not _ref_allowed(ref, request["source_line_counts"], visible_intervals):
                raise base.RunnerError(f"obligation citation was not supplied: {ref}")

    if final == "insufficient_evidence":
        if not unresolved_material:
            raise base.RunnerError("insufficient verdict lacks material unresolved obligation")
        if any(not item["query_ids"] for item in unresolved_material):
            raise base.RunnerError("material unresolved obligation was not queried")
        if parsed["overall_evidence_ceiling"] == "source_confirmable":
            raise base.RunnerError("insufficient verdict has source-confirmable overall ceiling")

    packet = load_json(repo_path(base.task_rows(base.input_index(base.config(repo_path(request["run_config"]["path"]))))[request["task_id"]]["input"]["path"]))
    known_sinks = {item["sink_id"] for item in packet["frozen_sink_output"].get("sinks", [])}

    candidate_ids: set[str] = set()
    for candidate in candidates:
        identity = candidate["candidate_id"]
        if identity in candidate_ids:
            raise base.RunnerError("duplicate candidate id")
        candidate_ids.add(identity)
        if not set(candidate["sink_ids"]).issubset(known_sinks):
            raise base.RunnerError("candidate cites unknown Sink identity")
        if not set(candidate["query_ids"]).issubset(query_ids):
            raise base.RunnerError("candidate cites missing or failed query")
        for ref in candidate["source_refs"]:
            if not _ref_allowed(ref, request["source_line_counts"], visible_intervals):
                raise base.RunnerError(f"candidate citation was not supplied: {ref}")

    for finding in findings:
        if not set(finding["sink_ids"]).issubset(known_sinks):
            raise base.RunnerError("finding cites unknown Sink identity")
        refs = list(finding["source_refs"])
        refs.extend(item["source_ref"] for item in finding["call_path"])
        refs.extend(item["source_ref"] for item in finding["guards"])
        for ref in refs:
            if not _ref_allowed(ref, request["source_line_counts"], visible_intervals):
                raise base.RunnerError(f"finding citation was not supplied: {ref}")


@contextmanager
def bindings():
    previous = base.validate_output
    base.validate_output = validate_output_v2_2
    try:
        yield
    finally:
        base.validate_output = previous


def config_path(value: str | None) -> Path:
    return base.config_path(value) if value else DEFAULT_CONFIG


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
        with bindings(), base.exclusive_slot():
            metadata = base.run_request(repo_path(args.request), selected_config)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1
    failures = 0
    for path in base.prepare_all(selected_config):
        with bindings(), base.exclusive_slot():
            metadata = base.run_request(path, selected_config)
        print(json.dumps({
            "logical_attempt_id": metadata["logical_attempt_id"],
            "status": metadata["status"],
            "verdict": metadata.get("model_verdict"),
            "mechanism": metadata.get("mechanism_verdict"),
            "direction": metadata.get("direction"),
            "tool_calls": metadata.get("tool_audit_count"),
            "usage": metadata.get("usage"),
            "errors": metadata["errors"],
        }, ensure_ascii=False), flush=True)
        failures += metadata["status"] != "ok"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
