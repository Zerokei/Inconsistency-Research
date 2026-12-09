#!/usr/bin/env python3
"""Independent evidence-sufficiency evaluation for experiment 28."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

from planner import load_config, load_runtimes, task_metrics
from utils28 import (
    EXP_DIR,
    load_json,
    rel,
    repo_path,
    sha256_bytes,
    sha256_file,
    verify_binding,
    write_json,
)


GT_ORACLE = Path(
    "experiments/27-semantic-authorization-detector/evaluation/gt-entry-oracle-v1.json"
)
DEFAULT_REQUIREMENTS = EXP_DIR / "evaluation/evidence-requirements-v2.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", type=Path, default=EXP_DIR / "config/task-planner-v10.json"
    )
    parser.add_argument(
        "--run-index", type=Path, default=EXP_DIR / "results/tasks-v10/index.json"
    )
    parser.add_argument(
        "--requirements", type=Path, default=DEFAULT_REQUIREMENTS
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=EXP_DIR / "evaluation/evidence-sufficiency-v2.json",
    )
    return parser.parse_args()


def _entry_groups_match(task: dict[str, Any], finding: dict[str, Any]) -> bool:
    entries = set(task["seeds"]["entry_refs"])
    return all(entries.intersection(group) for group in finding["entry_groups"])


def _task_source_info(
    task: dict[str, Any], catalog_by_ref: dict[str, dict[str, Any]]
) -> tuple[set[str], list[str], dict[str, set[str]]]:
    symbols: set[str] = set()
    names: list[str] = []
    roles: dict[str, set[str]] = {}
    for binding in task["source_unit_refs"]:
        unit = catalog_by_ref[binding["source_unit_ref"]]
        symbols.add(unit["symbol_ref"])
        if unit.get("canonical_name"):
            names.append(unit["canonical_name"])
        roles[unit["symbol_ref"]] = set(binding["roles"])
    return symbols, names, roles


def _requirement_checks(
    task: dict[str, Any], requirement: dict[str, Any], catalog_by_ref: dict[str, dict[str, Any]]
) -> dict[str, bool]:
    _, names, source_roles = _task_source_info(task, catalog_by_ref)
    checks: dict[str, bool] = {}
    family = requirement.get("required_task_family")
    checks["task_family"] = family is None or task["task_family"] == family
    name_groups = requirement.get("source_name_all_groups", [])
    checks["source_names"] = all(
        any(fragment in name for name in names for fragment in group)
        for group in name_groups
    )
    relation_kinds = set(requirement.get("required_relation_kinds", []))
    observed_relation_kinds = {
        kind
        for relation in task["observed_facts"]["relations"]
        for kind in relation.get("relation_kinds", [])
    }
    checks["relation_kinds"] = relation_kinds.issubset(observed_relation_kinds)
    authority_name = requirement.get("required_authority_name")
    authority = next(
        (
            item
            for item in task["observed_facts"]["authority_candidates"]
            if item.get("name") == authority_name
        ),
        None,
    )
    checks["authority_candidate"] = authority_name is None or bool(
        authority
        and authority.get("variable_ref") in source_roles
        and "address_like_authority_candidate"
        in source_roles[authority["variable_ref"]]
    )
    required_guard = requirement.get("required_guard")
    if required_guard:
        checks["guard_polarity"] = any(
            required_guard["raw_predicate_fragment"]
            in (item.get("raw_predicate") or "")
            and item.get("control_effect") == required_guard["control_effect"]
            and item.get("continuation_condition")
            == required_guard["continuation_condition"]
            for item in task["observed_facts"]["guards"]
        )
    else:
        checks["guard_polarity"] = True
    comparison = requirement.get("required_discarded_comparison_fragment")
    if comparison:
        checks["discarded_comparison"] = any(
            comparison in item.get("expression_statement", "")
            and not item.get("control_flow_enforcement_observed", True)
            for modifier in task["observed_facts"]["modifiers"]
            for item in modifier.get("unused_comparisons", [])
        )
    else:
        checks["discarded_comparison"] = True
    return checks


def main() -> int:
    args = parse_args()
    config = load_config(args.config)
    run_index = load_json(args.run_index)
    requirements = load_json(args.requirements)
    gt_oracle_path = repo_path(GT_ORACLE)
    gt_oracle = load_json(gt_oracle_path)
    verify_binding(
        requirements["bindings"]["gt_entry_oracle"]["path"],
        requirements["bindings"]["gt_entry_oracle"]["sha256"],
    )
    verify_binding(
        requirements["bindings"]["v2_evidence_audit"]["path"],
        requirements["bindings"]["v2_evidence_audit"]["sha256"],
    )
    requirement_by_key = {
        (item["opaque_project_id"], item["finding_id"]): item
        for item in requirements["requirements"]
    }
    runtime_by_project = {
        item.opaque_project_id: item for item in load_runtimes(config)
    }
    project_data: dict[str, dict[str, Any]] = {}
    integrity_errors: list[str] = []
    all_task_rows: list[dict[str, Any]] = []
    source_ranges_total = 0
    source_ranges_valid = 0
    selected_entries_covered: set[tuple[str, str]] = set()
    family_counts: Counter[str] = Counter()

    for project_row in run_index["projects"]:
        project_id = project_row["opaque_project_id"]
        if project_row["status"] != "success":
            integrity_errors.append(f"{project_id}:project_failed")
            continue
        runtime = runtime_by_project[project_id]
        task_index_path = repo_path(project_row["task_index"]["path"])
        catalog_path = repo_path(project_row["source_catalog"]["path"])
        if sha256_file(task_index_path) != project_row["task_index"]["sha256"]:
            integrity_errors.append(f"{project_id}:task_index_hash")
        if sha256_file(catalog_path) != project_row["source_catalog"]["sha256"]:
            integrity_errors.append(f"{project_id}:catalog_hash")
        task_index = load_json(task_index_path)
        catalog = load_json(catalog_path)
        catalog_by_ref = {
            item["source_unit_id"]: item for item in catalog["source_units"]
        }
        for unit in catalog["source_units"]:
            source_ranges_total += 1
            source_id = unit["source_id"]
            source_record = runtime.ctx.project.source_records[source_id]
            payload = runtime.ctx.project.source_bytes[source_id]
            start = int(unit["start"])
            end = start + int(unit["length"])
            valid = (
                source_record["sha256"] == unit["source_sha256"]
                and 0 <= start <= end <= len(payload)
                and payload[start:end].decode("utf-8") == unit["source_text"]
                and sha256_bytes(unit["source_text"].encode("utf-8"))
                == unit["text_sha256"]
            )
            if valid:
                source_ranges_valid += 1
            else:
                integrity_errors.append(
                    f"{project_id}:{unit['source_unit_id']}:source_integrity"
                )
        tasks = []
        for task_row in task_index["tasks"]:
            task_path = repo_path(task_row["path"])
            if sha256_file(task_path) != task_row["sha256"]:
                integrity_errors.append(f"{project_id}:{task_row['task_id']}:task_hash")
            task = load_json(task_path)
            missing = [
                item["source_unit_ref"]
                for item in task["source_unit_refs"]
                if item["source_unit_ref"] not in catalog_by_ref
            ]
            if missing:
                integrity_errors.append(
                    f"{project_id}:{task['task_id']}:missing_source_units:{missing}"
                )
            actual_metrics = task_metrics(task, catalog)
            for key in (
                "rendered_bytes",
                "source_text_bytes",
                "metadata_bytes",
                "rendered_sha256",
            ):
                if actual_metrics[key] != task_row[key]:
                    integrity_errors.append(
                        f"{project_id}:{task['task_id']}:{key}_mismatch"
                    )
            if abs(actual_metrics["source_share"] - task_row["source_share"]) > 1e-12:
                integrity_errors.append(
                    f"{project_id}:{task['task_id']}:source_share_mismatch"
                )
            for entry_ref in task["seeds"]["entry_refs"]:
                selected_entries_covered.add((project_id, entry_ref))
            family_counts[task["task_family"]] += 1
            all_task_rows.append({"opaque_project_id": project_id, **task_row})
            tasks.append(task)
        project_data[project_id] = {
            "runtime": runtime,
            "catalog": catalog,
            "catalog_by_ref": catalog_by_ref,
            "tasks": tasks,
            "task_index": task_index,
            "project_row": project_row,
        }

    finding_rows = []
    for finding in gt_oracle["findings"]:
        project_id = finding["opaque_project_id"]
        requirement = requirement_by_key[(project_id, finding["finding_id"])]
        data = project_data[project_id]
        eligible = [
            task for task in data["tasks"] if _entry_groups_match(task, finding)
        ]
        complete = []
        task_checks = []
        for task in eligible:
            symbols, _, source_roles = _task_source_info(
                task, data["catalog_by_ref"]
            )
            entry_source = all(
                any(
                    entry_ref in task["seeds"]["entry_refs"]
                    and any(
                        function_ref in symbols
                        and "entrypoint" in source_roles.get(function_ref, set())
                        for function_ref in data["runtime"].ctx.entry_by_ref[
                            entry_ref
                        ]["function_refs"]
                    )
                    for entry_ref in group
                )
                for group in finding["entry_groups"]
            )
            checks = _requirement_checks(task, requirement, data["catalog_by_ref"])
            checks["entry_source"] = entry_source
            passed = all(checks.values())
            if passed:
                complete.append(task["task_id"])
            task_checks.append(
                {"task_id": task["task_id"], "checks": checks, "complete": passed}
            )
        finding_rows.append(
            {
                "opaque_project_id": project_id,
                "finding_id": finding["finding_id"],
                "role": finding["role"],
                "entry_group_policy": finding["entry_group_policy"],
                "eligible_task_ids": [item["task_id"] for item in eligible],
                "complete_task_ids": complete,
                "evidence_complete": bool(complete),
                "task_checks": task_checks,
            }
        )

    control_rows = []
    for control in gt_oracle["legitimate_controls"]:
        data = project_data[control["opaque_project_id"]]
        matching = []
        for task in data["tasks"]:
            entries = set(task["seeds"]["entry_refs"])
            if not entries.intersection(control["entry_refs"]):
                continue
            symbols, _, _ = _task_source_info(task, data["catalog_by_ref"])
            if any(
                ref in entries
                and any(
                    fn in symbols
                    for fn in data["runtime"].ctx.entry_by_ref[ref]["function_refs"]
                )
                for ref in control["entry_refs"]
            ):
                matching.append(task["task_id"])
        control_rows.append(
            {
                "control_id": control["control_id"],
                "opaque_project_id": control["opaque_project_id"],
                "retained_task_ids": matching,
                "source_retained": bool(matching),
            }
        )

    source_shares = [row["source_share"] for row in all_task_rows]
    rendered_sizes = [row["rendered_bytes"] for row in all_task_rows]
    rendered_total = sum(rendered_sizes)
    source_total = sum(row["source_text_bytes"] for row in all_task_rows)
    metadata_total = sum(row["metadata_bytes"] for row in all_task_rows)
    exp27_total = sum(
        row["experiment27_input_bytes"]
        for row in run_index["projects"]
        if row["status"] == "success"
    )
    source_integrity_rate = (
        source_ranges_valid / source_ranges_total if source_ranges_total else 0.0
    )
    gt_complete = sum(item["evidence_complete"] for item in finding_rows)
    gates = config["acceptance_gates"]
    gate_results = {
        "projects_success": run_index["status_counts"].get("success", 0)
        == gates["projects_success"],
        "selected_entries_covered": len(selected_entries_covered)
        == gates["selected_entries_covered"],
        "exposed_gt_evidence_complete": gt_complete
        == gates["exposed_gt_evidence_complete"],
        "max_tasks": len(all_task_rows) <= gates["max_tasks"],
        "max_rendered_task_bytes": max(rendered_sizes, default=0)
        <= gates["max_rendered_task_bytes"],
        "median_source_share": median(source_shares)
        >= gates["median_source_share_min"],
        "source_integrity": source_integrity_rate
        == gates["source_integrity_rate"],
        "isolation": run_index["production_isolation"]["violation_count"]
        <= gates["isolation_violations_max"],
        "model_calls": run_index["model_calls"] == gates["model_calls"],
        "saved_integrity": not integrity_errors,
    }
    v1_index = load_json(EXP_DIR / "results/tasks-v1/index.json")
    v1_tasks = [
        task
        for project in v1_index["projects"]
        if project["status"] == "success"
        for task in load_json(repo_path(project["task_index"]["path"]))["tasks"]
    ]
    evaluation = {
        "schema_version": "authorization-source-task-evaluation-v1",
        "status": "pass" if all(gate_results.values()) else "fail",
        "model_calls": 0,
        "bindings": {
            "config": {
                "path": rel(args.config.resolve()),
                "sha256": sha256_file(args.config.resolve()),
            },
            "run_index": {
                "path": rel(args.run_index.resolve()),
                "sha256": sha256_file(args.run_index.resolve()),
            },
            "requirements": {
                "path": rel(args.requirements.resolve()),
                "sha256": sha256_file(args.requirements.resolve()),
            },
            "gt_entry_oracle": {
                "path": rel(gt_oracle_path),
                "sha256": sha256_file(gt_oracle_path),
            },
        },
        "summary": {
            "projects": run_index["status_counts"].get("success", 0),
            "tasks": len(all_task_rows),
            "task_families": dict(sorted(family_counts.items())),
            "selected_entries_covered": len(selected_entries_covered),
            "gt_evidence_complete": gt_complete,
            "gt_total": len(finding_rows),
            "legitimate_controls_source_retained": sum(
                item["source_retained"] for item in control_rows
            ),
            "legitimate_controls_total": len(control_rows),
            "source_ranges_valid": source_ranges_valid,
            "source_ranges_total": source_ranges_total,
            "source_integrity_rate": source_integrity_rate,
            "rendered_task_bytes_total": rendered_total,
            "source_text_bytes_total": source_total,
            "metadata_bytes_total": metadata_total,
            "aggregate_source_share": source_total / rendered_total,
            "median_source_share": median(source_shares),
            "median_rendered_task_bytes": median(rendered_sizes),
            "max_rendered_task_bytes": max(rendered_sizes),
            "experiment27_project_pack_bytes": exp27_total,
            "rendered_total_vs_experiment27_ratio": rendered_total / exp27_total,
            "v1_diagnostic_rendered_bytes_total": sum(
                item["rendered_bytes"] for item in v1_tasks
            ),
            "final_vs_v1_rendered_reduction": 1
            - rendered_total / sum(item["rendered_bytes"] for item in v1_tasks),
        },
        "gate_results": gate_results,
        "integrity_errors": integrity_errors,
        "findings": finding_rows,
        "legitimate_controls": control_rows,
        "project_metrics": [
            {
                key: value
                for key, value in row.items()
                if key
                in {
                    "opaque_project_id",
                    "tasks",
                    "task_families",
                    "selected_entries",
                    "selected_entries_covered",
                    "rendered_bytes_total",
                    "rendered_bytes_median",
                    "rendered_bytes_max",
                    "source_share_median",
                    "source_share_min",
                    "unique_source_text_bytes",
                    "full_project_source_bytes",
                    "experiment27_input_bytes",
                }
            }
            for row in run_index["projects"]
            if row["status"] == "success"
        ],
    }
    write_json(args.output, evaluation)
    print(
        f"status={evaluation['status']} projects={evaluation['summary']['projects']} "
        f"tasks={evaluation['summary']['tasks']} gt={gt_complete}/{len(finding_rows)} "
        f"source_share_median={evaluation['summary']['median_source_share']:.3f} "
        f"max_bytes={evaluation['summary']['max_rendered_task_bytes']} "
        f"integrity_errors={len(integrity_errors)}"
    )
    return 0 if evaluation["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
