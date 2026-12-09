#!/usr/bin/env python3
"""Derive one immutable, mechanically normalized triage selection per project."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

from exp27_support import EXP_DIR, REPO_ROOT, load_json, rel, sha256_file, write_json

if str(Path(__file__).parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).parent))
import run_model


OUTPUT_DIR = EXP_DIR / "results/triage-normalized-v1"
INPUT_INDEX = EXP_DIR / "inputs/triage-v1/index.json"
ATTEMPTS = {
    "project27-7504caac2fcdba6cb68c": (
        "triage-v1",
        "triage-v1-project27-7504caac2fcdba6cb68c-preturn1",
    ),
    "project27-1f8d093be98a4e030415": (
        "triage-v2",
        "triage-v2-project27-1f8d093be98a4e030415",
    ),
    "project27-6c13bccea28b0ae7796f": (
        "triage-v2",
        "triage-v2-project27-6c13bccea28b0ae7796f",
    ),
    "project27-88ab0fa957bf5837721b": (
        "triage-v2",
        "triage-v2-project27-88ab0fa957bf5837721b",
    ),
    "project27-fce3e78c2fdb9f0b63f4": (
        "triage-v2",
        "triage-v2-project27-fce3e78c2fdb9f0b63f4",
    ),
    "project27-20d73a4477b23829c00b": (
        "triage-v2",
        "triage-v2-project27-20d73a4477b23829c00b",
    ),
}


def v1_selection(parsed: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    selected = []
    for item in parsed["entry_decisions"]:
        if item["decision"] != "expand":
            continue
        selected.append({
            key: item[key]
            for key in (
                "entry_ref",
                "selected_effect_refs",
                "authorization_question",
                "rationale",
                "uncertainties",
            )
        })
    return selected, {
        "input_selected_entries": len(selected),
        "retained_selected_entries": len(selected),
        "dropped_duplicate_entry_refs": [],
        "dropped_over_budget_entry_refs": [],
        "dropped_duplicate_effect_refs": {},
        "dropped_unreachable_effect_refs": {},
        "dropped_over_budget_effect_refs": {},
        "semantic_resampling": False,
        "source_protocol": "triage-v1-complete-ledger",
    }


def derive_one(project: str, stage: str, attempt: str) -> dict[str, Any]:
    attempt_dir = EXP_DIR / "results/raw" / attempt
    output_path = attempt_dir / "output.txt"
    metadata_path = attempt_dir / "metadata.json"
    if not output_path.is_file() or not metadata_path.is_file():
        raise RuntimeError(f"incomplete raw attempt: {attempt}")
    raw = load_json(output_path)
    metadata = load_json(metadata_path)
    if stage == "triage-v1":
        request_path = REPO_ROOT / metadata["request_path"]
        request = load_json(request_path)
        run_model.validate_triage(request, raw)
        selected, normalization = v1_selection(raw)
    else:
        request_path = EXP_DIR / "requests/triage-v2" / f"{attempt}.json"
        request = load_json(request_path)
        normalized, normalization = run_model.normalize_triage_v2(request, raw)
        run_model.validate_triage_v2(request, normalized)
        selected = normalized["selected_entries"]
    payload = {
        "schema_version": "semantic-triage-selection-v1",
        "opaque_project_id": project,
        "source_attempt": attempt,
        "source_stage": stage,
        "source_attempt_status": metadata["status"],
        "source_output_path": rel(output_path),
        "source_output_sha256": sha256_file(output_path),
        "source_request_path": rel(request_path),
        "source_request_sha256": sha256_file(request_path),
        "derivation": "mechanical_reference_closure_without_semantic_resampling",
        "normalization": normalization,
        "selected_entries": selected,
        "project_uncertainties": raw.get("project_uncertainties", []),
    }
    output_path = OUTPUT_DIR / f"{project}.json"
    write_json(output_path, payload, replace=True)
    return {
        "opaque_project_id": project,
        "path": rel(output_path),
        "sha256": sha256_file(output_path),
        "selected_entries": len(selected),
        "selected_effect_refs": sum(len(item["selected_effect_refs"]) for item in selected),
        "source_attempt": attempt,
        "source_attempt_status": metadata["status"],
        "normalization": normalization,
    }


def derive() -> dict[str, Any]:
    input_index = load_json(INPUT_INDEX)
    expected_projects = {item["opaque_project_id"] for item in input_index["inputs"]}
    if set(ATTEMPTS) != expected_projects:
        raise RuntimeError("frozen attempt map does not cover the prepared input index")
    projects = [
        derive_one(project, *ATTEMPTS[project])
        for project in sorted(ATTEMPTS)
    ]
    index = {
        "schema_version": "semantic-triage-selection-index-v1",
        "status": "derived_complete",
        "input_index_path": rel(INPUT_INDEX),
        "input_index_sha256": sha256_file(INPUT_INDEX),
        "normalization_amendment_path": rel(EXP_DIR / "evaluation/run-amendment-v2.1.json"),
        "normalization_amendment_sha256": sha256_file(EXP_DIR / "evaluation/run-amendment-v2.1.json"),
        "projects": projects,
        "totals": {
            "projects": len(projects),
            "selected_entries": sum(item["selected_entries"] for item in projects),
            "selected_effect_refs": sum(item["selected_effect_refs"] for item in projects),
            "semantic_resamples": 0,
        },
    }
    write_json(OUTPUT_DIR / "index.json", index, replace=True)
    return index


if __name__ == "__main__":
    print(json.dumps(derive(), ensure_ascii=False, indent=2))
