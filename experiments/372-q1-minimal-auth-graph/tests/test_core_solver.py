import json
from dataclasses import replace
from itertools import product

import pytest

from q1_graph import (
    And, AuthorizationGraph, Constraint, Eq, Flag, MoneyAction, Neq, Not, Or,
    PersonAuthKind, RejectionCode, ShieldKind, ShieldMode, analyze_q1, asset_matches,
)


@pytest.fixture
def g():
    graph = AuthorizationGraph()
    graph.add_caller_node()
    graph.add_contract_node()
    for user in ("a", "b", "dst"):
        graph.add_user_node(user)
    return graph


def debit(graph, src="b", dst="dst", asset="T", **kwargs):
    return graph.add_money_edge(src, dst, asset=asset, **kwargs)


def auth(graph, grantee="U", owner="b", asset="T", kind=PersonAuthKind.ERC20_ALLOWANCE, **kwargs):
    return graph.add_auth_edge(grantee, owner, asset=asset, auth_kind=kind, **kwargs)


def shield(graph, target, mode, **kwargs):
    kind = (ShieldKind.A2_SIGNATURE if mode.name.startswith("A2")
            else ShieldKind.A3_ONCHAIN_COMMITMENT)
    return graph.add_edge_shield(target, kind=kind, mode=mode, principal="b", asset="T", **kwargs)


def edge(graph, edge_id):
    return next(e for e in analyze_q1(graph).checked_edges if e.edge_id == edge_id)


def test_self_payment_and_contract_output(g):
    incoming = debit(g, "U", "S", action=MoneyAction.ETH_PAYABLE_IN)
    outgoing = debit(g, "S", "dst", action=MoneyAction.CONTRACT_ETH_SEND)
    report = analyze_q1(g)
    assert report.verdict == "SAFE"
    assert [(e.edge_id, e.coverage_proof[0].rule) for e in report.checked_edges] == [(incoming, "R0")]
    assert [(e.edge_id, e.status) for e in report.non_q1_edges] == [(outgoing, "Q3_OUT_OF_Q1_ALARM_SCOPE")]


@pytest.mark.parametrize("kind,scope,asset,expected", [
    (PersonAuthKind.ERC20_ALLOWANCE, "T", "T", "COVERED_REACH"),
    (PersonAuthKind.ERC20_ALLOWANCE, "T", "Other", "SUSPICIOUS"),
    (PersonAuthKind.NFT_SINGLE_APPROVAL, "NFT(C, 1)", "NFT(C, 1)", "COVERED_REACH"),
    (PersonAuthKind.NFT_SINGLE_APPROVAL, "NFT(C, 1)", "NFT(C, 2)", "SUSPICIOUS"),
    (PersonAuthKind.NFT_OPERATOR_APPROVAL, "NFT_ALL(C)", "NFT(C, 2)", "COVERED_REACH"),
    (PersonAuthKind.NFT_OPERATOR_APPROVAL, "NFT(C, *)", "NFT(C, 99)", "COVERED_REACH"),
    (PersonAuthKind.NFT_OPERATOR_APPROVAL, "NFT_ALL(C)", "NFT(D, 2)", "SUSPICIOUS"),
])
def test_authorization_asset_scope(g, kind, scope, asset, expected):
    auth(g, asset=scope, kind=kind, consumed=(kind == PersonAuthKind.ERC20_ALLOWANCE))
    assert edge(g, debit(g, asset=asset)).status == expected


def test_asset_wildcards():
    assert asset_matches("*", "ETH", allow_nft_collection_wildcard=False)
    assert not asset_matches("NFT_ALL(C)", "NFT(C, 1)", allow_nft_collection_wildcard=False)
    assert not asset_matches("NFT_ALL(C)", "NFT(C, )")
    assert not asset_matches("NFT_ALL(C)", "NFT(C, 1, 2)")


def test_conditional_chain_proofs(g):
    g.require_neq("a", "U")
    g.require_neq("a", "b")
    a2 = auth(g, "a", "b", guard=[Neq("b", "U")])
    a1 = auth(g, "U", "a")
    result = edge(g, debit(g))
    assert result.status == "COVERED_REACH"
    assert {(p.when[-1], p.rule, p.auth_chain) for p in result.coverage_proof} == {
        (Eq("U", "b"), "R0", ()), (Neq("U", "b"), "R1", (a1, a2)),
    }


@pytest.mark.parametrize("grantee,kwargs,code", [
    ("S", {}, RejectionCode.HARD_RED_LINE_CONTRACT_SPENDER),
    ("U", {"enforced": False}, RejectionCode.UNENFORCED_CHECK),
    ("U", {"consumed": False}, RejectionCode.ALLOWANCE_NOT_CONSUMED),
])
def test_rejected_auth_diagnostics(g, grantee, kwargs, code):
    assert auth(g, grantee, source_ref="example:5", **kwargs) is None
    result = edge(g, debit(g))
    assert result.status == "SUSPICIOUS"
    assert not g.auth_edges
    assert [(r.code, r.source_ref) for r in result.diagnostic_breaks] == [(code, "example:5")]
    assert not edge(g, debit(g, asset="Other")).diagnostic_breaks


def test_money_never_delegates_authority(g):
    debit(g, "U", "b")
    result = edge(g, debit(g))
    assert result.counterexample.reach == ("U",)
    assert result.status == "SUSPICIOUS"


def test_named_shield_is_scoped_to_one_edge(g):
    first = debit(g)
    second = debit(g)
    s = shield(g, first, ShieldMode.A2_NAMED_CALLER, named_caller="U")
    report = analyze_q1(g)
    assert [e.status for e in report.checked_edges] == ["COVERED_SHIELD", "SUSPICIOUS"]
    assert report.checked_edges[0].coverage_proof[-1].shield_id == s
    assert report.checked_edges[1].edge_id == second
    assert report.checked_edges[1].counterexample.reach == ("U",)


@pytest.mark.parametrize("mode,kw", [
    (ShieldMode.A2_NAMED_CALLER, "named_caller"),
    (ShieldMode.A2_FIXED_RECIPIENT, "bound_recipient"),
    (ShieldMode.A3_FIXED_RECIPIENT, "bound_recipient"),
])
def test_bound_party_must_match_in_every_model(g, mode, kw):
    key = debit(g)
    actual = "U" if kw == "named_caller" else "dst"
    shield(g, key, mode, **{kw: "a"})
    result = edge(g, key)
    assert result.status == "SUSPICIOUS"
    assert all(not {"a", actual} <= set(group) for group in result.counterexample.partitions)
    g.require_eq("a", actual)
    assert edge(g, key).status == "COVERED_SHIELD"


@pytest.mark.parametrize("mode", [ShieldMode.A2_CONSIDERATION_SWAP, ShieldMode.A3_CONSIDERATION_SWAP])
@pytest.mark.parametrize("relay", [True, False])
def test_consideration_on_same_path(g, mode, relay):
    sale = debit(g)
    if relay:
        inbound = debit(g, "U", "S", "ETH", action=MoneyAction.ETH_PAYABLE_IN)
        paid = debit(g, "S", "b", "ETH", action=MoneyAction.CONTRACT_ETH_SEND,
                     guard=[Flag("paid")], satisfies_price="agreed_price")
        path = (inbound, paid)
    else:
        path = (debit(g, "U", "b", "ETH", guard=[Flag("paid")]),)
    shield(g, sale, mode, counter_edge_paths=[path])
    assert edge(g, sale).counterexample.flags == {"paid": False}
    g.require_flag("paid")
    result = edge(g, sale)
    assert result.status == "COVERED_SHIELD"
    assert result.coverage_proof[-1].counter_edge_path == path
    assert analyze_q1(g).verdict == "SAFE"


def test_alternative_settlements_and_bound_payee(g):
    sale = debit(g)
    left = debit(g, "U", "a", "ETH", guard=[Flag("side")])
    right = debit(g, "U", "a", "ETH", guard=[Not(Flag("side"))])
    shield(g, sale, ShieldMode.A3_CONSIDERATION_SWAP, bound_payee="a",
           counter_edge_paths=[(left,), (right,)])
    assert {p.counter_edge_path for p in edge(g, sale).coverage_proof} == {(), (left,), (right,)}


def test_counter_path_must_connect_at_same_contract(g):
    g.add_contract_node("vault")
    sale = debit(g)
    inbound = debit(g, "U", "S", "ETH")
    wrong = debit(g, "vault", "b", "ETH")
    person = debit(g, "U", "a", "ETH")
    forwarded = debit(g, "a", "b", "ETH")
    shield(g, sale, ShieldMode.A2_CONSIDERATION_SWAP,
           counter_edge_paths=[(), (inbound, wrong), (person, forwarded)])
    assert edge(g, sale).status == "SUSPICIOUS"


def test_shield_owner_asset_and_mode_binding(g):
    key = debit(g)
    g.require_neq("a", "b")
    for who, asset in [("a", "T"), ("b", "Other")]:
        g.add_edge_shield(key, kind=ShieldKind.A2_SIGNATURE, mode=ShieldMode.A2_NAMED_CALLER,
                          principal=who, asset=asset, named_caller="U")
    assert edge(g, key).status == "SUSPICIOUS"
    with pytest.raises(ValueError, match="incompatible"):
        g.add_edge_shield(key, kind=ShieldKind.A3_ONCHAIN_COMMITMENT, mode=ShieldMode.A2_NAMED_CALLER,
                          principal="b", asset="T", named_caller="U")


def test_rejected_evidence_specific_target(g):
    sale, other = debit(g), debit(g)
    rid = g.record_rejected_evidence(RejectionCode.HARD_RED_LINE_EXTERNAL_PERMIT,
                                     "Permit targets S", subject="b", target_edge_id=sale)
    assert [r.rejection_id for r in edge(g, sale).diagnostic_breaks] == [rid]
    assert edge(g, other).diagnostic_breaks == ()


def test_edge_and_global_infeasibility(g):
    g.require_flag("enabled")
    g.add_path_constraint(Or((Flag("enabled", False), Eq("b", "U"))))
    key = debit(g, guard=[Not(Eq("b", "U"))])
    assert analyze_q1(g).verdict == "SAFE"
    assert edge(g, key).status == "EDGE_INFEASIBLE"
    g.require_neq("b", "U")
    report = analyze_q1(g)
    assert report.verdict == "PATH_INFEASIBLE"
    assert [(e.edge_id, e.status) for e in report.checked_edges] == [(key, "EDGE_INFEASIBLE")]


@pytest.mark.parametrize("address", ["U", "b", "vault"])
def test_contract_sort_through_transitive_free_symbol(g, address):
    g.add_contract_node("vault")
    g.require_neq("vault", "S")
    g.require_eq("free", "S")
    g.require_eq("free", address)
    assert analyze_q1(g).verdict == "PATH_INFEASIBLE"


def test_roundtrip_and_graph_validation(g):
    g.require_eq("b", "a")
    expression = And((Or((Flag("a"), Neq("a", "b"))), Not(Flag("b", False)), Eq("a", "a")))
    assert Constraint.from_dict(json.loads(json.dumps(expression.to_dict()))) == expression
    with pytest.raises(ValueError):
        Constraint.from_dict({"op": "flag", "name": "x", "expected": "False"})
    key = debit(g, guard=[expression], meta={"lines": [3, 5]})
    shield(g, key, ShieldMode.A2_FIXED_RECIPIENT, bound_recipient="dst")
    archive = json.loads(json.dumps(g.to_dict()))
    assert archive["money_edges"][0]["guard"] == [expression.to_dict()]
    assert archive["edge_shields"][0]["target_edge_id"] == key
    assert json.loads(json.dumps(analyze_q1(g).to_dict()))["verdict"] == "SAFE"
    assert g.validate() == []
    g.money_edges[key] = replace(g.money_edges[key], src="absent")
    assert g.validate()
    with pytest.raises(ValueError, match="endpoint"):
        analyze_q1(g)


def test_invalid_graph_inputs(g):
    assert AuthorizationGraph().validate()
    with pytest.raises(ValueError, match="Caller"):
        g.add_caller_node("other")
    with pytest.raises(ValueError, match="owner"):
        auth(g, owner="S")
    key = debit(g, edge_id="m2")
    assert debit(g) != key
    with pytest.raises(ValueError, match="duplicate"):
        debit(g, edge_id=key)
    for target, paths in [("missing", []), (key, [["missing"]])]:
        with pytest.raises(ValueError, match="Unknown money edge"):
            shield(g, target, ShieldMode.A3_CONSIDERATION_SWAP, counter_edge_paths=paths)


@pytest.mark.parametrize("zero", ["0", 0])
def test_zero_debit(g, zero):
    assert debit(g, amount=zero) is None
    assert not g.money_edges
    assert g.rejected_evidence[0].code == RejectionCode.ZERO_AMOUNT_IGNORED
    assert analyze_q1(g).verdict == "SAFE"


def test_irrelevant_aliases_and_other_assets_do_not_branch(g):
    for i in range(100):
        g.add_user_node(f"user{i}")
        auth(g, f"user{i}", asset="Other", guard=[Flag(f"f{i}")])
    key = debit(g)
    auth(g)
    assert len(edge(g, key).coverage_proof) == 2


def test_symbolic_results_against_exhaustive_concrete_assignments(g):
    # Exhaust all 5 partitions of U/a/b and all 4 assignments to x/y. Compute
    # the expected outcome directly from the small formula, without the solver.
    g.require_eq("dst", "a")
    target = debit(g, guard=[Or((Eq("a", "b"), Flag("x")))])
    auth(g, owner="a", guard=[Flag("y")])
    auth(g, "a", "b", guard=[Flag("x")])
    shield(g, target, ShieldMode.A3_FIXED_RECIPIENT, bound_recipient="b", guard=[Flag("y", False)])
    result = edge(g, target)
    example = result.counterexample
    assert example is not None
    countermodels = set()
    for a, b in ((0, 0), (0, 1), (1, 0), (1, 1), (1, 2)):
        for x, y in product((False, True), repeat=2):
            if not (a == b or x):
                continue
            reachable = {0}
            if y:
                reachable.add(a)
            if x and a in reachable:
                reachable.add(b)
            if b not in reachable and not (a == b and not y):
                countermodels.add((a == 0, b == 0, a == b, x, y))
    classes = {v: i for i, group in enumerate(example.partitions) for v in group}
    assert (classes["a"] == classes["U"], classes["b"] == classes["U"],
            classes["a"] == classes["b"], example.flags["x"], example.flags["y"]) in countermodels
    # Complete each partition/flag assignment as a separate guarded graph.
    for a, b in ((0, 0), (0, 1), (1, 0), (1, 1), (1, 2)):
        for x, y in product((False, True), repeat=2):
            fixed = [Flag("x", x), Flag("y", y)]
            for lhs, rhs, equal in [("U", "a", a == 0), ("U", "b", b == 0), ("a", "b", a == b)]:
                fixed.append(Eq(lhs, rhs) if equal else Neq(lhs, rhs))
            g.path_constraints.append(And(tuple(fixed)))
            status = edge(g, target).status
            g.path_constraints.pop()
            assert (status == "EDGE_INFEASIBLE") == (a != b and not x)
            assert (status == "SUSPICIOUS") == ((a == 0, b == 0, a == b, x, y) in countermodels)
