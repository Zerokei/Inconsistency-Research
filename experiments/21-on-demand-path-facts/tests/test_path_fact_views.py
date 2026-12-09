from __future__ import annotations

import sys
from pathlib import Path


EXPERIMENT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXPERIMENT / "tools"))

from extract_path_fact_view import adaptive_tier, select_functions  # noqa: E402
from run_path_fact_views import forbidden_fields  # noqa: E402


CONFIG = {
    "authorization_call_kinds": ["internal", "library", "modifier"],
    "boundary_call_kinds": [
        "internal",
        "library",
        "modifier",
        "external",
        "low_level",
    ],
    "authorization_max_depth": 2,
    "boundary_max_depth": 4,
    "max_functions": 3,
}


def function(identifier: str, *, modifiers: list[dict] | None = None) -> dict:
    return {
        "id": identifier,
        "modifiers": modifiers or [],
        "effect_refs": [f"effect-{identifier}"],
    }


def call(
    identifier: str,
    source: str,
    target: str | None,
    kind: str,
    *,
    destination_refs: list[str] | None = None,
    caller_context: str = "preserved",
) -> dict:
    return {
        "id": identifier,
        "source_function_ref": source,
        "target_function_ref": target,
        "dispatch_candidate_refs": [],
        "kind": kind,
        "destination_variable_refs": destination_refs or [],
        "caller_context": caller_context,
        "source_ref": {"start": 0},
    }


def test_forbidden_fields_finds_nested_semantic_leak() -> None:
    value = {"safe": [{"violation": "must not appear"}]}
    assert forbidden_fields(value, {"violation"}) == ["$.safe[0].violation"]


def test_select_functions_is_depth_and_budget_bounded() -> None:
    functions = {name: function(name) for name in ("a", "b", "c", "d")}
    calls = [
        call("ab", "a", "b", "internal"),
        call("bc", "b", "c", "internal"),
        call("cd", "c", "d", "internal"),
    ]
    selected, depths, gaps = select_functions(
        "a", functions, calls, {"internal"}, max_depth=3, max_functions=3
    )
    assert selected == {"a", "b", "c"}
    assert depths == {"a": 0, "b": 1, "c": 2}
    assert gaps == ["function_budget_exhausted"]


def test_adaptive_tier_stays_direct_without_expandable_structure() -> None:
    functions = {"a": function("a")}
    assert adaptive_tier("a", functions, [], CONFIG) == ("direct", [])


def test_adaptive_tier_selects_authorization_for_internal_callee() -> None:
    functions = {"a": function("a"), "b": function("b")}
    calls = [call("ab", "a", "b", "internal")]
    tier, reasons = adaptive_tier("a", functions, calls, CONFIG)
    assert tier == "authorization"
    assert reasons == ["resolved_internal_or_modifier_callee"]


def test_adaptive_tier_selects_boundary_for_identity_changing_edge() -> None:
    functions = {
        "a": function("a", modifiers=[{"function_ref": "b"}]),
        "b": function("b"),
        "c": function("c"),
    }
    calls = [
        call("ab", "a", "b", "modifier"),
        call(
            "bc",
            "b",
            "c",
            "external",
            caller_context="changes_to_calling_contract",
        ),
    ]
    tier, reasons = adaptive_tier("a", functions, calls, CONFIG)
    assert tier == "boundary"
    assert "modifier_details_required" in reasons
    assert "resolved_or_identity_changing_boundary" in reasons
