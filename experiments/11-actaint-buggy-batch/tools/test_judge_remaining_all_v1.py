"""Unlimited-token mode still preserves accounting and global failure gates."""
import json

import pytest

import judge_remaining_all_v1 as batch


def totals(tasks=0, tokens=0, complete=True):
    return {"token_usage_complete": complete, "cli_tasks_started_upper_bound": tasks,
            "tokens_observed": tokens}


LIMITS = {"max_cli_tasks": 5440, "per_case_cli_cap": 64, "token_soft_stop": None}


def test_user_removed_token_limit_without_resetting_observed_usage():
    batch.budget_gate(totals(tasks=13, tokens=479714), totals(tasks=8), LIMITS)
    batch.budget_gate(totals(tasks=500, tokens=100_000_000), totals(tasks=63), LIMITS)


@pytest.mark.parametrize("global_stats,case_stats", [
    (totals(complete=False), totals()), (totals(), totals(complete=False)),
    (totals(tasks=5440), totals()), (totals(), totals(tasks=64)),
])
def test_usage_and_finite_request_gates_remain_explicit(global_stats, case_stats):
    with pytest.raises(batch.BatchStop):
        batch.budget_gate(global_stats, case_stats, LIMITS)


@pytest.mark.parametrize("category,message,blocked", [
    ("mcp_tool_failed", "read_lines invalid parameter", False),
    ("schema_json_invalid", "response not JSON", False),
    ("model_turn_failed", "You have hit your usage limit", True),
    ("model_turn_failed", "authentication failed", True),
    ("resource_unavailable", "not enough process headroom", True),
])
def test_independent_case_failures_do_not_hide_global_quota_or_resource_blocks(tmp_path, category, message, blocked):
    calls = tmp_path / "calls"; calls.mkdir()
    (calls / "one.cli-meta.json").write_text(json.dumps({"status": "failed",
        "error_category": category, "error": message}))
    assert bool(batch.global_case_block(tmp_path)) is blocked
