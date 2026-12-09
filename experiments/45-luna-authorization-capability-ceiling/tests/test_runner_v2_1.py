from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest


EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP / "tools"))

import codex_v2_1_launcher as launcher  # noqa: E402
import run_model_v2 as v2  # noqa: E402
from common45 import load_json  # noqa: E402
from run_model_v2_1 import config, request_id, v2_bindings  # noqa: E402


def command_for(arm: str) -> list[str]:
    args = ["server.py", "--workspace", "/isolated", "--arm", arm]
    return [
        "exec",
        "--strict-config",
        "-c", 'mcp_servers.authz.command="python"',
        "-c", f"mcp_servers.authz.args={json.dumps(args)}",
        "-",
    ]


def injected_value(args: list[str], prefix: str) -> str:
    return next(item[len(prefix):] for item in args if item.startswith(prefix))


def test_v21_launcher_uses_arm_specific_read_only_allowlists() -> None:
    source = launcher.effective_args(command_for("S"))
    hybrid = launcher.effective_args(command_for("H"))
    prefix = "mcp_servers.authz.enabled_tools="
    assert set(json.loads(injected_value(source, prefix))) == launcher.SOURCE_TOOLS
    assert set(json.loads(injected_value(hybrid, prefix))) == launcher.SOURCE_TOOLS | launcher.IR_TOOLS
    assert 'mcp_servers.authz.default_tools_approval_mode="approve"' in source
    assert "mcp_servers.authz.required=true" in source
    assert source[-1] == "-" and hybrid[-1] == "-"


def test_v21_launcher_does_not_change_judgment_or_double_inject() -> None:
    judgment = ["exec", "--strict-config", "-c", "mcp_servers={}", "-"]
    assert launcher.effective_args(judgment) == judgment
    duplicate = command_for("S")[:-1] + [
        "-c", 'mcp_servers.authz.default_tools_approval_mode="approve"', "-",
    ]
    with pytest.raises(RuntimeError, match="already supplied"):
        launcher.effective_args(duplicate)


def test_v21_frozen_requests_are_distinct_and_complete() -> None:
    run = config()
    root = EXP.parents[1] / run["requests_root"]
    requests = [
        load_json(root / f"{request_id(row['attempt_id'])}.json")
        for row in run["execution_order"]
    ]
    assert len(requests) == 9
    assert {(row["case_id"], row["arm"]) for row in requests} == {
        (case_id, arm)
        for case_id in run["development_cases"]
        for arm in ("J", "S", "H")
    }
    assert all(row["request_id"].startswith("smoke-v2.1-") for row in requests)
    assert all(row["runner_revision"] == "v2.1" for row in requests)
    assert all("-v21-r1" in row["logical_attempt_id"] for row in requests)


def test_v21_library_substitutions_do_not_leak_to_v2() -> None:
    original_config = v2.config
    original_request_id = v2.request_id
    with v2_bindings():
        assert v2.config is not original_config
        assert v2.request_id is not original_request_id
    assert v2.config is original_config
    assert v2.request_id is original_request_id

