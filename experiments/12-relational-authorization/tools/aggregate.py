#!/usr/bin/env python3
"""Create an immutable, zero-model summary of the five final v10 Luna evaluations."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
EXPECTED_SAMPLES = [f"sample-{i:02d}" for i in range(1, 6)]
FINAL_DETECT_SUFFIX = "-detect-v10-luna1"


class AggregateError(ValueError):
    """Saved evidence does not satisfy the final aggregation contract."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AggregateError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise AggregateError(f"expected a JSON object: {path}")
    return value


def load_evaluator():
    path = HERE / "tools" / "evaluate.py"
    spec = importlib.util.spec_from_file_location("ac12_aggregate_evaluator", path)
    if spec is None or spec.loader is None:
        raise AggregateError(f"cannot load offline evaluator: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def _bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise AggregateError(f"cannot read {path}: {exc}") from exc


def sum_token_usage(stages: dict[str, dict[str, int]]) -> dict[str, int]:
    return {
        key: sum(values.get(key, 0) for values in stages.values())
        for key in sorted({key for values in stages.values() for key in values})
    }


def _validate_run(sample_id: str, stage: str, run_id: str) -> dict[str, Any]:
    request_path = HERE / "requests" / f"{run_id}.json"
    metadata_path = HERE / "results" / "raw" / run_id / "metadata.json"
    raw_dir = metadata_path.parent
    request = read_json(request_path)
    metadata = read_json(metadata_path)

    if request.get("request_id") != run_id or metadata.get("request_id") != run_id:
        raise AggregateError(f"request identity mismatch: {run_id}")
    if request.get("sample_id") != sample_id or metadata.get("sample_id") != sample_id:
        raise AggregateError(f"sample identity mismatch: {run_id}")
    if request.get("stage") != stage or metadata.get("stage") != stage:
        raise AggregateError(f"stage mismatch: {run_id}")
    if request.get("model") != "gpt-6-luna" or metadata.get("model") != "gpt-6-luna":
        raise AggregateError(f"non-Luna model in final run: {run_id}")
    if request.get("reasoning_effort") != "high" or metadata.get("reasoning_effort") != "high":
        raise AggregateError(f"wrong reasoning effort in final run: {run_id}")
    if metadata.get("status") != "ok" or metadata.get("exit_code") != 0:
        raise AggregateError(f"run did not complete successfully: {run_id}")
    if metadata.get("automatic_retries") != 0 or request.get("automatic_retries") != 0:
        raise AggregateError(f"retry policy drift in {run_id}")
    if request.get("tools") is not False:
        raise AggregateError(f"tools must be disabled in {run_id}")

    request_bytes = _bytes(request_path)
    request_hash = sha256(request_bytes)
    if metadata.get("request_path") != _relative(request_path):
        raise AggregateError(f"metadata request path mismatch: {run_id}")
    if metadata.get("request_sha256") != request_hash:
        raise AggregateError(f"request hash mismatch: {run_id}")

    output_path = raw_dir / "output.txt"
    output_bytes = _bytes(output_path)
    output_hash = sha256(output_bytes)
    if metadata.get("output_sha256") != output_hash:
        raise AggregateError(f"raw output hash mismatch: {run_id}")

    parsed_path = raw_dir / "parsed.json"
    parsed_bytes = _bytes(parsed_path)
    parsed = read_json(parsed_path)
    usage = metadata.get("usage")
    if not isinstance(usage, dict) or not usage:
        raise AggregateError(f"token usage missing: {run_id}")
    numeric_usage = {
        key: value for key, value in usage.items()
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    }
    if not numeric_usage:
        raise AggregateError(f"numeric token usage missing: {run_id}")

    return {
        "request_path": _relative(request_path),
        "request_sha256": request_hash,
        "metadata_path": _relative(metadata_path),
        "metadata_sha256": sha256(_bytes(metadata_path)),
        "raw_output_path": _relative(output_path),
        "raw_output_sha256": output_hash,
        "parsed_path": _relative(parsed_path),
        "parsed_sha256": sha256(parsed_bytes),
        "parsed": parsed,
        "usage": numeric_usage,
    }


def build_aggregate() -> dict[str, Any]:
    manifest = read_json(HERE / "manifest.json")
    spec = read_json(HERE / "evaluation" / "quickset-v1.json")
    input_index = read_json(HERE / "inputs" / "index.json")
    if manifest.get("detector", {}).get("model") != "gpt-6-luna":
        raise AggregateError("manifest primary model is not gpt-6-luna")
    if manifest.get("detector", {}).get("reasoning_effort") != "high":
        raise AggregateError("manifest reasoning effort is not high")

    spec_groups = {g.get("sample_id"): g for g in spec.get("groups", [])}
    manifest_groups = {g.get("sample_id"): g for g in manifest.get("groups", [])}
    if sorted(spec_groups) != EXPECTED_SAMPLES or sorted(manifest_groups) != EXPECTED_SAMPLES:
        raise AggregateError("final aggregation requires exactly sample-01 through sample-05")
    expected_gt_ids: list[str] = []
    for sample in EXPECTED_SAMPLES:
        spec_gt = [gt.get("gt_id") for gt in spec_groups[sample].get("ground_truth", [])]
        manifest_gt_count = manifest_groups[sample].get("canonical_gt_count")
        if len(spec_gt) != manifest_gt_count or any(not isinstance(x, str) for x in spec_gt):
            raise AggregateError(f"manifest/spec GT mismatch for {sample}")
        expected_gt_ids.extend(spec_gt)
    declared_total = manifest.get("evaluation", {}).get("canonical_gt_total")
    if len(expected_gt_ids) != 8 or declared_total != 8 or len(set(expected_gt_ids)) != 8:
        raise AggregateError("canonical GT set must contain exactly 8 unique identities")

    evaluator = load_evaluator()
    summaries: list[dict[str, Any]] = []
    task_runs: list[dict[str, Any]] = []
    totals = {
        "tp": 0,
        "fn": 0,
        "unknown": 0,
        "fp": 0,
        "unresolved_extra": 0,
        "reported": 0,
        "source_ref_issues": 0,
    }
    stage_usage: dict[str, dict[str, int]] = {}

    for sample in EXPECTED_SAMPLES:
        detect_id = sample + FINAL_DETECT_SUFFIX
        policy_id = sample + "-policy-v1-luna1"
        policy_run = _validate_run(sample, "policy", policy_id)
        detect_run = _validate_run(sample, "detect", detect_id)
        # The registered request is also bound to the final detector prompt.
        request_doc = read_json(HERE / "requests" / f"{detect_id}.json")
        if request_doc.get("instructions_path") != "experiments/12-relational-authorization/prompts/detect-v10.md":
            raise AggregateError(f"final detect request is not prompt v10: {detect_id}")

        eval_path = HERE / "results" / "evaluations" / f"{detect_id}.json"
        adjudication_path = HERE / "evaluation" / "adjudications" / f"{detect_id}.json"
        evaluation = read_json(eval_path)
        adjudication = read_json(adjudication_path)
        recomputed = evaluator.evaluate(sample, detect_run["parsed"], adjudication, spec=spec, input_index=input_index)
        if evaluation != recomputed:
            raise AggregateError(f"saved evaluation differs from offline recomputation: {sample}")
        if evaluation.get("sample_id") != sample:
            raise AggregateError(f"evaluation sample mismatch: {sample}")
        expected_for_sample = set(spec_groups[sample]["ground_truth"][i]["gt_id"]
                                  for i in range(len(spec_groups[sample]["ground_truth"])))
        decisions = evaluation.get("canonical_gt", {}).get("decisions", {})
        if set(decisions) != expected_for_sample:
            raise AggregateError(f"evaluation GT IDs differ from canonical spec: {sample}")

        gt = evaluation["canonical_gt"]
        findings = evaluation["findings"]
        sample_counts = {
            "tp": gt["tp"], "fn": gt["fn"], "unknown": gt["unknown"],
            "fp": findings["false_positives"],
            "unresolved_extra": findings["unresolved_extra"],
            "reported": findings["reported"],
            "source_ref_issues": len(evaluation.get("diagnostics", {}).get("source_ref_issues", [])),
        }
        control_reviews = evaluation.get("negative_control_reviews", [])
        if not control_reviews or any(item.get("decision") != "held" for item in control_reviews):
            raise AggregateError(f"negative-control review is missing or not held: {sample}")
        for key, value in sample_counts.items():
            totals[key] += value
        summaries.append({
            "sample_id": sample,
            "family": manifest_groups[sample].get("family"),
            "canonical_gt_total": evaluation["canonical_gt_total"],
            "counts": sample_counts,
            "evaluation_path": _relative(eval_path),
            "evaluation_sha256": sha256(_bytes(eval_path)),
            "adjudication_path": _relative(adjudication_path),
            "adjudication_sha256": sha256(_bytes(adjudication_path)),
            "detect_run_id": detect_id,
            "detect_request_sha256": detect_run["request_sha256"],
            "detect_output_sha256": detect_run["raw_output_sha256"],
            "detect_parsed_sha256": detect_run["parsed_sha256"],
            "policy_run_id": policy_id,
            "policy_request_sha256": policy_run["request_sha256"],
            "policy_output_sha256": policy_run["raw_output_sha256"],
            "policy_parsed_sha256": policy_run["parsed_sha256"],
        })
        for stage, run in (("policy", policy_run), ("detect", detect_run)):
            usage_acc = stage_usage.setdefault(stage, {})
            for key, value in run["usage"].items():
                usage_acc[key] = usage_acc.get(key, 0) + int(value)
            task_runs.append({
                "request_id": run["request_path"].rsplit("/", 1)[-1][:-5],
                "stage": stage,
                "request_path": run["request_path"],
                "request_sha256": run["request_sha256"],
                "metadata_path": run["metadata_path"],
                "metadata_sha256": run["metadata_sha256"],
                "usage": run["usage"],
            })

    invariant = totals["tp"] + totals["fn"] + totals["unknown"]
    if invariant != len(expected_gt_ids):
        raise AggregateError(f"TP + FN + unknown invariant failed: {invariant} != {len(expected_gt_ids)}")
    if totals["tp"] != len(expected_gt_ids) or totals["fn"] != 0 or totals["unknown"] != 0:
        raise AggregateError("final detector has not met the 8/8 canonical-GT target")
    if totals["fp"] != 0:
        raise AggregateError("final detector has a confirmed false positive")
    return {
        "schema_version": 1,
        "aggregate_kind": "final_v10_luna1_development_regression",
        "created_by": "tools/aggregate.py",
        "selection": {
            "samples": EXPECTED_SAMPLES,
            "model": "gpt-6-luna",
            "reasoning_effort": "high",
            "detect_prompt": "detect-v10",
            "counting_unit": "canonical_ground_truth",
            "blind_validation": False,
        },
        "canonical_gt": {
            "total": len(expected_gt_ids),
            "ids": expected_gt_ids,
            "tp": totals["tp"], "fn": totals["fn"], "unknown": totals["unknown"],
            "invariant": f"{totals['tp']} + {totals['fn']} + {totals['unknown']} = {len(expected_gt_ids)}",
        },
        "finding_counts": {
            "reported": totals["reported"],
            "confirmed_fp": totals["fp"],
            "unresolved_extra": totals["unresolved_extra"],
        },
        "quality_diagnostics": {
            "source_ref_issues": totals["source_ref_issues"],
            "note": "Citation diagnostics are reported separately from semantic GT attribution.",
        },
        "execution": {
            "cli_tasks": len(task_runs),
            "runs": task_runs,
            "token_usage_by_stage": stage_usage,
            "token_usage_total": sum_token_usage(stage_usage),
        },
        "samples": summaries,
        "provenance": {
            "manifest_path": _relative(HERE / "manifest.json"),
            "manifest_sha256": sha256(_bytes(HERE / "manifest.json")),
            "quickset_path": _relative(HERE / "evaluation" / "quickset-v1.json"),
            "quickset_sha256": sha256(_bytes(HERE / "evaluation" / "quickset-v1.json")),
            "input_index_path": _relative(HERE / "inputs" / "index.json"),
            "input_index_sha256": sha256(_bytes(HERE / "inputs" / "index.json")),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="new JSON path; defaults to a unique timestamped aggregate")
    args = parser.parse_args()
    result = build_aggregate()
    output = args.output or (HERE / "results" / "aggregates" / "final-v10-luna1-complete.json")
    output = output.resolve()
    aggregate_dir = (HERE / "results" / "aggregates").resolve()
    try:
        output.relative_to(aggregate_dir)
    except ValueError as exc:
        raise AggregateError(f"output must be inside results/aggregates: {output}") from exc
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode()
    try:
        with output.open("xb") as handle:
            handle.write(payload)
    except FileExistsError as exc:
        raise AggregateError(f"refusing to overwrite existing aggregate: {output}") from exc
    print(json.dumps({
        "output": _relative(output),
        "samples": len(result["samples"]),
        "gt": result["canonical_gt"],
        "cli_tasks": result["execution"]["cli_tasks"],
        "token_usage_total": result["execution"]["token_usage_total"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AggregateError as exc:
        raise SystemExit(f"aggregate error: {exc}") from exc
