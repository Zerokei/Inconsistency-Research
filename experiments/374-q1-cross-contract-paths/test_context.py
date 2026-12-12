from copy import deepcopy

import pytest

from q1_graph import build_from_case_dict, run_case_dict
from q1_graph.snippets import build_source_view
from q1_graph.webapp import analyze_payload


ROOT = "Gateway.sol:2"
LEAF = "Journal.sol:2"


def origin(frame="child", **extra):
    return {"frame": frame, "source_ref": ROOT if frame == "entry" else LEAF, **extra}


def case():
    return {
        "case_id": "journal",
        "contracts": ["G", "J", "T"],
        "users": ["V"],
        "facts": [
            {
                "kind": "transfer_from",
                "src": "@payer",
                "dst": "@this",
                "asset": "ERC20(T)",
                "edge_id": "post",
            }
        ],
        "path_constraints": [{"op": "member", "list": "J.services", "key": "@sender"}],
        "execution_context": {
            "deployment": {
                "addresses": {"G.journal": {"value": "J", "source_ref": ROOT}},
                "lists": {"J.services": {"closed": True, "members": {"G": True}, "source_ref": LEAF}},
                "flags": {"J.active": {"value": None, "source_ref": LEAF}},
            },
            "frames": [
                {"id": "entry", "kind": "ENTRY", "target": "G", "source_ref": ROOT},
                {
                    "id": "child",
                    "parent": "entry",
                    "kind": "CALL",
                    "target": "$G.journal",
                    "args": {"payer": "@sender"},
                    "source_ref": LEAF,
                },
            ],
            "origins": {"facts": [origin()], "constraints": [origin()]},
        },
    }


def test_frame_and_deployment_lowering_without_input_mutation():
    c = case()
    before = deepcopy(c)
    r = run_case_dict(c)
    assert r.report.verdict == "SAFE"
    g = r.graph.to_dict()
    assert g["money_edges"][0]["src"] == "U"
    assert g["money_edges"][0]["dst"] == "J"
    assert g["execution_context"]["frames"][1]["sender"] == "G"
    assert g["path_constraints"][0] == {"op": "or", "clauses": [{"op": "eq", "lhs": "G", "rhs": "G"}]}
    assert c == before


def test_open_closed_explicit_false_and_disabled_condition():
    c = case()
    lookup = c["execution_context"]["deployment"]["lists"]["J.services"]
    lookup["members"] = {}
    assert analyze_payload(c)["report"]["verdict"] == "PATH_INFEASIBLE"
    assert analyze_payload(dict(c, disabled_constraint_indices=[0]))["report"]["verdict"] == "SAFE"
    lookup["closed"] = False
    assert analyze_payload(c)["report"]["verdict"] == "SAFE"
    lookup["members"]["G"] = False
    assert analyze_payload(c)["report"]["verdict"] == "PATH_INFEASIBLE"


def test_local_guard_and_three_valued_scalar():
    c = case()
    c["facts"][0].update(src="V", guard=[{"op": "flag", "name": "$J.active"}])
    c["path_constraints"].append({"op": "neq", "lhs": "V", "rhs": "U"})
    c["execution_context"]["origins"]["constraints"].append(origin())
    active = c["execution_context"]["deployment"]["flags"]["J.active"]
    for value, status in [(False, "EDGE_INFEASIBLE"), (None, "SUSPICIOUS"), (True, "SUSPICIOUS")]:
        active["value"] = value
        assert run_case_dict(c).report.checked_edges[0].status == status


@pytest.mark.parametrize("kind", ["allowance_spend", "signature", "onchain_commitment"])
def test_purpose_bound_evidence(kind):
    c = case()
    c["facts"][0]["src"] = "V"
    other = dict(c["facts"][0], edge_id="next")
    bindings = {
        "allowance_spend": {"owner": "V", "spender": "U", "asset": "ERC20(T)"},
        "signature": {"signer": "V", "signed_assets": ["ERC20(T)"], "signed_recipient": "J"},
        "onchain_commitment": {
            "creator": "V",
            "committed_assets": ["ERC20(T)"],
            "committed_recipient": "J",
        },
    }
    c["facts"].extend([other, dict(kind=kind, **bindings[kind])])
    scope = origin(target="child.post")
    if kind != "allowance_spend":
        scope["domain"] = "J"
    c["execution_context"]["origins"]["facts"].extend([origin(), scope])
    r = run_case_dict(c)
    assert r.report.checked_edges[0].status.startswith("COVERED")
    assert r.report.checked_edges[1].status == "SUSPICIOUS"
    assert all(s.target_edge_id == "child.post" for s in r.graph.edge_shields.values())
    disabled = analyze_payload(dict(c, disabled_fact_indices=[0]))
    assert [e["status"] for e in disabled["report"]["checked_edges"]] == ["SUSPICIOUS"]


def test_delegate_and_repeated_call_identity():
    c = case()
    ctx = c["execution_context"]
    ctx["frames"][1]["kind"] = "DELEGATECALL"
    ctx["frames"].append(dict(ctx["frames"][1], id="again", kind="CALL"))
    ctx["origins"]["facts"].append(origin("again"))
    c["facts"].append(deepcopy(c["facts"][0]))
    g = build_from_case_dict(c).build()
    assert g.execution_context["frames"][1]["sender"] == "U"
    assert g.money_edges["child.post"].dst == "G"
    assert g.money_edges["again.post"].dst == "J"


def test_aliases_read_one_open_mapping():
    c = case()
    ctx = c["execution_context"]
    ctx["deployment"]["lists"]["J.services"].update(closed=False, members={})
    c["path_constraints"] = [
        {"op": "eq", "lhs": "U", "rhs": "V"},
        {"op": "member", "list": "J.services", "key": "U"},
        {"op": "not", "clause": {"op": "member", "list": "J.services", "key": "V"}},
    ]
    ctx["origins"]["constraints"] = [origin() for _ in c["path_constraints"]]
    assert run_case_dict(c).report.verdict == "PATH_INFEASIBLE"


@pytest.mark.parametrize("change", ["parent", "asset", "origin", "closure", "read", "domain"])
def test_invalid_context(change):
    c = case()
    ctx = c["execution_context"]
    if change == "parent":
        ctx["frames"][1]["parent"] = "child"
    elif change == "asset":
        c["facts"][0]["asset"] = "ERC20"
    elif change == "origin":
        ctx["origins"]["constraints"].clear()
    elif change == "closure":
        ctx["deployment"]["lists"]["J.services"]["closed"] = "false"
    elif change == "read":
        ctx["deployment"]["addresses"]["G.journal"]["value"] = None
    else:
        c["facts"].append(dict(kind="signature", signer="V", signed_assets=["ERC20(T)"]))
        ctx["origins"]["facts"].append(origin(target="child.post", domain="G"))
    with pytest.raises(ValueError):
        build_from_case_dict(c)


def test_two_source_views(tmp_path):
    for name in ["Gateway", "Journal"]:
        (tmp_path / f"{name}.sol").write_text(
            f"contract {name} {{\n    function record() public {{}}\n}}\n"
        )
    c = case()
    g, r = build_from_case_dict(c).analyze()
    view = build_source_view(c, g, r, repo_root=tmp_path)
    assert view["fact_summaries"][0]["frame"] == "child"
    v = view["views_v2"]
    assert {n["file"] for n in v["functions"]["nodes"]} == {"Gateway.sol", "Journal.sol"}
    assert {loc["file"] for item in v["evidence"] for loc in item["locations"]} == {
        "Gateway.sol",
        "Journal.sol",
    }


def test_explicit_unknown_closed_key_and_guard_only():
    c = case()
    listing = c["execution_context"]["deployment"]["lists"]["J.services"]
    listing["members"]["G"] = None
    c["facts"][0]["guard"] = [c["path_constraints"].pop()]
    c["execution_context"]["origins"]["constraints"].clear()
    c["facts"][0]["src"] = "V"
    assert run_case_dict(c).report.verdict == "SUSPICIOUS"
    listing["members"].clear()
    r = run_case_dict(c).report
    assert r.verdict == "SAFE" and r.checked_edges[0].status == "EDGE_INFEASIBLE"


def test_only_referenced_consideration_leg_can_cover_delivery():
    c = case()
    c["facts"] = [
        dict(kind="transfer_from", src="V", dst="U", asset="ERC20(T)", edge_id="delivery"),
        dict(kind="transfer_from", src="U", dst="V", asset="ETH", edge_id="payment", amount="n"),
        dict(kind="transfer_from", src="U", dst="J", asset="ETH", edge_id="other", amount="n"),
        dict(
            kind="signature",
            signer="V",
            signed_assets=["ERC20(T)"],
            signed_price_asset="ETH",
            signed_payee="V",
            signed_price_amount="n",
        ),
    ]
    proof = origin(target="child.delivery", domain="J", counter_edge_paths=[["child.other"]])
    c["execution_context"]["origins"]["facts"] = [origin(), origin(), origin(), proof]
    assert run_case_dict(c).report.checked_edges[0].status == "SUSPICIOUS"
    proof["counter_edge_paths"] = [["child.payment"]]
    r = run_case_dict(c)
    assert r.report.checked_edges[0].status == "COVERED_SHIELD"
    compiled = r.graph.to_dict()["execution_context"]["compiled_origins"]
    assert all(row["domain"] == "J" for row in compiled["shields"].values())
