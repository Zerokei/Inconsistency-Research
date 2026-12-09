"""No model calls: scope, accounting and fail-closed dispatch regression tests."""
import json

import pytest

import judge_next10_v1 as batch
import judge_pilot_runner_v1 as accounting


def row(number, reports=1):
    return {"sample_id": f"sample-{number}", "report_block_count": reports}


def test_selection_preserves_pending_then_frozen_order_and_excludes_completed_and_empty():
    frame = [row(i, 0 if i in {2, 4} else 1) for i in range(16)]
    selected, empty = batch.select_cases(frame, {"sample-0"}, ["sample-14", "sample-12", "sample-9"])
    assert [r["sample_id"] for r in selected] == [
        "sample-14", "sample-12", "sample-9", "sample-1", "sample-3",
        "sample-5", "sample-6", "sample-7", "sample-8", "sample-10"]
    assert [r["sample_id"] for r in empty] == ["sample-2", "sample-4"]


@pytest.mark.parametrize("pending", [["absent"], ["sample-1", "sample-1"], ["sample-0"]])
def test_unknown_duplicate_or_completed_pending_cannot_be_dispatched(pending):
    with pytest.raises(ValueError):
        batch.select_cases([row(i) for i in range(14)], {"sample-0"}, pending)


def totals(tasks=0, tokens=0, complete=True):
    return {"token_usage_complete": complete, "cli_tasks_started_upper_bound": tasks,
            "tokens_observed": tokens}


LIMITS = {"max_cli_tasks": 60, "per_case_cli_cap": 12, "token_soft_stop": 3_000_000}


@pytest.mark.parametrize("global_stats,case_stats,reason", [
    (totals(complete=False), totals(), "usage"),
    (totals(), totals(complete=False), "usage"),
    (totals(tasks=60), totals(), "Global"),
    (totals(), totals(tasks=12), "Per-case"),
    (totals(tokens=3_000_000), totals(), "checkpoint"),
    (totals(tokens=3_100_000), totals(), "checkpoint"),
])
def test_no_new_dispatch_after_any_budget_or_usage_stop(global_stats, case_stats, reason):
    with pytest.raises(batch.BatchStop, match=reason):
        batch.budget_gate(global_stats, case_stats, LIMITS)


def test_budget_stop_bypasses_scoring_exception_fallback():
    ordinary_handler_ran = False
    with pytest.raises(batch.BatchStop):
        try:
            batch.budget_gate(totals(tokens=3_000_001), totals(), LIMITS)
        except Exception:
            ordinary_handler_ran = True
    assert not ordinary_handler_ran


def test_last_task_may_cross_soft_line_but_next_task_is_blocked():
    batch.budget_gate(totals(tasks=59, tokens=2_999_999), totals(tasks=11), LIMITS)
    with pytest.raises(batch.BatchStop):
        batch.budget_gate(totals(tasks=60, tokens=3_000_001), totals(tasks=12), LIMITS)


def test_cached_input_is_counted_once_and_unknown_usage_cannot_be_silent(tmp_path):
    (tmp_path / "one.cli-meta.json").write_text(json.dumps({"cli_process_started": True,
        "usage": {"input_tokens": 100, "cached_input_tokens": 80, "output_tokens": 7}}))
    stats = accounting.summarize_cli_meta(tmp_path)
    assert stats["tokens_observed"] == 107
    assert stats["token_usage_complete"] is True
    (tmp_path / "two.cli-meta.json").write_text(json.dumps({"cli_process_started": True, "usage": None}))
    stats = accounting.summarize_cli_meta(tmp_path)
    assert stats["cli_tasks_started_upper_bound"] == 2
    assert stats["tokens_observed"] == 107
    with pytest.raises(batch.BatchStop, match="usage"):
        batch.budget_gate(stats, totals(), LIMITS)


def test_semantic_matching_disagreement_is_kept_separate_from_tool_failure():
    result = {"summary": {"known_recall_status": "complete", "operational_incomplete_count": 0},
              "errors": [], "disagreements": [{"kind": "lenient_only", "review_status": "pending"}],
              "extraction_status": "complete", "alignment_status": "complete"}
    assert batch.matching_review_only(result)
    result["errors"] = [{"stage": "screen", "message": "source unavailable"}]
    assert not batch.matching_review_only(result)
