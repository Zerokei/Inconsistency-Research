from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys


EXP = Path(__file__).resolve().parents[1]
TOOLS = EXP / "tools"
sys.path.insert(0, str(TOOLS))

from revision4 import resolve_selection  # noqa: E402


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_revision4_keeps_development_frozen_semantics() -> None:
    freeze = json.loads((EXP / "config/revision4-freeze.json").read_text(encoding="utf-8"))
    for key in ("semantic_encoder", "schema", "selection", "source_snapshot", "resolver", "runner", "preflight"):
        item = freeze[key]
        path = EXP.parents[1] / item["path"]
        assert digest(path) == item["sha256"]


def test_revision4_selection_is_resolved_without_hidden_count_changes() -> None:
    selection = resolve_selection()
    assert len(selection["development"]) == 4
    assert len(selection["frozen_validation"]) == 14
    assert len(selection["legal_neighbors"]) == 10
    assert "wildcat-h3" not in {item["case_id"] for item in selection["frozen_validation"]}
    assert "traitforge-h6" not in {item["case_id"] for item in selection["frozen_validation"]}
    assert {"lens-m4", "decent-bridge-m2"} <= {item["case_id"] for item in selection["frozen_validation"]}


def test_revision4_has_all_deterministic_outputs_and_neutral_task_identity() -> None:
    index = json.loads((EXP / "results/input-index-v2-r4.json").read_text(encoding="utf-8"))
    assert index["model_calls"] == 0
    assert len(index["projects"]) == 18
    assert len(list((EXP / "results/ir-v2-r4").glob("*.json"))) == 18
    assert len(list((EXP / "inputs/ir-v2-r4").glob("*.txt"))) == 18
    forbidden = {item["case_id"] for item in index["projects"]}
    selection = resolve_selection()
    forbidden |= {item["finding_id"] for split in ("development", "frozen_validation") for item in selection[split]}
    for project in index["projects"]:
        text = (EXP.parents[1] / project["ir_text"]["path"]).read_text(encoding="utf-8")
        assert f"TASK {project['task_id']}" in text
        assert not any(value in text for value in forbidden if len(value) > 3)


def test_revision4_gate_result_records_failures_instead_of_weakening_oracle() -> None:
    result = json.loads((EXP / "evaluation/gate1-result-v4.json").read_text(encoding="utf-8"))
    assert result["status"] == "fail"
    assert result["summary"] == {
        "case_specific_production_fields": 0,
        "deterministic_builds": "18/18",
        "development_complete": 4,
        "development_total": 4,
        "dynamic_payload_specific_production_fields": 0,
        "legal_neighbors_complete": 9,
        "legal_neighbors_total": 10,
        "structural_total": 18,
        "structurally_valid": 18,
        "validation_complete": 11,
        "validation_total": 14,
    }
    failed = {
        requirement["id"]
        for item in result["findings"] + result["legal_neighbors"]
        for requirement in item["requirements"]
        if not requirement["passed"]
    }
    assert failed == {
        "revert-recipient-effect-binding",
        "basin-implementation-slot-effect",
        "rubicon-function-pointer-route",
        "control-lens-pause",
    }
