#!/usr/bin/env python3
"""Recover completed turns rejected only by role-expression spelling checks."""

from __future__ import annotations

from copy import deepcopy
import importlib.util
import json
from pathlib import Path

from common56 import EXP_DIR, REPO_ROOT, load_json, sha256_file, write_json


RUNNER_PATH = EXP_DIR / "tools/run_taint.py"
SPEC = importlib.util.spec_from_file_location("experiment56_run_taint", RUNNER_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load experiment-56 runner")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)

ADJUDICATION = EXP_DIR / "evaluation/expression-adjudication-spec-v1.json"
TASK_INDEX = EXP_DIR / "results/task-index-v1.json"


def main() -> int:
    spec = load_json(ADJUDICATION)
    tasks = {item["claim_id"]: item for item in load_json(TASK_INDEX)["tasks"]}
    summaries = []
    for row in spec["attempts"]:
        root = REPO_ROOT / row["result_dir"]
        metadata_path = root / "metadata.json"
        output_path = root / "output.txt"
        audit_path = root / "tool-audit.jsonl"
        if sha256_file(metadata_path) != row["metadata_sha256"]:
            raise RuntimeError("metadata hash differs")
        if sha256_file(output_path) != row["output_sha256"]:
            raise RuntimeError("output hash differs")
        if sha256_file(audit_path) != row["tool_audit_sha256"]:
            raise RuntimeError("tool audit hash differs")
        metadata = load_json(metadata_path)
        if metadata["claim_id"] != row["claim_id"] or not metadata["turn_started"] or not metadata["turn_completed"]:
            raise RuntimeError("attempt identity or completion state differs")
        if metadata["status"] != "failed" or not all("resolved role expression changed" in item for item in metadata["errors"]):
            raise RuntimeError("attempt was not rejected solely by expression spelling")

        request = load_json(REPO_ROOT / metadata["request_path"])
        task = load_json(REPO_ROOT / tasks[row["claim_id"]]["input"]["path"])
        raw = json.loads(output_path.read_text(encoding="utf-8"))
        audits = runner.base.base50.load_audits(audit_path)
        expected = {item["role_id"]: item["expression"] for item in task["role_alignment"]["roles"]}
        actual = {item["role_ref"]: item["expression"] for item in raw["resolved_roles"]}
        allowed = {item["role_ref"]: item for item in row["equivalences"]}
        if set(actual) != set(expected):
            raise RuntimeError("resolved role identity changed")
        for role_ref in expected:
            if actual[role_ref] == expected[role_ref]:
                continue
            equivalence = allowed.get(role_ref)
            if not equivalence or equivalence["expected_expression"] != expected[role_ref] or equivalence["actual_expression"] != actual[role_ref]:
                raise RuntimeError(f"unapproved expression change: {role_ref}")
        if set(allowed) != {role_ref for role_ref in expected if actual[role_ref] != expected[role_ref]}:
            raise RuntimeError("adjudication contains unused or missing equivalences")

        shadow = deepcopy(raw)
        for item in shadow["resolved_roles"]:
            item["expression"] = expected[item["role_ref"]]
        runner.validate_raw(shadow, request, audits)
        verdict = runner.convert_verdict(raw, task["claim_snapshot"])
        write_json(root / "parsed.json", raw)
        write_json(root / "verdict.json", verdict)
        resolution = {
            "schema_version": "role-expression-attempt-resolution-v1",
            "request_id": request["request_id"],
            "claim_id": row["claim_id"],
            "resolution": "accepted_without_model_retry",
            "reason": "The completed output preserved every role identity and changed only the hash-bound, reviewed expression aliases listed in the adjudication spec.",
            "semantic_output_modified": False,
            "model_retry_performed": False,
            "raw_metadata_sha256": row["metadata_sha256"],
            "raw_output_sha256": row["output_sha256"],
            "tool_audit_sha256": row["tool_audit_sha256"],
            "adjudication_spec_sha256": sha256_file(ADJUDICATION),
            "equivalences": row["equivalences"],
            "authorization_status": raw["authorization_status"],
            "activation_status": raw["activation_status"],
            "risk_direction": raw["risk_direction"],
        }
        write_json(root / "resolution.json", resolution)
        summaries.append({"claim_id": row["claim_id"], "status": "accepted_without_model_retry", "authorization_status": raw["authorization_status"], "risk_direction": raw["risk_direction"]})
    print(json.dumps({"status": "pass", "recovered": len(summaries), "attempts": summaries}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
