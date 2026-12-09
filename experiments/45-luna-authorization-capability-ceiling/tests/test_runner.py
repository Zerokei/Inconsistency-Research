from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile


EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP / "tools"))

from common45 import load_json  # noqa: E402
from run_model import (  # noqa: E402
    DEFAULT_CONFIG,
    config,
    load_tool_audit,
    materialize_workspace,
    prepare_all,
    validate_output,
)


def test_smoke_config_covers_balanced_three_by_three_matrix() -> None:
    run = config()
    assert run["planned_main_tasks"] == 9
    assert len(run["development_cases"]) == 3
    assert {(row["case_id"], row["arm"]) for row in run["execution_order"]} == {
        (case_id, arm)
        for case_id in run["development_cases"]
        for arm in ("J", "S", "H")
    }


def test_prepared_requests_have_strict_arm_views_and_no_case_label_leak() -> None:
    requests = [load_json(path) for path in prepare_all()]
    assert len(requests) == 9
    for request in requests:
        payload = Path(__file__).resolve().parents[3] / request["payload"]["path"]
        payload_text = payload.read_text(encoding="utf-8")
        assert request["case_id"] not in payload_text
        assert "datasets/test_cases" not in payload_text
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            files = materialize_workspace(request, root)
            names = {item["path"] for item in files}
            assert "instructions.md" in names and "response.schema.json" in names
            if request["arm"] == "J":
                assert not any(name.startswith("sources/") or name.startswith("ir/") for name in names)
            elif request["arm"] == "S":
                assert any(name.startswith("sources/") for name in names)
                assert not any(name.startswith("ir/") for name in names)
            else:
                assert any(name.startswith("sources/") for name in names)
                assert "ir/authorization-ir-v4.json" in names


def test_output_validation_binds_task_and_source_lines() -> None:
    request = load_json(prepare_all()[0])
    source = next(iter(request["source_line_counts"]))
    valid = {
        "schema_version": "luna-authorization-capability-output-v1",
        "task_id": request["task_id"],
        "verdict": "vulnerability_supported",
        "findings": [{
            "title": "Concrete authorization mismatch",
            "entrypoints": ["A.f()"],
            "call_path": ["A.f()"],
            "principals": ["msg.sender"],
            "protected_object": "state",
            "effect": "state transition",
            "observed_authorization": "caller is unchecked",
            "required_authorization": "caller must be bound to owner",
            "violation": "binding is absent",
            "preconditions": [],
            "benign_boundary": "none established",
            "source_refs": [f"{source}:L1"],
            "confidence": "high",
        }],
        "review_summary": "Reviewed the supplied relation.",
        "unresolved_evidence": [],
    }
    validate_output(request, valid)
    valid["task_id"] = "project45-0000000000000000"
    try:
        validate_output(request, valid)
    except RuntimeError as exc:
        assert "identity" in str(exc)
    else:
        raise AssertionError("task identity mismatch was accepted")


def test_tool_audit_enforces_arm_policy_and_sequence(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    path.write_text(json.dumps({"call_index": 1, "tool": "read_source"}) + "\n", encoding="utf-8")
    assert len(load_tool_audit(path, {"read_source"})) == 1
    try:
        load_tool_audit(path, {"list_sources"})
    except RuntimeError as exc:
        assert "outside arm policy" in str(exc)
    else:
        raise AssertionError("disallowed tool was accepted")

