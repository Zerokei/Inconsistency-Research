"""Encoding must preserve source-backed binding/guard distinctions exactly."""
from copy import deepcopy
import pytest

from src.analysis.compact_graph import build_compact, restore_graph, unpack_tables, validate_compact


@pytest.fixture
def graph():
    return {
        "stage": "source_semantic_graph",
        "semantics": {"scope": "Parameters are frame-scoped; source is data."},
        "nodes": [
            {"id": "unit:f", "type": "unit", "unit_id": "f", "name": "C.f(address)", "evidence": ["ev:1"]},
            {"id": "symbol:f::x", "type": "formal_parameter", "name": "x", "unit": "f", "position": 0, "evidence": ["ev:1"]},
            {"id": "expression:long", "type": "expression", "text": "x", "scope": "f", "activation_guards": ["enabled"], "evidence": ["ev:1"]},
            {"id": "fact:C01", "type": "fact", "fact_id": "C01", "kind": "check", "unit": "f", "predicate": {"expression": "!enabled"}, "evidence": ["ev:1"]},
            {"id": "fact:E01", "type": "fact", "fact_id": "E01", "kind": "effect", "unit": "f", "predicate": None, "evidence": ["ev:2"]},
            {"id": "fact:E02", "type": "fact", "fact_id": "E02", "kind": "effect", "unit": "f", "evidence": ["ev:2"]},
        ],
        "edges": [
            {"id": "edge:long-1", "type": "binds_argument", "source": "expression:long", "target": "symbol:f::x", "call_frame": "frame:a", "position": 0, "evidence": ["ev:1"]},
            {"id": "edge:long-2", "type": "binds_argument", "source": "expression:long", "target": "symbol:f::x", "call_frame": "frame:b", "position": 0, "activation_guards": ["!blocked"], "evidence": ["ev:2"]},
        ],
        "evidence": {
            "ev:1": {"facts_pointer": "/units/0", "source": {"file": "a", "start_line": 10, "end_line": 11, "text": "function f(address x) {\n  use(x);"}},
            "ev:2": {"facts_pointer": "/facts/1", "source": {"file": "a", "start_line": 11, "end_line": 12, "text": "  use(x);\n}"}},
        },
        "frontier": [{"fact": "C01", "reason": "not an identity-prefixed reference"}],
    }


def test_scopes_branches_null_and_absent_survive_round_trip(graph):
    compact, mapping = build_compact(graph, "hash")
    restored = restore_graph(compact, mapping)
    assert restored == graph
    assert restored["frontier"][0]["fact"] == "C01"
    assert restored["nodes"][4]["predicate"] is None
    assert "predicate" not in restored["nodes"][5]
    assert compact["source_code"] == [{"file": "a", "segments": [[10, "function f(address x) {\n  use(x);\n}"]]}]
    assert validate_compact(graph, compact, mapping)["all_passed"]


def test_a_removed_branch_condition_is_detected(graph):
    compact, mapping = build_compact(graph, "hash")
    for table in compact["edges"]:
        if "activation_guards" in table["columns"]:
            table["rows"][0][table["columns"].index("activation_guards")] = []
        if "activation_guards" in table["defaults"]:
            table["defaults"]["activation_guards"] = []
    result = validate_compact(graph, compact, mapping)
    assert not result["checks"]["every_edge_attribute_retained"]
    assert not result["checks"]["round_trip_equal_all_fields"]


def test_conflicting_embedded_source_is_rejected(graph):
    graph["evidence"]["ev:2"]["source"]["text"] = "  another(x);\n}"
    with pytest.raises(ValueError, match="Contradictory source"):
        build_compact(graph, "hash")


def test_malformed_table_row_cannot_silently_drop_an_attribute(graph):
    compact, _ = build_compact(graph, "hash")
    damaged = deepcopy(compact["nodes"])
    damaged[0]["rows"][0].pop()
    with pytest.raises(ValueError, match="row width"):
        unpack_tables(damaged)
