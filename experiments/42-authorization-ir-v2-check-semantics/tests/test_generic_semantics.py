from __future__ import annotations

from pathlib import Path
import sys


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

from build_ir_v2 import after_control_condition, branch_semantics, call_result_use  # noqa: E402


class StubSource:
    label = "S1"

    def __init__(self, lines: list[str]):
        self.lines = lines

    def line(self, number: int) -> str:
        return self.lines[number - 1]


def test_nested_calls_do_not_end_control_condition_early() -> None:
    value = "if (hasRole(ROLE, caller) || hasRole(ROLE, receiver)) { revert Denied(); }"
    assert after_control_condition(value) == "{ revert Denied(); }"


def test_nested_conditional_revert_is_not_promoted_to_unconditional_guard() -> None:
    source = StubSource([
        "if (outer) {",
        "    if (inner) revert Denied();",
        "}",
    ])
    record = {
        "guard_kind": "branch",
        "source_ref": "S1:L1",
        "source_context": "if (outer) {",
    }
    result = branch_semantics(record, source, 3)
    assert result["enforcement"] == "branch_only"


def test_result_consumption_is_syntactic_and_target_agnostic() -> None:
    assert call_result_use("auth.check(role, msg.sender);", "external") == "discarded_if_any"
    assert call_result_use("require(auth.check(role, msg.sender));", "external") == "guard_condition"
    assert call_result_use("bool ok = auth.check(role, msg.sender);", "external") == "assigned"
    assert call_result_use("return auth.check(role, msg.sender);", "external") == "returned"


def test_production_builder_has_no_selected_case_or_finding_ids() -> None:
    text = (TOOLS / "build_ir_v2.py").read_text(encoding="utf-8")
    forbidden = [
        "curves-h5",
        "lybra-h3",
        "ethena-m1",
        "vader-m1",
        "H-05",
        "M-01",
    ]
    assert not any(value in text for value in forbidden)
