"""Persist batch progress and assemble raw outputs when detection terminates.

This process never calls a model, starts a container, or sends a notification.
It keeps the long-running batch's completion accounting independent of chat.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time

from summarize_raw_detection import summarize


def write_atomic(path: Path, document: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def observe(run: Path) -> dict | None:
    try:
        batch = json.loads((run / "batch-result.json").read_text())
        metas = [json.loads(path.read_text()) for path in run.glob("roots/*/detect/output/calls/*.cli-meta.json")]
    except (OSError, json.JSONDecodeError):
        return None
    usage = Counter()
    for meta in metas:
        usage.update(meta.get("usage") or {})
    return {"observed_utc": datetime.now(timezone.utc).isoformat(),
            "run_id": batch["run_id"], "batch_status": batch["status"],
            "roots_checkpointed": len(batch["entries"]),
            "root_statuses": dict(Counter(entry["status"] for entry in batch["entries"])),
            "cli_tasks_with_meta": len(metas),
            "cli_task_statuses": dict(Counter(meta["status"] for meta in metas)),
            "token_usage": dict(usage),
            "global_tasks_remaining_at_root_checkpoint": batch.get("global_tasks_remaining"),
            "checkpoint_note": "In-flight root calls appear in CLI metadata before the batch root checkpoint is updated."}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "index", "source-map", "run", "output-dir"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--poll-seconds", default=30, type=int)
    args = p.parse_args()
    if not 1 <= args.poll_seconds <= 60:
        p.error("poll-seconds must be between 1 and 60")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    lock = args.output_dir / "watcher.lock"
    descriptor = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        handle.write(str(os.getpid()) + "\n")
    while True:
        observation = observe(args.run)
        if observation is None:
            time.sleep(args.poll_seconds)
            continue
        write_atomic(args.output_dir / "progress.json", observation)
        if observation["batch_status"] != "running":
            report = summarize(args.plan.resolve(), args.index.resolve(), args.source_map.resolve(), args.run.resolve())
            output = args.output_dir / "raw-summary-final.json"
            if output.exists():
                raise FileExistsError("Final summaries must not be overwritten")
            write_atomic(output, report)
            manifest_path = args.plan.parent / "manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["status"] = "detection_" + observation["batch_status"]
            manifest["budget"]["live_tasks_started"] = report["summary"]["actual_cli_tasks"]
            manifest["execution"]["final_raw_summary"] = str(output.relative_to(args.plan.parent))
            manifest["execution"]["terminal_summary"] = report["summary"]
            manifest["execution"]["ended_observed_utc"] = observation["observed_utc"]
            write_atomic(manifest_path, manifest)
            print(json.dumps(report["summary"], ensure_ascii=False), flush=True)
            return 0
        time.sleep(args.poll_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
