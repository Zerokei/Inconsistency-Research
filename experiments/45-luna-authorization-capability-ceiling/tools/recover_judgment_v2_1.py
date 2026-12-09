#!/usr/bin/env python3
"""Recover completed J outputs rejected by the arm-agnostic v2 interface check.

Raw attempt directories remain untouched.  Recovery is allowed only for the
exact fail-closed Code Mode diagnostic emitted on the intentionally tool-free J
arm, after a completed turn with no tool use.
"""

from __future__ import annotations

import json
from pathlib import Path

import run_model as v1
import run_model_v2_1 as v21
from common45 import EXP_DIR, load_json, relative, sha256_bytes, sha256_file, write_json


RAW = EXP_DIR / "results/raw/smoke-v2.1"
OUTPUT = EXP_DIR / "results/recovered/smoke-v2.1"
SUMMARY = EXP_DIR / "results/smoke-v2.1-j-recovery-summary.json"
EXPECTED_DIAGNOSTIC = (
    "Code Mode is unavailable because code-mode host is disabled. Code mode will fail closed; "
    "enable `features.code_mode_host` and install `codex-code-mode-host`."
)


def recover(directory: Path) -> dict[str, object]:
    metadata_path = directory / "metadata.json"
    events_path = directory / "events.jsonl"
    metadata = load_json(metadata_path)
    if metadata.get("arm") != "J" or metadata.get("status") != "failed":
        raise RuntimeError(f"not a failed J attempt: {directory.name}")
    if not metadata.get("turn_started") or not metadata.get("turn_completed"):
        raise RuntimeError(f"J turn was not complete: {directory.name}")
    if metadata.get("tool_events") or metadata.get("tool_audit_count"):
        raise RuntimeError(f"tool-free J isolation was violated: {directory.name}")
    if metadata.get("fatal_interface_errors") != [EXPECTED_DIAGNOSTIC]:
        raise RuntimeError(f"unexpected J failure reason: {directory.name}")

    messages: list[str] = []
    for line in events_path.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        item = event.get("item", {})
        if isinstance(item, dict) and item.get("type") == "agent_message":
            text = item.get("text")
            if isinstance(text, str):
                messages.append(text)
    if not messages:
        raise RuntimeError(f"completed J turn has no agent message: {directory.name}")
    output = messages[-1]
    parsed = json.loads(output)
    request_path = EXP_DIR.parents[1] / metadata["request_path"]
    request = load_json(request_path)
    v1.validate_output(request, parsed)

    destination = OUTPUT / directory.name
    write_json(destination / "parsed.json", parsed)
    record = {
        "schema_version": "luna-authorization-capability-j-recovery-v1",
        "status": "recovered_valid_output_from_completed_turn",
        "request_id": metadata["request_id"],
        "logical_attempt_id": metadata["logical_attempt_id"],
        "raw_metadata": {"path": relative(metadata_path), "sha256": sha256_file(metadata_path)},
        "raw_events": {"path": relative(events_path), "sha256": sha256_file(events_path)},
        "request": {"path": relative(request_path), "sha256": sha256_file(request_path)},
        "parsed": {
            "path": relative(destination / "parsed.json"),
            "sha256": sha256_file(destination / "parsed.json"),
        },
        "output_sha256": sha256_bytes(output.encode()),
        "verdict": parsed["verdict"],
        "finding_count": len(parsed["findings"]),
        "runner_false_positive": EXPECTED_DIAGNOSTIC,
        "claim_boundary": "Recovery validates the already completed model message against the frozen request schema. It does not rerun, modify, or reinterpret the model turn.",
    }
    write_json(destination / "recovery.json", record)
    return record


def main() -> int:
    v21.config()
    directories = sorted(path for path in RAW.glob("smoke-v2.1-j-*") if path.is_dir())
    if len(directories) != 3:
        raise RuntimeError(f"expected three J attempts, found {len(directories)}")
    records = [recover(path) for path in directories]
    summary = {
        "schema_version": "luna-authorization-capability-j-recovery-summary-v1",
        "status": "pass",
        "model_calls": 0,
        "raw_attempts_modified": 0,
        "recovered_outputs": len(records),
        "schema_valid_outputs": len(records),
        "records": records,
    }
    write_json(SUMMARY, summary)
    print(json.dumps({
        "status": summary["status"],
        "recovered_outputs": len(records),
        "verdicts": [record["verdict"] for record in records],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
