#!/usr/bin/env python3
"""Apply frozen-oracle manual decisions to experiment-47 paired outputs."""

from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
from typing import Any

from common47 import EXP_DIR, load_json, repo_path, write_json


SUMMARY = EXP_DIR / "results/model-summary-v1.json"
DECISIONS = EXP_DIR / "evaluation/manual-decisions-v1.json"
ORACLE = EXP_DIR.parents[0] / "46-j-only-authorization-judgment/evaluation/oracle-v1.json"
INPUT_INDEX = EXP_DIR / "results/input-index-v1.json"
OUTPUT = EXP_DIR / "evaluation/adjudication-v1.json"


CONTROL_RESULT = {
    "vulnerability_supported": "fp",
    "no_vulnerability_supported": "tn",
    "insufficient_evidence": "control_abstain",
}
PATH_RANK = {"missed": 0, "partial": 1, "complete": 2}


def cross_contract_by_parent(summary: dict[str, Any], index: dict[str, Any]) -> dict[str, bool]:
    inputs = {row["task_id"]: row for row in index["model_visible_inputs"]}
    result: dict[str, bool] = {}
    for pair in summary["pairs"]:
        pipeline = next(
            row for row in summary["pipelines"]
            if row["pipeline_id"] == pair["closure_pipeline_id"]
        )
        packet = load_json(repo_path(inputs[pipeline["task_id"]]["input"]["path"]))
        contracts = {
            frame.get("contract")
            for frame in packet["relation"]["frames"]
            if frame.get("contract")
        }
        result[pair["parent_task_id"]] = len(contracts) > 1
    return result


def main() -> int:
    summary = load_json(SUMMARY)
    decisions = load_json(DECISIONS)
    oracle = load_json(ORACLE)
    index = load_json(INPUT_INDEX)
    oracle_cases = {row["case_id"]: row for row in oracle["targets"]}
    if set(decisions["findings"]) != {row["case_id"] for row in oracle["targets"] if row["task_kind"] == "finding"}:
        raise RuntimeError("manual decision set does not match frozen finding Oracle")
    cross_contract = cross_contract_by_parent(summary, index)
    rows: list[dict[str, Any]] = []
    metrics: dict[str, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
    for pipeline in summary["pipelines"]:
        arm = pipeline["arm"]
        base = {
            "pipeline_id": pipeline["pipeline_id"],
            "parent_task_id": pipeline["parent_task_id"],
            "arm": arm,
            "task_kind": pipeline["task_kind"],
            "case_id": pipeline["case_id"],
            "control_id": pipeline.get("control_id"),
            "model_verdict": pipeline["verdict"],
            "cross_contract": cross_contract[pipeline["parent_task_id"]],
        }
        if pipeline["task_kind"] == "finding":
            decision = decisions["findings"][pipeline["case_id"]]
            expected_verdict = oracle_cases[pipeline["case_id"]]["expected_verdict"]
            if expected_verdict != "vulnerability_supported":
                raise RuntimeError("finding Oracle verdict changed")
            row = {
                **base,
                "strict_result": decision["strict_result"],
                "target_mechanism_match": decision["target_mechanism_match"],
                "sink_target_covered": decision["sink_target_covered"][arm],
                "path_status": decision["path_status"][arm],
                "evidence_ceiling": decision["evidence_ceiling"],
                "attribution": decision["attribution"],
            }
            if (row["strict_result"] == "tp") != row["target_mechanism_match"]:
                raise RuntimeError("TP and target-mechanism decision disagree")
            metrics[arm]["finding_strict"][row["strict_result"]] += 1
            metrics[arm]["finding_path"][row["path_status"]] += 1
            metrics[arm]["finding_sink"]["covered" if row["sink_target_covered"] else "missed"] += 1
            if row["cross_contract"]:
                metrics[arm]["cross_contract_finding"][row["strict_result"]] += 1
        else:
            strict = CONTROL_RESULT[pipeline["verdict"]]
            row = {
                **base,
                "strict_result": strict,
                "benign_boundary_result": "matched" if strict == "tn" else ("violated" if strict == "fp" else "unresolved"),
                "attribution": decisions.get("control_notes", {}).get(pipeline["case_id"], "Verdict scored against the frozen legal-control relation."),
            }
            metrics[arm]["control_strict"][strict] += 1
            if row["cross_contract"]:
                metrics[arm]["cross_contract_control"][strict] += 1
        rows.append(row)

    by_pipeline = {row["pipeline_id"]: row for row in rows}
    pair_rows: list[dict[str, Any]] = []
    for pair in summary["pairs"]:
        source = by_pipeline[pair["source_pipeline_id"]]
        closure = by_pipeline[pair["closure_pipeline_id"]]
        item = {
            **pair,
            "cross_contract": cross_contract[pair["parent_task_id"]],
            "source_strict_result": source["strict_result"],
            "closure_strict_result": closure["strict_result"],
            "strict_result_changed": source["strict_result"] != closure["strict_result"],
        }
        if pair["task_kind"] == "finding":
            item.update({
                "source_path_status": source["path_status"],
                "closure_path_status": closure["path_status"],
                "path_rank_delta": PATH_RANK[closure["path_status"]] - PATH_RANK[source["path_status"]],
                "source_sink_target_covered": source["sink_target_covered"],
                "closure_sink_target_covered": closure["sink_target_covered"],
            })
        pair_rows.append(item)

    report = {
        "schema_version": "actaint-closure-adjudication-v1",
        "status": "complete",
        "primary_rule": decisions["policy"]["finding"],
        "control_rule": decisions["policy"]["control"],
        "claim_boundary": "Focused, locator-selected relation evaluation; not project-level autonomous recall. Cross-contract is measured, cross-file is not because all registered snapshots are flattened to one source id per relation.",
        "summary": {
            arm: {metric: dict(values) for metric, values in groups.items()}
            for arm, groups in metrics.items()
        },
        "paired_effect": {
            "finding_strict_improvements": sum(
                pair["task_kind"] == "finding" and pair["source_strict_result"] != "tp" and pair["closure_strict_result"] == "tp"
                for pair in pair_rows
            ),
            "finding_path_improvements": sum(pair.get("path_rank_delta", 0) > 0 for pair in pair_rows),
            "finding_path_regressions": sum(pair.get("path_rank_delta", 0) < 0 for pair in pair_rows),
            "control_abstain_to_tn": sum(
                pair["task_kind"] == "legal_control"
                and pair["source_strict_result"] == "control_abstain"
                and pair["closure_strict_result"] == "tn"
                for pair in pair_rows
            ),
            "new_control_fp_from_closure": sum(
                pair["task_kind"] == "legal_control"
                and pair["source_strict_result"] != "fp"
                and pair["closure_strict_result"] == "fp"
                for pair in pair_rows
            ),
        },
        "rows": rows,
        "pairs": pair_rows,
    }
    write_json(OUTPUT, report, immutable=OUTPUT.exists())
    print(json.dumps({
        "status": report["status"],
        "summary": report["summary"],
        "paired_effect": report["paired_effect"],
        "cross_contract_relations": sum(cross_contract.values()),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
