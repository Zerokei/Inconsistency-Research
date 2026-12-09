from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile


EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP / "tools"))

from common45 import load_json  # noqa: E402
from run_model_v2 import (  # noqa: E402
    BASE_DISABLED,
    CODE_MODE_FEATURES,
    J_DISABLED,
    canary_error,
    config,
    fatal_interface_errors,
    prepare_all,
)
from run_model import materialize_workspace  # noqa: E402


def test_v2_code_mode_is_strictly_scoped_by_arm() -> None:
    run = config()
    assert run["code_mode_policy"]["nested_tool_scope"] == "strict_third_party_only"
    assert run["code_mode_policy"]["generic_shell_exposed"] is False
    assert run["code_mode_policy"]["network_tool_exposed"] is False
    assert run["code_mode_policy"]["features"] == CODE_MODE_FEATURES
    assert "shell_tool" in BASE_DISABLED and "unified_exec" in BASE_DISABLED
    assert "code_mode" not in BASE_DISABLED and "code_mode_host" not in BASE_DISABLED
    assert set(CODE_MODE_FEATURES) <= set(J_DISABLED)


def test_v2_requests_have_expected_views_and_packets() -> None:
    requests = [load_json(path) for path in prepare_all()]
    assert len(requests) == 9
    assert requests[0]["arm"] == "S" and requests[1]["arm"] == "H"
    for request in requests:
        assert request["request_id"].startswith("smoke-v2-")
        with tempfile.TemporaryDirectory() as temp:
            files = materialize_workspace(request, Path(temp))
            names = {item["path"] for item in files}
            if request["arm"] == "J":
                assert request["judgment_packet"]["path"].startswith(
                    "experiments/45-luna-authorization-capability-ceiling/inputs/judgment-v2/"
                )
                assert not any(name.startswith("sources/") or name.startswith("ir/") for name in names)
            elif request["arm"] == "S":
                assert any(name.startswith("sources/") for name in names)
                assert not any(name.startswith("ir/") for name in names)
            else:
                assert "ir/authorization-ir-v4.json" in names


def test_v2_canaries_halt_missing_tool_delivery() -> None:
    run = config()
    source_canary, hybrid_canary = run["tool_delivery_canaries"]
    base = {
        "status": "ok",
        "source_tool_calls": 1,
        "ir_tool_calls": 0,
    }
    assert canary_error(run, {**base, "logical_attempt_id": source_canary["attempt_id"]}) is None
    assert canary_error(run, {
        **base,
        "logical_attempt_id": hybrid_canary["attempt_id"],
    }) is not None
    assert canary_error(run, {
        **base,
        "logical_attempt_id": hybrid_canary["attempt_id"],
        "ir_tool_calls": 1,
    }) is None


def test_v2_fatal_interface_error_detection() -> None:
    assert fatal_interface_errors({
        "item_errors": [{"message": "Code Mode is unavailable because code-mode host is disabled."}]
    })
    assert not fatal_interface_errors({"item_errors": [{"message": "unrelated warning"}]})


def test_v2_prompts_require_delivery_probes() -> None:
    source = (EXP / "prompts/source-discovery-v2.md").read_text(encoding="utf-8")
    hybrid = (EXP / "prompts/hybrid-query-v2.md").read_text(encoding="utf-8")
    assert "list_sources" in source and "must successfully call" in source
    assert "list_sources" in hybrid and "ir_overview" in hybrid

