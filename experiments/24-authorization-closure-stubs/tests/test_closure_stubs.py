from __future__ import annotations

import sys
from pathlib import Path


EXP_DIR = Path(__file__).resolve().parents[1]
TOOLS = EXP_DIR / "tools"
sys.path.insert(0, str(TOOLS))

from closure_stubs import (  # noqa: E402
    build_analysis,
    build_graph,
    expand_stub,
    load_project,
    production_semantic_projection,
    root_groups,
)
from common import canonical_bytes, load_json, repo_path  # noqa: E402


SELECTION = load_json(EXP_DIR / "config/development-selection-v1.json")
CONFIG_V1 = load_json(EXP_DIR / "config/closure-stub-v1.json")
CONFIG_V2 = load_json(EXP_DIR / "config/closure-stub-v2.json")


def sample(sample_id: str) -> dict:
    return next(
        item for item in SELECTION["samples"] if item["sample_id"] == sample_id
    )


def project(sample_id: str, *, reverse_input: bool = False):
    return load_project(
        repo_path(sample(sample_id)["catalog"]["path"]),
        reverse_input=reverse_input,
    )


def test_exact_alias_repair_connects_benddao_cross_unit_focus() -> None:
    facts = project("sample-002")
    graph = build_graph(facts, CONFIG_V2)
    focus = "fn-23c593c75b25ba9a5627"
    root = "fn-ba0fd81f1ad156a3cac3"
    alias_group = next(
        item for item in graph.alias_groups if focus in item["function_refs"]
    )
    assert len(alias_group["function_refs"]) >= 2
    assert focus in _reachable(graph.adjacency, {root})


def test_virtual_dispatch_repairs_p404_and_ethena() -> None:
    expected = {
        "sample-025": "fn-5464c239a221cc9b8f5a",
        "sample-052": "fn-cff6bbc80157e0cbf75f",
    }
    for sample_id, focus in expected.items():
        graph = build_graph(project(sample_id), CONFIG_V2)
        matching = [
            item
            for item in graph.virtual_dispatch_edges
            if item["override_target_function_ref"] == focus
        ]
        assert matching
        assert all(item["edge_kind"] == "conservative_virtual_dispatch" for item in matching)


def test_constructor_is_an_eligible_lifecycle_entry() -> None:
    facts = project("sample-077")
    graph = build_graph(facts, CONFIG_V2)
    constructor = "fn-2569cf91db9c2bf42fc3"
    entries = root_groups(facts, graph, CONFIG_V2)
    entry = next(item for item in entries if constructor in item["function_refs"])
    assert entry["function_kind"] == "constructor"
    assert constructor in graph.lifecycle_entry_refs


def test_v2_factorization_preserves_relations_and_expansion() -> None:
    facts = project("sample-025")
    analysis_v1, graph_v1 = build_analysis(facts, CONFIG_V1)
    analysis_v2, graph_v2 = build_analysis(facts, CONFIG_V2)
    stubs_v1 = {
        item["stub_ref"]: item
        for item in analysis_v1["relation_index"]["relation_stubs"]
    }
    stubs_v2 = {
        item["stub_ref"]: item
        for item in analysis_v2["relation_index"]["relation_stubs"]
    }
    assert set(stubs_v1) == set(stubs_v2)
    assert (
        analysis_v2["relation_index"]["metrics"]["stub_payload_bytes"]
        < analysis_v1["relation_index"]["metrics"]["stub_payload_bytes"]
    )
    stub_ref = sorted(stubs_v1)[0]
    expansion_v1 = expand_stub(facts, graph_v1, analysis_v1, stub_ref)
    expansion_v2 = expand_stub(facts, graph_v2, analysis_v2, stub_ref)
    assert expansion_v1["path_function_refs"] == expansion_v2["path_function_refs"]
    assert expansion_v1["effects"] == expansion_v2["effects"]


def test_reverse_shard_order_has_identical_semantics() -> None:
    forward, _ = build_analysis(project("sample-025"), CONFIG_V2)
    reverse, _ = build_analysis(
        project("sample-025", reverse_input=True), CONFIG_V2
    )
    assert canonical_bytes(production_semantic_projection(forward)) == canonical_bytes(
        production_semantic_projection(reverse)
    )


def test_filtered_entries_carry_machine_checkable_certificate() -> None:
    analysis, _ = build_analysis(project("sample-025"), CONFIG_V2)
    filtered = [
        item
        for item in analysis["closure"]["entries"]
        if item["closure_status"] == "certified_filtered"
    ]
    assert filtered
    assert all(
        item["certificate"]["certificate_kind"]
        == "no_authorization_influence_path"
        and not item["certificate"]["unresolved_or_dispatch_ambiguity_refs"]
        for item in filtered
    )


def _reachable(graph: dict[str, set[str]], roots: set[str]) -> set[str]:
    pending = list(roots)
    visited: set[str] = set()
    while pending:
        current = pending.pop()
        if current in visited:
            continue
        visited.add(current)
        pending.extend(graph.get(current, set()) - visited)
    return visited
