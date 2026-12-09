"""Resolve and configure revision 4 without modifying the frozen v2 encoder."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import build_ir_v2 as frozen
from common42 import EXP_DIR, REPO_ROOT, load_json, sha256_file


SELECTION = EXP_DIR / "config/selection-v4.json"
SOURCE_SNAPSHOT = EXP_DIR / "config/source-snapshot-v4.json"


def resolve_selection() -> dict[str, Any]:
    delta = load_json(SELECTION)
    parent_path = REPO_ROOT / delta["parent"]["path"]
    if sha256_file(parent_path) != delta["parent"]["sha256"]:
        raise RuntimeError("revision-4 parent selection hash differs")
    source_path = REPO_ROOT / delta["source_snapshot"]["path"]
    if sha256_file(source_path) != delta["source_snapshot"]["sha256"]:
        raise RuntimeError("revision-4 source snapshot hash differs")
    resolved = copy.deepcopy(load_json(parent_path))
    replacement = delta["replacement"]
    matches = [
        index
        for index, item in enumerate(resolved["frozen_validation"])
        if item["case_id"] == replacement["validation_remove"]
    ]
    if len(matches) != 1:
        raise RuntimeError("revision-4 validation replacement is not unique")
    resolved["frozen_validation"][matches[0]] = replacement["validation_add"]
    controls = [
        index
        for index, item in enumerate(resolved["legal_neighbors"])
        if item["control_id"] == replacement["legal_neighbor_remove"]
    ]
    if len(controls) != 1:
        raise RuntimeError("revision-4 legal-neighbor replacement is not unique")
    resolved["legal_neighbors"][controls[0]] = replacement["legal_neighbor_add"]
    resolved["schema_version"] = "authorization-ir-v2-selection-v4-resolved"
    resolved["status"] = "resolved_from_hash_bound_delta"
    resolved["source_snapshot"] = delta["source_snapshot"]
    resolved["effective_counts"] = delta["effective_counts"]
    return resolved


def configure_encoder() -> None:
    resolved = resolve_selection()
    original_load = frozen.load_json

    def revision_load(path: Path) -> Any:
        if Path(path).resolve() == SELECTION.resolve():
            return copy.deepcopy(resolved)
        return original_load(path)

    frozen.load_json = revision_load
    frozen.SELECTION = SELECTION
    frozen.SOURCE_SNAPSHOT = SOURCE_SNAPSHOT
    frozen.IR_ROOT = EXP_DIR / "results/ir-v2-r4"
    frozen.INPUT_ROOT = EXP_DIR / "inputs/ir-v2-r4"
    frozen.INDEX = EXP_DIR / "results/input-index-v2-r4.json"
