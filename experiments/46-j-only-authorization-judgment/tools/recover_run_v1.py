#!/usr/bin/env python3
"""Losslessly recover the two completed turns from the halted run-v1 queue."""

from __future__ import annotations

import json
from pathlib import Path

from common46 import EXP_DIR, load_json, relative, repo_path, sha256_bytes, sha256_file, write_json
import run_model


OUTPUT = EXP_DIR / "results/run-v1-recovery.json"
ALLOWED_DIAGNOSTICS = (
    "Under-development features enabled: skip_host_skill_discovery.",
    "Code Mode is unavailable because code-mode host is disabled.",
    "Exceeded skills context budget.",
)


def event_data(path: Path) -> tuple[dict, str]:
    started = completed = False
    usage = {}
    messages = []
    diagnostics = []
    unexpected = []
    tool_events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event.get("type") == "turn.started":
            started = True
        elif event.get("type") == "turn.completed":
            completed = True
            usage = event.get("usage", {})
        elif event.get("type") in {"turn.failed", "error"}:
            unexpected.append(event)
        item = event.get("item", {})
        if not isinstance(item, dict):
            continue
        if item.get("type") == "agent_message":
            messages.append(item.get("text", ""))
        elif item.get("type") == "error":
            message = str(item.get("message", ""))
            if message.startswith(ALLOWED_DIAGNOSTICS):
                diagnostics.append(item)
            else:
                unexpected.append(item)
        elif item.get("type") not in {None, "reasoning"}:
            tool_events.append(item)
    if not started or not completed or unexpected or tool_events or len(messages) != 1:
        raise RuntimeError(f"event stream is not losslessly recoverable: {path}")
    return {"turn_started": started, "turn_completed": completed, "usage": usage, "diagnostics": diagnostics}, messages[0]


def main() -> int:
    config = run_model.config()
    requests = {row["attempt_id"]: run_model.prepare_request(row["attempt_id"]) for row in config["execution_order"]}
    raw = run_model.result_root(config)
    available = sorted(raw.glob("*/events.jsonl"))
    if len(available) != 2:
        raise RuntimeError(f"expected exactly two halted run-v1 event streams, got {len(available)}")
    rows = []
    for events in available:
        destination = events.parent
        metadata = load_json(destination / "metadata.json")
        request_path = repo_path(metadata["request_path"])
        request = load_json(request_path)
        if requests[request["logical_attempt_id"]] != request_path:
            raise RuntimeError("recovered request is not frozen")
        event_meta, event_output = event_data(events)
        output_path = destination / "output.txt"
        if output_path.exists():
            output = output_path.read_text(encoding="utf-8")
            if output != event_output:
                raise RuntimeError("output file and final agent message differ")
            source = "output.txt_and_agent_message"
        else:
            output = event_output
            source = "agent_message_after_parent_interrupt"
        parsed = json.loads(output)
        run_model.validate_output(request, parsed)
        recovered = destination / "parsed.recovered.json"
        write_json(recovered, parsed, immutable=recovered.exists())
        rows.append({
            "logical_attempt_id": request["logical_attempt_id"],
            "request_id": request["request_id"],
            "task_id": request["task_id"],
            "task_kind": request["task_kind"],
            "case_id": request["case_id"],
            "control_id": request.get("control_id"),
            "original_metadata_status": metadata["status"],
            "recovery_source": source,
            "output_sha256": sha256_bytes(output.encode()),
            "parsed": {"path": relative(recovered), "sha256": sha256_file(recovered)},
            "verdict": parsed["verdict"],
            "finding_count": len(parsed["findings"]),
            **event_meta,
        })
    result = {
        "schema_version": "j-only-run-v1-recovery",
        "model_calls": 2,
        "semantic_retries": 0,
        "rows": sorted(rows, key=lambda row: row["logical_attempt_id"]),
        "summary": {
            "event_streams": len(rows),
            "turns_started": sum(row["turn_started"] for row in rows),
            "turns_completed": sum(row["turn_completed"] for row in rows),
            "schema_valid_outputs": len(rows),
        },
        "claim_boundary": "The original metadata remains unchanged. Recovery accepts only a completed event stream with one schema-valid final agent_message, no tool event, and only exact allowlisted diagnostics.",
    }
    write_json(OUTPUT, result, immutable=OUTPUT.exists())
    print(json.dumps(result["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

