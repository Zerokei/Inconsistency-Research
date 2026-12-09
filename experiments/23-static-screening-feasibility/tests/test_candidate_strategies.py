from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

from candidate_strategies import ProjectFacts, generate  # noqa: E402
from common import EXP_DIR, load_json  # noqa: E402


CONFIG = load_json(EXP_DIR / "config/candidate-paradigms-v1.json")


def function(ref: str, start: int, *, caller: str, modifiers=()) -> dict:
    return {
        "id": ref,
        "canonical_name": f"Fixture.{ref}()",
        "contract": "Fixture",
        "signature": f"{ref}()",
        "visibility": "external",
        "external_entry": True,
        "implemented": True,
        "target_scope": "target",
        "function_kind": "function",
        "caller_principal_ref": caller,
        "parameters": [],
        "modifiers": list(modifiers),
        "source_ref": {
            "source_id": "src-fixture",
            "start": start,
            "length": 10,
            "line_start": start,
            "line_end": start,
        },
    }


def fixture(*, both_guarded: bool = False, inert: bool = True) -> ProjectFacts:
    functions = {
        "fn-a": function("fn-a", 10, caller="var-caller"),
        "fn-b": function("fn-b", 20, caller="var-caller"),
        "fn-c": function("fn-c", 30, caller="var-caller"),
    }
    if inert:
        functions["fn-z"] = function("fn-z", 1000, caller="var-caller")
    effects = [
        {
            "id": "effect-a",
            "function_ref": "fn-a",
            "kind": "state_write",
            "target_variable_ref": "var-state",
            "target_expression": "state",
        },
        {
            "id": "effect-b",
            "function_ref": "fn-b",
            "kind": "state_write",
            "target_variable_ref": "var-state",
            "target_expression": "state",
        },
    ]
    guards = [
        {
            "id": "guard-a",
            "function_ref": "fn-a",
            "kind": "require",
            "expression": "msg.sender == admin",
            "variable_refs": ["var-caller", "var-admin"],
        }
    ]
    if both_guarded:
        guards.append(
            {
                "id": "guard-b",
                "function_ref": "fn-b",
                "kind": "require",
                "expression": "msg.sender == admin",
                "variable_refs": ["var-caller", "var-admin"],
            }
        )
    return ProjectFacts(
        catalog_path=Path("/fixture/catalog.json"),
        catalog={
            "case_id": "fixture",
            "metrics": {"store_bytes": 10000, "functions": len(functions)},
        },
        functions=functions,
        call_edges=[],
        effects=effects,
        guards=guards,
        data_edges=[],
        lifecycle_facts=[],
        unresolved=[],
        variables=[],
        state_relations=[
            {
                "variable_ref": "var-state",
                "writer_function_refs": ["fn-a", "fn-b"],
                "reader_function_refs": ["fn-c"],
            }
        ],
        function_shard_bytes={ref: 100 for ref in functions},
    )


def semantic(payload: dict) -> dict:
    return {
        "eligible_roots": payload["eligible_roots"],
        "strategies": payload["strategies"],
    }


def test_six_paradigms_keep_their_natural_units() -> None:
    output = generate(fixture(), CONFIG, {"fn-a": 1, "fn-b": 2, "fn-c": 3})
    assert len(output["strategies"]["all_entries"]["candidates"]) == 4
    assert len(output["strategies"]["effect_backward"]["candidates"]) == 2
    assert len(output["strategies"]["state_object"]["candidates"]) == 2
    assert len(output["strategies"]["authority_propagation"]["candidates"]) == 1
    assert len(output["strategies"]["relation_discrepancy"]["candidates"]) == 1
    assert len(output["strategies"]["poe_relation"]["candidates"]) == 2
    discrepancy = output["strategies"]["relation_discrepancy"]["candidates"][0]
    assert discrepancy["unit_type"] == "principal_object_effect_relation"
    assert discrepancy["root_refs"] == ["fn-a", "fn-b"]
    assert discrepancy["object_refs"] == ["variable:var-state"]


def test_inert_entry_does_not_change_existing_relative_order() -> None:
    with_inert = generate(fixture(inert=True), CONFIG, {"fn-a": 1, "fn-b": 2, "fn-c": 3})
    without = generate(fixture(inert=False), CONFIG, {"fn-a": 1, "fn-b": 2, "fn-c": 3})
    for strategy in CONFIG["strategies"]:
        left = [
            item["root_refs"]
            for item in with_inert["strategies"][strategy]["candidates"]
            if "fn-z" not in item["root_refs"]
        ]
        right = [
            item["root_refs"]
            for item in without["strategies"][strategy]["candidates"]
        ]
        assert left == right


def test_input_order_is_semantically_stable() -> None:
    original = fixture()
    reversed_project = deepcopy(original)
    reversed_project.functions = dict(reversed(list(original.functions.items())))
    reversed_project.effects.reverse()
    reversed_project.guards.reverse()
    assert semantic(generate(original, CONFIG, {})) == semantic(
        generate(reversed_project, CONFIG, {})
    )


def test_guard_removal_creates_relation_discrepancy() -> None:
    uniform = fixture(both_guarded=True)
    counterfactual = deepcopy(uniform)
    counterfactual.guards = [
        guard for guard in counterfactual.guards if guard["function_ref"] != "fn-b"
    ]
    before = generate(uniform, CONFIG, {})
    after = generate(counterfactual, CONFIG, {})
    assert before["strategies"]["relation_discrepancy"]["candidate_count"] == 0
    assert after["strategies"]["relation_discrepancy"]["candidate_count"] == 1
