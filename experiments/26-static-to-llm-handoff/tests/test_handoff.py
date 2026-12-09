from __future__ import annotations

from pathlib import Path
import sys


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

from common import canonical_bytes  # noqa: E402
from handoff import (  # noqa: E402
    build_candidate_queue,
    expand_entry,
    forbidden_output_violations,
    list_effects,
    load_config,
    load_context,
    load_registry,
    load_soft_index,
    semantic_projection,
    trace_to_target,
    validate_source_ref,
)


def inputs():
    config = load_config()
    registry = load_registry(config)
    soft = load_soft_index(config)
    rows = {item["sample_id"]: item for item in registry["samples"]}
    soft_rows = {item["sample_id"]: item for item in soft["samples"]}
    return config, rows, soft_rows


def test_complete_tail_is_not_a_hard_filter():
    config, rows, soft_rows = inputs()
    ctx = load_context(rows["sample-001"], config)
    queue = build_candidate_queue(ctx, soft_rows["sample-001"])
    assert queue["policy"]["hard_filtering"] is False
    assert queue["metrics"]["canonical_entries"] == 63
    assert queue["metrics"]["soft_ranked_entries"] == 62
    assert queue["metrics"]["complete_tail_entries"] == 1
    assert {item["entry_ref"] for item in queue["candidates"]} == {
        item["entry_ref"] for item in ctx.entries
    }
    assert all(item["caller_principal_refs"] for item in queue["candidates"])


def test_handoff_contains_actual_facts_without_security_semantics():
    config, rows, soft_rows = inputs()
    ctx = load_context(rows["sample-001"], config)
    queue = build_candidate_queue(ctx, soft_rows["sample-001"])
    handoff, state = expand_entry(
        ctx, queue["candidates"][0]["entry_ref"], page_size=4
    )
    assert handoff["schema_version"] == "static-to-llm-handoff-v1"
    assert handoff["execution"]["frames"]
    assert "call_facts" in handoff["execution"]
    assert "variables" in handoff
    assert handoff["actual_authorization_facts"]["interpretation"] == "not_inferred"
    assert forbidden_output_violations(handoff, config) == []
    assert state["snapshot_sha256"] == ctx.snapshot_sha256
    assert all(
        validate_source_ref(ctx, item["source_ref"])
        for item in handoff["execution"]["frames"]
    )


def test_effect_handle_recovers_ordered_trace_and_outgoing_call_facts():
    config, rows, soft_rows = inputs()
    ctx = load_context(rows["sample-001"], config)
    queue = build_candidate_queue(ctx, soft_rows["sample-001"])
    candidate = next(
        item
        for item in queue["candidates"]
        if list_effects(ctx, item["entry_ref"])["effects"]
    )
    effect = list_effects(ctx, candidate["entry_ref"])["effects"][0]
    handoff = trace_to_target(
        ctx, candidate["entry_ref"], effect_ref=effect["effect_ref"]
    )
    assert handoff["target"]["effect_ref"] == effect["effect_ref"]
    assert handoff["execution"]["frames"][-1]["function_ref"] == effect["function_ref"]
    assert effect["effect_ref"] in {item["id"] for item in handoff["effects"]}
    assert all(
        item["source_function_ref"]
        in {frame["function_ref"] for frame in handoff["execution"]["frames"]}
        for item in handoff["execution"]["call_facts"]
    )


def test_continuation_closes_without_duplicate_frames():
    config, rows, soft_rows = inputs()
    ctx = load_context(rows["sample-077"], config)
    queue = build_candidate_queue(ctx, soft_rows["sample-077"])
    state = None
    selected: set[str] = set()
    pages = 0
    while True:
        handoff, state = expand_entry(
            ctx,
            queue["candidates"][0]["entry_ref"],
            state=state,
            page_size=4,
        )
        page_refs = {
            item["function_ref"] for item in handoff["execution"]["frames"]
        }
        assert not selected.intersection(page_refs)
        selected.update(page_refs)
        pages += 1
        if handoff["continuation"]["status"] == "closed":
            break
        assert pages < 100
    assert selected


def test_generic_graph_repairs_cover_the_four_regression_shapes():
    config, rows, _ = inputs()
    bend = load_context(rows["sample-002"], config)
    p404 = load_context(rows["sample-025"], config)
    ethena = load_context(rows["sample-052"], config)
    stader = load_context(rows["sample-077"], config)
    assert bend.graph.alias_groups
    assert p404.graph.virtual_dispatch_edges
    assert ethena.graph.virtual_dispatch_edges
    assert any(
        item["function_kind"] == "constructor" for item in stader.entries
    )


def test_reverse_shard_order_does_not_change_queue_semantics():
    config, rows, soft_rows = inputs()
    normal = load_context(rows["sample-002"], config)
    reversed_ctx = load_context(rows["sample-002"], config, reverse_input=True)
    normal_queue = build_candidate_queue(normal, soft_rows["sample-002"])
    reversed_queue = build_candidate_queue(reversed_ctx, soft_rows["sample-002"])
    assert canonical_bytes(semantic_projection(normal_queue)) == canonical_bytes(
        semantic_projection(reversed_queue)
    )
