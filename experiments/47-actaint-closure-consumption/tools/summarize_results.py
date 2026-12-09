#!/usr/bin/env python3
"""Aggregate all 48 effective experiment-47 pipelines without adjudicating GT."""

from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
from typing import Any

from common47 import EXP_DIR, load_json, relative, sha256_file, write_json


RUN_V1 = load_json(EXP_DIR / "config/run-v1.json")
RECOVERY = load_json(EXP_DIR / "results/citation-recovery-v1.json")
CANARY = load_json(EXP_DIR / "results/run-v1-canary-recovery.json")
OUTPUT = EXP_DIR / "results/model-summary-v1.json"


def artifact(path: Path) -> dict[str, Any]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def raw_root(pipeline_id: str, stage: str) -> Path:
    if pipeline_id.startswith("p01-"):
        return EXP_DIR / "results/raw/run-v1" / f"run-v1-{pipeline_id}-{stage}"
    if stage == "taint" and pipeline_id in {
        "p35-closure-203ee8a2a7ba2c49",
        "p40-source-d76379f747cddaa8",
    }:
        return EXP_DIR / "results/raw/run-v1.2" / f"run-v1.2-{pipeline_id}-{stage}"
    return EXP_DIR / "results/raw/run-v1.1" / f"run-v1.1-{pipeline_id}-{stage}"


def recovery_rows() -> dict[tuple[str, str], dict[str, Any]]:
    rows = {(row["pipeline_id"], row["stage"]): row for row in RECOVERY["records"]}
    rows[(CANARY["pipeline_id"], CANARY["stage"])] = {
        "pipeline_id": CANARY["pipeline_id"],
        "stage": CANARY["stage"],
        "recovered_parsed": None,
        "parsed": CANARY["parsed"],
        "status": CANARY["status"],
    }
    return rows


RECOVERIES = recovery_rows()


def effective_stage(pipeline_id: str, stage: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    root = raw_root(pipeline_id, stage)
    metadata_path = root / "metadata.json"
    metadata = load_json(metadata_path)
    recovered = RECOVERIES.get((pipeline_id, stage))
    if recovered and recovered.get("parsed") is not None:
        parsed = recovered["parsed"]
        parsed_artifact = CANARY["raw_output"]
        status = "recovered_without_model_rerun"
    elif recovered:
        parsed_path = EXP_DIR.parents[1] / recovered["recovered_parsed"]["path"]
        parsed = load_json(parsed_path)
        parsed_artifact = artifact(parsed_path)
        status = "recovered_without_model_rerun"
    else:
        parsed_path = root / "parsed.json"
        parsed = load_json(parsed_path)
        parsed_artifact = artifact(parsed_path)
        status = "ok"
    return parsed, metadata, {
        "effective_status": status,
        "parsed": parsed_artifact,
        "metadata": artifact(metadata_path),
        "raw_metadata_status": metadata["status"],
    }


def add_usage(total: Counter, usage: dict[str, Any]) -> None:
    for key in ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens", "reasoning_output_tokens"):
        total[key] += int(usage.get(key, 0))


def main() -> int:
    rows: list[dict[str, Any]] = []
    usage_by_arm: dict[str, Counter] = defaultdict(Counter)
    usage_by_stage: dict[str, Counter] = defaultdict(Counter)
    verdict_counts: dict[str, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
    for pipeline in RUN_V1["execution_order"]:
        pipeline_id = pipeline["pipeline_id"]
        sink, sink_metadata, sink_artifacts = effective_stage(pipeline_id, "sink")
        taint, taint_metadata, taint_artifacts = effective_stage(pipeline_id, "taint")
        add_usage(usage_by_arm[pipeline["arm"]], sink_metadata.get("usage", {}))
        add_usage(usage_by_arm[pipeline["arm"]], taint_metadata.get("usage", {}))
        add_usage(usage_by_stage["sink"], sink_metadata.get("usage", {}))
        add_usage(usage_by_stage["taint"], taint_metadata.get("usage", {}))
        verdict_counts[pipeline["arm"]][pipeline["task_kind"]][taint["verdict"]] += 1
        rows.append({
            **pipeline,
            "sink_status": sink["status"],
            "sink_count": len(sink["sinks"]),
            "verdict": taint["verdict"],
            "finding_count": len(taint["findings"]),
            "sink_review_summary": sink["review_summary"],
            "taint_review_summary": taint["review_summary"],
            "sink_artifacts": sink_artifacts,
            "taint_artifacts": taint_artifacts,
        })

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[row["parent_task_id"]].append(row)
    pairs: list[dict[str, Any]] = []
    for parent, members in groups.items():
        by_arm = {row["arm"]: row for row in members}
        if set(by_arm) != {"SOURCE", "CLOSURE"}:
            raise RuntimeError(f"incomplete pair: {parent}")
        source = by_arm["SOURCE"]
        closure = by_arm["CLOSURE"]
        pairs.append({
            "parent_task_id": parent,
            "task_kind": source["task_kind"],
            "case_id": source["case_id"],
            "control_id": source.get("control_id"),
            "source_pipeline_id": source["pipeline_id"],
            "closure_pipeline_id": closure["pipeline_id"],
            "source_sink_count": source["sink_count"],
            "closure_sink_count": closure["sink_count"],
            "sink_count_delta": closure["sink_count"] - source["sink_count"],
            "source_verdict": source["verdict"],
            "closure_verdict": closure["verdict"],
            "verdict_changed": source["verdict"] != closure["verdict"],
        })
    pairs.sort(key=lambda item: min(
        row["order"] for row in rows if row["parent_task_id"] == item["parent_task_id"]
    ))

    calls = len(rows) * 2
    recovered_stages = sum(
        row[stage]["effective_status"] == "recovered_without_model_rerun"
        for row in rows
        for stage in ("sink_artifacts", "taint_artifacts")
    )
    report = {
        "schema_version": "actaint-closure-model-summary-v1",
        "status": "complete_unadjudicated",
        "scope": {
            "relations": len(pairs),
            "pipelines": len(rows),
            "model_turns": calls,
            "source_pipelines": sum(row["arm"] == "SOURCE" for row in rows),
            "closure_pipelines": sum(row["arm"] == "CLOSURE" for row in rows),
            "finding_relations": sum(pair["task_kind"] == "finding" for pair in pairs),
            "legal_control_relations": sum(pair["task_kind"] == "legal_control" for pair in pairs),
            "recovered_stages_without_model_rerun": recovered_stages,
        },
        "verdict_counts": {
            arm: {kind: dict(counts) for kind, counts in kinds.items()}
            for arm, kinds in verdict_counts.items()
        },
        "usage_by_arm": {arm: dict(values) for arm, values in usage_by_arm.items()},
        "usage_by_stage": {stage: dict(values) for stage, values in usage_by_stage.items()},
        "pair_summary": {
            "verdict_changed": sum(pair["verdict_changed"] for pair in pairs),
            "closure_more_sinks": sum(pair["sink_count_delta"] > 0 for pair in pairs),
            "closure_same_sinks": sum(pair["sink_count_delta"] == 0 for pair in pairs),
            "closure_fewer_sinks": sum(pair["sink_count_delta"] < 0 for pair in pairs),
        },
        "pairs": pairs,
        "pipelines": rows,
    }
    write_json(OUTPUT, report, immutable=OUTPUT.exists())
    print(json.dumps({
        "status": report["status"],
        "scope": report["scope"],
        "verdict_counts": report["verdict_counts"],
        "pair_summary": report["pair_summary"],
        "usage_by_arm": report["usage_by_arm"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
