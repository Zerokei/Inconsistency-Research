#!/usr/bin/env python3
"""Build experiment-50 project views, evidence indexes and baseline closures."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from common50 import (
    EXP_DIR,
    REPO_ROOT,
    canonical_bytes,
    load_json,
    relative,
    sha256_bytes,
    sha256_file,
    write_json,
)
from evidence_index import build_baseline_closure, build_index


P46 = REPO_ROOT / "experiments/46-j-only-authorization-judgment"
P48 = REPO_ROOT / "experiments/48-oracle-focused-two-stage"
P49 = REPO_ROOT / "experiments/49-expanded-oracle-focused-two-stage"
DATASET_MANIFEST = REPO_ROOT / "datasets/manifest.json"

OUTPUT_ROOT = EXP_DIR / "inputs/focused-v2"
PROJECT_ROOT = EXP_DIR / "inputs/projects"
INPUT_INDEX = EXP_DIR / "results/input-index-v1.json"
INPUT_AUDIT = EXP_DIR / "results/input-audit-v1.json"
OPAQUE_MAP = EXP_DIR / "config/opaque-map-v1.json"


STABLE_CONTROL_TASKS = [
    "aclosure47-ca7ef7f1337fe37b",  # Centrifuge auth
    "aclosure47-695604c5cbb384cb",  # TraitForge owner
    "aclosure47-fdff5846fbb4a70e",  # Maple borrower
    "aclosure47-27496db73d8d8e7c",  # NFTX owner
    "aclosure47-d8997eb854d719c7",  # Yaxis strategist
    "aclosure47-093718defd9c9512",  # Curves token subject
    "aclosure47-71463da0e8446bcb",  # Olas AMB source
    "aclosure47-9004e0bd06091f34",  # Decent adapter onlyUtb
    "aclosure47-2e5c93b9ae6297ae",  # Lens direct owner guardian
    "aclosure47-5e44dbbb9802d0bb",  # Axelar configured remote (Sink no_sink)
]

DEVELOPMENT_PARENT_TASKS = {
    "aclosure47-a72dee499261470c",  # Malt M-05 finding
    "aclosure47-b2474b79ad13df4d",  # Ethena M-01 finding
    "aclosure47-2be659cf12011060",  # Lens M-03 onlyHub control
    "aclosure47-903ee23fa04a74bf",  # Maia port-strategy control
    "aclosure47-b2cae27628802701",  # Lybra H3 finding
    "aclosure47-7eb5ab9239585570",  # TraitForge M17 finding
}


def all_keys(value: Any) -> set[str]:
    result: set[str] = set()
    if isinstance(value, dict):
        result.update(value)
        for child in value.values():
            result.update(all_keys(child))
    elif isinstance(value, list):
        for child in value:
            result.update(all_keys(child))
    return result


def task_id(parent_task_id: str) -> str:
    digest = hashlib.sha256(f"experiment50-taint-evidence-v1|{parent_task_id}".encode()).hexdigest()[:16]
    return f"taint50-{digest}"


def project_id(case_id: str) -> str:
    return "project50-" + hashlib.sha256(f"experiment50-project|{case_id}".encode()).hexdigest()[:16]


def parent_data() -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for experiment, root in ((48, P48), (49, P49)):
        adjudication = load_json(root / "evaluation/adjudication-v1.json")
        index = load_json(root / "results/input-index-v1.json")
        inputs = {row["task_id"]: row for row in index["model_visible_inputs"]}
        for row in adjudication["rows"]:
            result[row["task_id"]] = {
                **copy.deepcopy(row),
                "experiment": experiment,
                "packet": inputs[row["task_id"]]["input"],
            }
    return result


def project_catalog() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    p46_index = load_json(P46 / "results/input-index-v1.json")
    p46_sources = {row["case_id"]: row for row in load_json(P46 / "results/source-snapshot-v1.json")["cases"]}
    p46_tasks = {row["task_id"]: row for row in p46_index["tasks"]}
    p48_opaque = {row["task_id"]: row for row in load_json(P48 / "config/opaque-map-v1.json")["rows"]}
    p49_projects = {row["case_id"]: row for row in load_json(P49 / "results/ir-index-v1.json")["projects"]}
    p49_opaque = {row["task_id"]: row for row in load_json(P49 / "config/opaque-map-v1.json")["rows"]}
    p48_projects: dict[str, dict[str, Any]] = {}
    for opaque in p48_opaque.values():
        parent = p46_tasks[opaque["parent_task_id"]]
        p48_projects[opaque["case_id"]] = {
            "case_id": opaque["case_id"],
            "ir": parent["ir"],
            "registered_sources": p46_sources[opaque["case_id"]]["source_files"],
        }
    return ({"48": p48_projects, "49": p49_projects}, {"48": p48_opaque, "49": p49_opaque})


def source_map(project: dict[str, Any], ir: dict[str, Any]) -> dict[str, dict[str, Any]]:
    registered: dict[tuple[str, int], dict[str, Any]] = {}
    for source in project["registered_sources"]:
        path = REPO_ROOT / source["path"]
        if sha256_file(path) != source["sha256"]:
            raise RuntimeError(f"registered source changed: {source['path']}")
        lines = path.read_text(encoding="utf-8").splitlines()
        line_count = source.get("line_count", len(lines))
        if len(lines) != line_count:
            raise RuntimeError(f"registered source line count changed: {source['path']}")
        registered[(source["sha256"], line_count)] = {**source, "line_count": line_count, "lines": lines}
    result = {}
    for value in ir["sources"]:
        key = (value["sha256"], value["line_count"])
        if key not in registered:
            raise RuntimeError(f"IR source not in registered source set: {project['case_id']} {value['id']}")
        result[value["id"]] = registered[key]
    return result


def materialize_project(
    case_id: str,
    project: dict[str, Any],
    *,
    check: bool,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, list[str]]]:
    opaque_project_id = project_id(case_id)
    root = PROJECT_ROOT / opaque_project_id
    ir_path = REPO_ROOT / project["ir"]["path"]
    if sha256_file(ir_path) != project["ir"]["sha256"]:
        raise RuntimeError(f"frozen IR changed: {case_id}")
    ir = load_json(ir_path)
    sources = source_map(project, ir)
    source_lines = {source_id: value["lines"] for source_id, value in sources.items()}
    evidence = build_index(ir, project_id=opaque_project_id, ir_sha256=project["ir"]["sha256"])

    ir_output = root / "ir/authorization-ir-v4.json"
    index_output = root / "ir/authorization-evidence-index-v1.json"
    write_json(ir_output, ir, check=check)
    write_json(index_output, evidence, check=check)
    source_rows = []
    for ir_source in ir["sources"]:
        source_id = ir_source["id"]
        source = sources[source_id]
        source_path = root / "sources" / f"{source_id}.sol"
        payload = (REPO_ROOT / source["path"]).read_bytes()
        if check:
            if not source_path.is_file() or source_path.read_bytes() != payload:
                raise RuntimeError(f"materialized source differs: {relative(source_path)}")
        else:
            source_path.parent.mkdir(parents=True, exist_ok=True)
            source_path.write_bytes(payload)
        source_rows.append({
            "id": source_id,
            "display_path": Path(source["path"]).name,
            "sha256": source["sha256"],
            "line_count": source["line_count"],
        })
    source_map_value = {"schema_version": "authorization-evidence-source-map-v1", "sources": source_rows}
    source_map_path = root / "source-map.json"
    write_json(source_map_path, source_map_value, check=check)
    project_row = {
        "project_id": opaque_project_id,
        "root": relative(root),
        "ir": {"path": relative(ir_output), "sha256": sha256_file(ir_output), "bytes": ir_output.stat().st_size},
        "evidence_index": {"path": relative(index_output), "sha256": sha256_file(index_output), "bytes": index_output.stat().st_size},
        "source_map": {"path": relative(source_map_path), "sha256": sha256_file(source_map_path)},
        "sources": source_rows,
        "metrics": evidence["metrics"],
    }
    return project_row, ir, source_lines


def sink_result_path(experiment: int, pipeline_id: str) -> Path:
    root = P48 if experiment == 48 else P49
    return root / "results/raw/run-v1" / f"run-v1-{pipeline_id}-sink" / "parsed.json"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    parents = parent_data()
    catalogs, _opaque = project_catalog()
    insuff = [row for row in parents.values() if row["verdict"] == "insufficient_evidence"]
    insuff.sort(key=lambda row: (row["experiment"], row["order"]))
    if len(insuff) != 17:
        raise RuntimeError(f"expected 17 insufficient-evidence tasks, found {len(insuff)}")
    controls = [parents[task] for task in STABLE_CONTROL_TASKS]
    if len(controls) != 10 or len({row["task_id"] for row in controls}) != 10:
        raise RuntimeError("stable-control cohort changed")
    selected = insuff + controls
    if len({row["task_id"] for row in selected}) != 27:
        raise RuntimeError("cohort contains duplicate task identities")

    needed_projects = {(row["experiment"], row["case_id"]) for row in selected}
    project_rows: dict[tuple[int, str], dict[str, Any]] = {}
    project_irs: dict[tuple[int, str], dict[str, Any]] = {}
    project_lines: dict[tuple[int, str], dict[str, list[str]]] = {}
    for experiment, case_id in sorted(needed_projects):
        project = catalogs[str(experiment)][case_id]
        row, ir, lines = materialize_project(case_id, project, check=args.check)
        project_rows[(experiment, case_id)] = row
        project_irs[(experiment, case_id)] = ir
        project_lines[(experiment, case_id)] = lines

    model_rows = []
    opaque_rows = []
    audits = []
    for order, parent in enumerate(selected, start=1):
        old_task_id = parent["task_id"]
        new_task_id = task_id(old_task_id)
        packet_path = REPO_ROOT / parent["packet"]["path"]
        if sha256_file(packet_path) != parent["packet"]["sha256"]:
            raise RuntimeError(f"frozen focus packet changed: {old_task_id}")
        focused = load_json(packet_path)
        project_key = (parent["experiment"], parent["case_id"])
        project = project_rows[project_key]
        ir = project_irs[project_key]
        evidence = load_json(REPO_ROOT / project["evidence_index"]["path"])
        closure = build_baseline_closure(ir, evidence, focused["focus"], project_lines[project_key])
        sink_path = sink_result_path(parent["experiment"], parent["pipeline_id"])
        if not sink_path.is_file():
            raise RuntimeError(f"missing frozen Sink result: {relative(sink_path)}")
        sink = load_json(sink_path)
        sink_visible = copy.deepcopy(sink)
        sink_visible["task_id"] = new_task_id
        packet = {
            "schema_version": "taint-evidence-task-v2",
            "task_id": new_task_id,
            "task": "Judge the organized authorization relation, using read-only project evidence queries when material facts are absent.",
            "evidence_note": (
                "Frame selection and the frozen Sink output identify a candidate relation, not a vulnerability. "
                "No report, fixed code, expected policy, expected verdict, classification, or evaluator conclusion is supplied."
            ),
            "focused_relation": {
                "focus": focused["focus"],
                "sources": focused["sources"],
                "relation": focused["relation"],
                "source_windows": focused["source_windows"],
            },
            "baseline_evidence_closure": closure,
            "frozen_sink_output": sink_visible,
            "registered_sources": project["sources"],
        }
        forbidden = {
            "case_id", "control_id", "relation_id", "relation_kind", "expected_verdict",
            "strict_result", "evidence_class", "oracle", "manual_reason",
        }
        leaked_keys = sorted(forbidden.intersection(all_keys(packet)))
        leaked_values = [value for value in [parent["case_id"], parent.get("control_id")] if value and value in json.dumps(packet, ensure_ascii=False)]
        if leaked_keys or leaked_values:
            raise RuntimeError(f"model-visible evaluator leak for {old_task_id}: {leaked_keys} {leaked_values}")
        output = OUTPUT_ROOT / f"{new_task_id}.json"
        write_json(output, packet, check=args.check)
        model_rows.append({
            "order": order,
            "task_id": new_task_id,
            "input": {"path": relative(output), "sha256": sha256_file(output), "bytes": output.stat().st_size},
            "project_id": project["project_id"],
            "project": {
                "root": project["root"],
                "ir": project["ir"],
                "evidence_index": project["evidence_index"],
                "source_map": project["source_map"],
                "sources": project["sources"],
            },
            "sink_status": sink["status"],
            "run_taint": sink["status"] == "sinks_identified",
            "split": "development" if old_task_id in DEVELOPMENT_PARENT_TASKS else "evaluation",
        })
        opaque_rows.append({
            "order": order,
            "task_id": new_task_id,
            "parent_task_id": old_task_id,
            "experiment": parent["experiment"],
            "case_id": parent["case_id"],
            "control_id": parent.get("control_id"),
            "task_kind": parent["task_kind"],
            "baseline_verdict": parent["verdict"],
            "baseline_strict_result": parent["strict_result"],
            "cohort": "insufficient" if parent["verdict"] == "insufficient_evidence" else "stable_control",
            "split": model_rows[-1]["split"],
        })
        audits.append({
            "task_id": new_task_id,
            "parent_task_id": old_task_id,
            "sink_status": sink["status"],
            "focus_frames": sum(len(focused["focus"][key]) for key in ("entry_frame_ids", "effect_frame_ids", "support_frame_ids")),
            "closure_metrics": closure["metrics"],
            "leaked_keys": leaked_keys,
            "leaked_values": leaked_values,
            "pass": not leaked_keys and not leaked_values,
        })

    projects = sorted({row["project_id"]: row for row in project_rows.values()}.values(), key=lambda row: row["project_id"])
    index = {
        "schema_version": "taint-evidence-input-index-v1",
        "dataset_manifest": {
            "path": relative(DATASET_MANIFEST),
            "sha256": sha256_file(DATASET_MANIFEST),
            "registry_version": load_json(DATASET_MANIFEST)["registry_version"],
        },
        "parents": {
            "experiment48_adjudication": {"path": relative(P48 / "evaluation/adjudication-v1.json"), "sha256": sha256_file(P48 / "evaluation/adjudication-v1.json")},
            "experiment49_adjudication": {"path": relative(P49 / "evaluation/adjudication-v1.json"), "sha256": sha256_file(P49 / "evaluation/adjudication-v1.json")},
        },
        "tasks": model_rows,
        "projects": projects,
        "summary": {
            "pipelines": 27,
            "taint_tasks": sum(row["run_taint"] for row in model_rows),
            "sink_filtered_controls": sum(not row["run_taint"] for row in model_rows),
            "insufficient_baseline": 17,
            "stable_controls": 10,
            "development_tasks": sum(row["split"] == "development" for row in model_rows),
            "unique_projects": len(projects),
            "focused_bytes": sum(row["input"]["bytes"] for row in model_rows),
        },
    }
    opaque = {"schema_version": "taint-evidence-opaque-map-v1", "model_visible": False, "rows": opaque_rows}
    failed = [row for row in audits if not row["pass"]]
    audit = {
        "schema_version": "taint-evidence-input-audit-v1",
        "status": "pass" if not failed else "fail",
        "claim_boundary": (
            "This audit proves deterministic source/IR binding, cohort identity, baseline-closure construction, "
            "frozen Sink reuse and evaluator-label isolation. It does not prove that Taint will query or judge correctly."
        ),
        "summary": index["summary"],
        "tasks": audits,
    }
    write_json(INPUT_INDEX, index, check=args.check)
    write_json(OPAQUE_MAP, opaque, check=args.check)
    write_json(INPUT_AUDIT, audit, check=args.check)
    if failed:
        raise RuntimeError(f"input audit failed: {[row['task_id'] for row in failed]}")
    print(json.dumps(index["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

