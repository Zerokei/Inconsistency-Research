from __future__ import annotations

from pathlib import Path
import sys


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import build_ir_v3 as v3  # noqa: E402
from common43 import EXP_DIR, load_json  # noqa: E402


def test_split_top_level_preserves_nested_expressions() -> None:
    value = 'recipient, IERC20(token), amount0 - f(a, b), keccak256(bytes("a,b"))'
    assert v3.split_top_level(value) == [
        "recipient",
        "IERC20(token)",
        "amount0 - f(a, b)",
        'keccak256(bytes("a,b"))',
    ]


def test_source_call_arguments_recovers_member_expression() -> None:
    statement = "_transferToken(instructions.recipient, IERC20(token0), amount0 - delta, instructions.unwrap);"
    assert v3.source_call_arguments(statement, "V3Utils._transferToken(address,IERC20,uint256,bool)", 4) == [
        "instructions.recipient",
        "IERC20(token0)",
        "amount0 - delta",
        "instructions.unwrap",
    ]


def test_source_call_arguments_refuses_ambiguous_duplicate_calls() -> None:
    statement = "foo(a); foo(b);"
    assert v3.source_call_arguments(statement, "C.foo(address)", 1) is None


def test_storage_accessor_assignment_is_top_level() -> None:
    statement = "StorageSlot.getAddressSlot(SLOT).value = newImplementation;"
    assert v3.top_level_assignment(statement) == (
        "StorageSlot.getAddressSlot(SLOT).value",
        "=",
        "newImplementation",
    )


def test_split_ternary_preserves_nested_call_arguments() -> None:
    assert v3.split_ternary("enabled ? _offeru : super.offer") == (
        "enabled",
        "_offeru",
        "super.offer",
    )


def test_development_outputs_cover_four_general_gaps() -> None:
    result = load_json(EXP_DIR / "evaluation/development-result-v1.json")
    assert result["status"] == "pass"
    assert result["summary"] == {"complete": 4, "total": 4}
