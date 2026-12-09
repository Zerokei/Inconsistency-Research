from __future__ import annotations

import sys
from pathlib import Path


EXPERIMENT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXPERIMENT / "tools"))

from evaluate_call_connected_source_facts import call_connected_entrypoints  # noqa: E402
from query_on_demand_view import (  # noqa: E402
    backward_data_closure,
    forbidden_fields,
    function_shard_key,
    shard_key,
)


def test_collection_specific_shard_keys_are_stable() -> None:
    assert function_shard_key("fn-abcdef") == "abcdef"
    assert shard_key("var-abcdef") == "a"
    assert function_shard_key(None) == "global"


def test_backward_data_closure_follows_only_predecessors() -> None:
    edges = [
        {
            "id": "flow-1",
            "function_ref": "fn-a",
            "source_refs": ["var-a"],
            "target_ref": "guard-a",
            "source_ref": {"start": 2},
        },
        {
            "id": "flow-2",
            "function_ref": "fn-a",
            "source_refs": ["var-b"],
            "target_ref": "var-a",
            "source_ref": {"start": 1},
        },
        {
            "id": "flow-unrelated",
            "function_ref": "fn-a",
            "source_refs": ["var-x"],
            "target_ref": "var-y",
            "source_ref": {"start": 3},
        },
    ]
    selected, nodes, truncated = backward_data_closure(edges, ["guard-a"], 10)
    assert [item["id"] for item in selected] == ["flow-2", "flow-1"]
    assert {"guard-a", "var-a", "var-b"} <= nodes
    assert not truncated


def test_forbidden_fields_finds_nested_policy_judgment() -> None:
    value = {"facts": [{"safe": True}, {"violation": "not allowed"}]}
    assert forbidden_fields(value, {"violation"}) == ["$.facts[1].violation"]


def test_call_connected_oracle_rejects_unrelated_capsule_entry() -> None:
    facts = {
        "function_index": [
            {
                "id": "fn-focus",
                "canonical_name": "C.onlyRole()",
                "external_entry": False,
                "implemented": True,
                "target_scope": "target",
            },
            {
                "id": "fn-real",
                "canonical_name": "C.mint()",
                "external_entry": True,
                "implemented": True,
                "target_scope": "target",
            },
            {
                "id": "fn-sibling",
                "canonical_name": "C.uri()",
                "external_entry": True,
                "implemented": True,
                "target_scope": "target",
            },
        ],
        "call_edges": [
            {
                "source_function_ref": "fn-real",
                "target_function_ref": "fn-focus",
                "dispatch_candidate_refs": [],
            }
        ],
        "capsules": [
            {
                "focus_function_ref": "fn-focus",
                "entrypoint_refs": ["fn-real", "fn-sibling"],
            }
        ],
    }
    roots, traces = call_connected_entrypoints(
        facts, {"fn-real", "fn-sibling"}
    )
    assert roots == {"fn-real"}
    assert traces[0]["call_connected_candidate_entry_refs"] == ["fn-real"]
