#!/usr/bin/env python3
"""Seal an externally interrupted experiment-14 attempt without resampling it."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_once(path: Path, data: bytes) -> None:
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"existing artifact differs: {path}")
        return
    path.write_bytes(data)


def main() -> int:
    if len(sys.argv) not in {2, 3}:
        raise SystemExit("usage: finalize_interrupted.py ATTEMPT_ID [REASON]")
    attempt_id = sys.argv[1]
    reason = sys.argv[2] if len(sys.argv) == 3 else "user_requested_model_switch_to_gpt-6-luna"
    directory = HERE / "results" / "raw" / attempt_id
    metadata = directory / "metadata.json"
    if not metadata.is_file():
        raise ValueError(f"attempt metadata missing: {attempt_id}")
    meta = json.loads(metadata.read_text(encoding="utf-8"))
    if meta.get("status") not in {"starting", "running"}:
        raise ValueError(f"attempt is already terminal: {meta.get('status')}")
    events_path = directory / "events.jsonl"
    events = events_path.read_text(encoding="utf-8").splitlines() if events_path.exists() else []
    decoded = []
    for line in events:
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            decoded.append(value)
    turn_started = any(item.get("type") == "turn.started" for item in decoded)
    turn_completed = any(item.get("type") == "turn.completed" for item in decoded)
    usage = next((item.get("usage", {}) for item in reversed(decoded) if item.get("type") == "turn.completed"), {})
    if turn_completed:
        raise ValueError("completed turn must be finalized by the runner, not interruption recovery")
    output = directory / "output.txt"
    stderr = directory / "stderr.log"
    for path in (events_path, stderr, output):
        if not path.exists():
            path.touch()
    usage_path = directory / "usage.json"
    write_once(usage_path, (json.dumps(usage, ensure_ascii=False, indent=2) + "\n").encode())
    meta.update({
        "status": "user_interrupted",
        "turn_started": turn_started,
        "turn_completed": False,
        "usage": usage,
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "interruption_reason": reason,
    })
    errors = list(meta.get("errors", []))
    errors.append("user_interrupted_after_turn_start" if turn_started else "user_interrupted_before_turn_start")
    meta["errors"] = errors
    artifacts = {path.name: sha256(path.read_bytes()) for path in sorted(directory.iterdir()) if path.is_file() and path.name not in {"metadata.json", "hashes.json"}}
    request_path = ROOT / meta["request_path"]
    request = json.loads(request_path.read_text(encoding="utf-8"))
    hashes = {
        "request_sha256": sha256(request_path.read_bytes()),
        "instructions_sha256": request["instructions_sha256"],
        "schema_sha256": request["schema_sha256"],
        "source_bundle_sha256": request["source_bundle_sha256"],
        "artifacts": artifacts,
        "terminal_classification": "user_interrupted_started_turn" if turn_started else "user_interrupted_pre_turn",
    }
    hashes_path = directory / "hashes.json"
    if hashes_path.exists():
        existing = json.loads(hashes_path.read_text(encoding="utf-8"))
        if existing.get("request_sha256") != hashes["request_sha256"] or existing.get("artifacts") != hashes["artifacts"]:
            raise ValueError("runner hashes do not bind the interrupted artifacts")
    else:
        write_once(hashes_path, (json.dumps(hashes, ensure_ascii=False, indent=2) + "\n").encode())
    interruption = {
        "attempt_id": attempt_id,
        "classification": hashes["terminal_classification"],
        "reason": meta["interruption_reason"],
        "turn_started": turn_started,
        "events_sha256": sha256(events_path.read_bytes()),
        "runner_hashes_sha256": sha256(hashes_path.read_bytes()),
    }
    write_once(directory / "interruption.json", (json.dumps(interruption, ensure_ascii=False, indent=2) + "\n").encode())
    temporary = metadata.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(metadata)
    print(json.dumps({"attempt_id": attempt_id, "status": meta["status"], "turn_started": turn_started}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
