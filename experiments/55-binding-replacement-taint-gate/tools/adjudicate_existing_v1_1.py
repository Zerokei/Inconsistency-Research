#!/usr/bin/env python3
"""Deterministically recover completed outputs whose failed read was superseded."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys
from typing import Any

from common55 import EXP_DIR, REPO_ROOT, load_json, sha256_file, validate_schema, write_json


RUNNER_PATH = EXP_DIR / "tools/run_taint.py"
SPEC = importlib.util.spec_from_file_location("experiment55_runner", RUNNER_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load experiment-55 runner")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


RAW_ROOT = EXP_DIR / "results/raw/BR-GATE-v1"
RAW_SCHEMA = load_json(EXP_DIR / "schema/model-taint-output-v1.schema.json")


def query_ids(values: list[str]) -> set[str]:
    return {
        match.group(0)
        for value in values
        for match in [re.match(r"Q\d+", value)]
        if match
    }


def interval_covered(failed: dict[str, Any], successful: list[dict[str, Any]]) -> tuple[bool, list[str]]:
    if failed["tool"] != "read_source":
        return False, []
    arguments = failed["arguments"]
    source = arguments.get("source")
    start = arguments.get("start")
    end = arguments.get("end")
    if not source or not isinstance(start, int) or not isinstance(end, int):
        return False, []
    ranges = sorted(
        (item["arguments"]["start"], item["arguments"]["end"], item["query_id"])
        for item in successful
        if item["tool"] == "read_source"
        and item["arguments"].get("source") == source
        and isinstance(item["arguments"].get("start"), int)
        and isinstance(item["arguments"].get("end"), int)
    )
    cursor = start
    used = []
    for left, right, query_id in ranges:
        if right < cursor or left > cursor:
            continue
        cursor = max(cursor, right + 1)
        used.append(query_id)
        if cursor > end:
            return True, used
    return False, []


def recover(path: Path, *, check: bool) -> dict[str, Any]:
    request = load_json(path)
    root = RAW_ROOT / request["request_id"]
    metadata = load_json(root / "metadata.json")
    if not metadata.get("turn_started") or not metadata.get("turn_completed"):
        raise RuntimeError("only completed model turns can be adjudicated")
    if metadata.get("errors") != ["query log cites missing or failed query"]:
        raise RuntimeError(f"unexpected original failure: {metadata.get('errors')}")
    raw = load_json(root / "output.txt")
    validate_schema(raw, RAW_SCHEMA)
    if raw["claim_id"] != request["claim_id"]:
        raise RuntimeError("claim identity mismatch")
    task = runner.load_task_for_request(request)
    expected = runner.expected_atom(task["claim_snapshot"])
    for key, value in expected.items():
        actual = raw["binding_assessment"][key]
        if (runner.normalize(actual) != runner.normalize(value)) if key.endswith("expression") else (actual != value):
            raise RuntimeError(f"atom mismatch: {key}")
    if raw["binding_assessment"]["atom_consistency"] != "exact":
        raise RuntimeError("atom was not adjudicated exactly")

    audits = [json.loads(line) for line in (root / "tool-audit.jsonl").read_text(encoding="utf-8").splitlines() if line]
    by_id = {item["query_id"]: item for item in audits}
    all_ids = set(by_id)
    successful = [item for item in audits if not item["is_error"]]
    successful_ids = {item["query_id"] for item in successful}
    logged_ids = query_ids(raw["query_log"])
    evidence_ids = query_ids(raw["evidence_used"])
    if not (logged_ids | evidence_ids).issubset(all_ids):
        raise RuntimeError("model output cites a query that was never executed")
    superseded = []
    for query_id in sorted((logged_ids | evidence_ids) - successful_ids):
        failed = by_id[query_id]
        covered, replacements = interval_covered(failed, successful)
        log_text = " ".join(item for item in raw["query_log"] if item.startswith(query_id))
        explicit_failure = any(word in log_text.lower() for word in ("failed", "rejected", "error", "no facts relied"))
        if query_id in evidence_ids and not covered:
            raise RuntimeError(f"failed evidence query is not superseded: {query_id}")
        if query_id not in evidence_ids and not explicit_failure and not covered:
            raise RuntimeError(f"failed query is not honestly represented: {query_id}")
        superseded.append(
            {
                "failed_query_id": query_id,
                "cited_as_evidence": query_id in evidence_ids,
                "explicitly_logged_as_failure": explicit_failure,
                "coverage_replacements": replacements,
            }
        )
    if not any(item["tool"] == "audit_principal_bindings" and not item["is_error"] for item in audits):
        raise RuntimeError("required binding audit is absent")

    # Reuse the frozen status, atom, and output-consistency checks while replacing
    # only the original successful-query-only rule with the audited rule above.
    mechanism = raw["mechanism_state"]
    policy = raw["policy_state"]
    overall = raw["overall_status"]
    direction = raw["resolved_direction"]
    if overall in {"confirmed", "conditional"} and mechanism != "confirmed":
        raise RuntimeError("positive status lacks confirmed mechanism")
    if overall == "confirmed" and (policy != "supported" or direction not in {"escape", "blocked", "mixed"}):
        raise RuntimeError("confirmed status is inconsistent")
    if overall == "conditional" and policy not in {"requires_project_semantics", "requires_deployment", "insufficient_source"}:
        raise RuntimeError("conditional status is inconsistent")
    if overall == "refuted" and not (direction == "none" and (mechanism == "refuted" or policy == "rejected")):
        raise RuntimeError("refuted status is inconsistent")
    if overall == "unresolved" and (mechanism != "unresolved" or direction != "unknown"):
        raise RuntimeError("unresolved status is inconsistent")

    verdict = runner.convert_verdict(raw, task["claim_snapshot"])
    parsed_path = root / "parsed.json"
    verdict_path = root / "verdict.json"
    write_json(parsed_path, raw, check=check)
    write_json(verdict_path, verdict, check=check)
    resolution = {
        "schema_version": "binding-replacement-attempt-resolution-v1.1",
        "request_id": request["request_id"],
        "claim_id": request["claim_id"],
        "raw_metadata_sha256": sha256_file(root / "metadata.json"),
        "raw_output_sha256": sha256_file(root / "output.txt"),
        "tool_audit_sha256": sha256_file(root / "tool-audit.jsonl"),
        "resolution": "accepted_without_model_retry",
        "reason": "Every failed read was either explicitly logged as failed and unused, or its requested source interval was fully superseded by successful bounded reads.",
        "superseded_queries": superseded,
        "mechanism_state": verdict["mechanism_state"],
        "policy_state": verdict["policy_state"],
        "overall_status": verdict["overall_status"],
        "resolved_direction": verdict["resolved_direction"],
    }
    write_json(root / "resolution.json", resolution, check=check)
    return resolution


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    recovered = []
    for request_path in sorted((EXP_DIR / "requests/BR-GATE-v1").glob("*.json")):
        request = load_json(request_path)
        root = RAW_ROOT / request["request_id"]
        metadata_path = root / "metadata.json"
        if not metadata_path.is_file():
            continue
        metadata = load_json(metadata_path)
        if metadata.get("errors") == ["query log cites missing or failed query"]:
            recovered.append(recover(request_path, check=args.check))
    print(json.dumps({"status": "pass", "recovered": len(recovered), "claims": [item["claim_id"] for item in recovered]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
