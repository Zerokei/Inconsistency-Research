#!/usr/bin/env python3
"""Build frozen authorization-program-ir-v4 inputs for experiment 53."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys
from typing import Any

from common53 import EXP_DIR, REPO_ROOT, load_json, relative, sha256_file, write_json


V4_TOOLS = REPO_ROOT / "experiments/44-authorization-ir-v4-storage-alias-guards/tools"
sys.path.insert(0, str(V4_TOOLS))
import build_ir_v4 as v4  # noqa: E402


DATASET = REPO_ROOT / "datasets/manifest.json"
PLAN_INDEX = REPO_ROOT / "experiments/20-automatic-candidate-generation/config/candidate-lane-plan-index-v3.json"
SELECTION = EXP_DIR / "config/source-cohort-v1.json"
IR_ROOT = EXP_DIR / "results/ir-v4"
TEXT_ROOT = EXP_DIR / "inputs/ir-v4"
INDEX = EXP_DIR / "results/ir-index-v1.json"


def load_selection() -> dict[str, Any]:
    selection = load_json(SELECTION)
    if selection["status"] != "frozen_before_materialization":
        raise RuntimeError("source cohort is not frozen")
    if sha256_file(DATASET) != selection["dataset_manifest"]["sha256"]:
        raise RuntimeError("dataset manifest changed")
    roadmap = REPO_ROOT / selection["roadmap"]["path"]
    if sha256_file(roadmap) != selection["roadmap"]["sha256"]:
        raise RuntimeError("roadmap changed")
    return selection


def build_case(
    row: dict[str, str],
    case: dict[str, Any],
    plans: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    case_id = row["case_id"]
    project_id = row["project_id"]
    sample_id, store_root = v4.v3.v2.store_binding(case_id, plans)
    v4.v3.v2.v1.STORE_ROOT = store_root
    catalog = load_json(store_root / sample_id / "store/catalog.json")
    catalog_paths = {item["path"] for item in catalog["sources"]}
    catalog_hashes = {item["sha256"] for item in catalog["sources"]}
    normalized_case = copy.deepcopy(case)
    normalized_sources = []
    for source in case["source_files"]:
        if source["path"] in catalog_paths:
            normalized_sources.append(source)
            continue
        if source["sha256"] not in catalog_hashes:
            raise RuntimeError(f"fact store omitted a non-duplicate source: {source['path']}")
    if not normalized_sources:
        raise RuntimeError(f"no source remains after fact-store binding: {case_id}")
    normalized_case["source_files"] = normalized_sources
    base, _, _ = v4.v3.v2.v1.build_ir({"project_id": project_id, "sample_id": sample_id}, normalized_case)
    ir_v2 = v4.v3.v2.enrich_ir(base, normalized_case, task_id=project_id, static_sample_id=sample_id, store_root=store_root)
    ir_v3 = v4.v3.enrich_v3(ir_v2, normalized_case, task_id=project_id)
    ir = v4.enrich_v4(ir_v3, normalized_case, task_id=project_id)
    ir["project_id"] = project_id
    ir["case_id"] = case_id
    return ir


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    selection = load_selection()
    dataset = load_json(DATASET)
    cases = {item["case_id"]: item for item in dataset["cases"]}
    plans = {item["case_id"]: item for item in load_json(PLAN_INDEX)["samples"]}

    project_ids = [row["project_id"] for row in selection["projects"]]
    case_ids = [row["case_id"] for row in selection["projects"]]
    if len(project_ids) != len(set(project_ids)) or len(case_ids) != len(set(case_ids)):
        raise RuntimeError("duplicate project or case identity")
    missing = sorted(set(case_ids) - set(cases))
    if missing:
        raise RuntimeError(f"missing dataset cases: {missing}")
    missing_plans = sorted(set(case_ids) - set(plans))
    if missing_plans:
        raise RuntimeError(f"missing static plans: {missing_plans}")

    projects = []
    for row in selection["projects"]:
        case = cases[row["case_id"]]
        ir = build_case(row, case, plans)
        ir_path = IR_ROOT / f"{row['project_id']}.json"
        text_path = TEXT_ROOT / f"{row['project_id']}.txt"
        write_json(ir_path, ir, check=args.check)
        rendered = v4.v3.render_ir(ir).replace("authorization-program-ir-v3", "authorization-program-ir-v4")
        if args.check:
            if not text_path.is_file() or text_path.read_text(encoding="utf-8") != rendered:
                raise RuntimeError(f"generated artifact differs: {relative(text_path)}")
        else:
            text_path.parent.mkdir(parents=True, exist_ok=True)
            text_path.write_text(rendered, encoding="utf-8")
        registered_sources = []
        for source in case["source_files"]:
            source_path = REPO_ROOT / source["path"]
            if sha256_file(source_path) != source["sha256"]:
                raise RuntimeError(f"registered source changed: {source['path']}")
            registered_sources.append({
                "path": source["path"],
                "sha256": source["sha256"],
                "line_count": source["line_count"],
            })
        projects.append({
            "case_id": row["case_id"],
            "project_id": row["project_id"],
            "static_sample_id": sample_id_for(ir),
            "ir": {"path": relative(ir_path), "sha256": sha256_file(ir_path), "bytes": ir_path.stat().st_size},
            "rendered_ir": {"path": relative(text_path), "sha256": sha256_file(text_path), "bytes": text_path.stat().st_size},
            "registered_sources": registered_sources,
            "metrics": ir["metrics"],
        })

    for projection in selection["source_projections"]:
        ids = [projection["canonical_case_id"], *projection["projected_case_ids"]]
        hashes = []
        for case_id in ids:
            source_rows = cases[case_id]["source_files"]
            if len(source_rows) != 1:
                raise RuntimeError(f"projection expects one source: {case_id}")
            hashes.append(source_rows[0]["sha256"])
        if set(hashes) != {projection["required_source_sha256"]}:
            raise RuntimeError(f"source projection mismatch: {ids}")

    index = {
        "schema_version": "principal-binding-ir-index-v1",
        "dataset_manifest": {"path": relative(DATASET), "sha256": sha256_file(DATASET)},
        "selection": {"path": relative(SELECTION), "sha256": sha256_file(SELECTION)},
        "projects": projects,
        "source_projections": selection["source_projections"],
        "model_calls": 0,
    }
    write_json(INDEX, index, check=args.check)
    print(json.dumps({"projects": len(projects), "model_calls": 0}, indent=2))
    return 0


def sample_id_for(ir: dict[str, Any]) -> str:
    provenance = ir.get("provenance", {})
    return str(provenance.get("static_sample_id") or provenance.get("sample_id") or ir.get("sample_id") or "unknown")


if __name__ == "__main__":
    raise SystemExit(main())
