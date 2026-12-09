from __future__ import annotations

from argparse import Namespace
from functools import lru_cache

from planner import explain_guard, load_config, load_runtimes, unused_comparisons
from query_source import execute
from utils28 import EXP_DIR, load_json, repo_path


@lru_cache(maxsize=1)
def runtimes():
    return {
        item.opaque_project_id: item
        for item in load_runtimes(load_config(EXP_DIR / "config/task-planner-v10.json"))
    }


def test_final_saved_evaluation_passes_all_gates():
    evaluation = load_json(EXP_DIR / "evaluation/evidence-sufficiency-v2.json")
    assert evaluation["status"] == "pass"
    assert all(evaluation["gate_results"].values())
    assert evaluation["summary"]["gt_evidence_complete"] == 10
    assert evaluation["summary"]["selected_entries_covered"] == 113


def test_pool_draw_manager_guard_has_revert_polarity():
    runtime = runtimes()["project27-fce3e78c2fdb9f0b63f4"]
    guard = next(
        item
        for item in runtime.ctx.project.guards
        if "drawManager != address(0)" in (item.get("expression") or "")
    )
    fact = explain_guard(runtime.ctx, guard)
    assert fact["control_effect"] == "revert_on_true"
    assert fact["continuation_condition"] == "predicate_false"


def test_require_call_and_nested_revert_are_not_inverted():
    runtime = runtimes()["project27-20d73a4477b23829c00b"]
    require_guard = next(
        item
        for item in runtime.ctx.project.guards
        if (item.get("expression") or "").startswith("require(bool,string)")
    )
    assert explain_guard(runtime.ctx, require_guard)["control_effect"] == "revert_on_false"
    nested = next(
        item
        for item in runtime.ctx.project.guards
        if item.get("expression") == "to.isContract()"
    )
    assert (
        explain_guard(runtime.ctx, nested)["control_effect"]
        == "branch_without_direct_termination"
    )


def test_rabbithole_modifier_marks_discarded_comparison():
    runtime = runtimes()["project27-20d73a4477b23829c00b"]
    modifier_ref = next(
        ref
        for ref, function in runtime.ctx.functions.items()
        if function["canonical_name"] == "RabbitHoleTickets.onlyMinter()"
    )
    observations = unused_comparisons(runtime.ctx, modifier_ref)
    assert any(
        item["expression_statement"] == "msg.sender == minterAddress"
        and not item["control_flow_enforcement_observed"]
        for item in observations
    )


def test_holograph_context_lane_has_a_context_task_with_hooks():
    project = "project27-1f8d093be98a4e030415"
    index = load_json(EXP_DIR / f"results/tasks-v10/{project}/task-index.json")
    catalog = load_json(EXP_DIR / f"results/tasks-v10/{project}/source-catalog.json")
    by_ref = {item["source_unit_id"]: item for item in catalog["source_units"]}
    matches = []
    for row in index["tasks"]:
        task = load_json(repo_path(row["path"]))
        if (
            task["task_family"] == "caller_context_cluster"
            and "entry-1449c73b411979eb191b" in task["seeds"]["entry_refs"]
        ):
            names = [
                by_ref[item["source_unit_ref"]].get("canonical_name") or ""
                for item in task["source_unit_refs"]
            ]
            matches.append(names)
    assert matches
    assert any(
        any("beforeSafeTransfer" in name or "afterSafeTransfer" in name for name in names)
        for names in matches
    )


def test_query_interface_returns_verbatim_modifier_source():
    project = "project27-20d73a4477b23829c00b"
    args = Namespace(
        operation="get_modifier_bodies",
        entry_ref="entry-7362f23d9c427474410c",
        function_ref=None,
        variable_ref=None,
        effect_ref=None,
        guard_ref=None,
        source_id=None,
        start=None,
        length=None,
    )
    result = execute(runtimes()[project], args)
    bodies = [item["body"] for item in result["result"]["modifiers"]]
    assert any("msg.sender == minterAddress;" in item["source_text"] for item in bodies)
