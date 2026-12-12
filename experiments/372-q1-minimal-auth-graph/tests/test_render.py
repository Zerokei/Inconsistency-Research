from itertools import combinations
from xml.etree import ElementTree as ET

import pytest

from q1_graph import (
    And, AuthorizationGraph, Eq, Flag, Neq, Not, Or, PersonAuthKind, ShieldKind,
    RejectionCode, ShieldMode, analyze_q1,
)
from q1_graph.render import render_html, render_mermaid, render_svg, render_text

SVG = {"s": "http://www.w3.org/2000/svg"}


def graph_with(*users):
    graph = AuthorizationGraph()
    graph.add_caller_node()
    for user in users:
        graph.add_user_node(user)
    graph.add_contract_node()
    return graph


def allowance(graph, spender, owner, asset):
    return graph.add_auth_edge(spender, owner, asset=asset, auth_kind=PersonAuthKind.ERC20_ALLOWANCE)


@pytest.fixture
def a1():
    g = graph_with("owner", "recipient")
    allowance(g, "U", "owner", "T")
    g.add_money_edge("owner", "recipient", asset="T", amount="25")
    g.add_money_edge("S", "recipient", asset="T")
    return g


@pytest.fixture
def quixotic():
    g = graph_with("seller", "buyer")
    sale = g.add_money_edge("seller", "buyer", asset="NFT", edge_id="sale")
    payment = g.add_money_edge("buyer", "seller", asset="ETH", edge_id="pay")
    g.add_edge_shield(sale, kind=ShieldKind.A2_SIGNATURE, mode=ShieldMode.A2_CONSIDERATION_SWAP,
                      asset="NFT", principal="seller", bound_payee="seller", counter_edge_paths=[[payment]])
    allowance(g, "S", "buyer", "ETH")
    g.require_flag("listed")
    return g


@pytest.fixture
def scoped():
    g = graph_with("b", "dst")
    for key in ("covered", "uncovered"):
        g.add_money_edge("b", "dst", asset="T", edge_id=key)
    g.add_edge_shield("covered", kind=ShieldKind.A3_ONCHAIN_COMMITMENT, mode=ShieldMode.A3_FIXED_RECIPIENT,
                      asset="T", principal="b", bound_recipient="dst")
    return g


@pytest.fixture
def infeasible():
    g = graph_with()
    g.add_money_edge("U", "S", asset="T")
    g.require_flag("approved")
    g.require_flag("approved", False)
    return g


ODD = '<a>&" |#quot; [0] `'


@pytest.fixture
def special():
    g = graph_with(ODD)
    g.add_money_edge("U", ODD, asset=ODD, amount='x & "y"')
    return g


def xml(graph, **kwargs):
    return ET.fromstring(render_svg(graph, analyze_q1(graph), **kwargs))


@pytest.mark.parametrize("fixture,verdict", [
    ("a1", "SAFE"), ("quixotic", "SUSPICIOUS"), ("scoped", "SUSPICIOUS"),
    ("infeasible", "PATH_INFEASIBLE"), ("special", "SAFE"),
])
def test_svg_is_xml_with_final_verdict_and_valid_markers(request, fixture, verdict):
    root = xml(request.getfixturevalue(fixture))
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert len(root.attrib["viewBox"].split()) == 4
    assert root.findall("s:text", SVG)[-1].text == verdict
    markers = {f"url(#{node.get('id')})" for node in root.findall(".//s:marker", SVG)}
    paths = root.findall("s:path", SVG)
    assert paths and all(path.get("marker-end") in markers for path in paths)


def test_a1_shows_both_proof_branches_and_q3_scope(a1):
    result = render_text(a1, analyze_q1(a1), title="代扣")
    for phrase in ("# 代扣", "SAFE", "CALLER", "USER", "CONTRACT", "Φ_p = ⊤", "COVERED_REACH",
                   "R0 · when U = owner · auth_chain = ∅", "R1 · when U ≠ owner · auth_chain = a1",
                   "Q3_OUT_OF_Q1_ALARM_SCOPE · m2 · S → recipient"):
        assert phrase in result


def test_a1_mermaid_styles(a1):
    result = render_mermaid(a1, analyze_q1(a1))
    assert result.startswith("flowchart LR\n")
    for phrase in ('(("U")):::caller', '(("owner")):::reachable', '(("recipient")):::user',
                   '("S"):::contract', 'n0 -->|"auth A1 (T)"| n1', 'money: T (25)',
                   "#DBEAFE", "#1D4ED8", "#DCFCE7", "#15803D"):
        assert phrase in result


@pytest.mark.parametrize("renderer", [render_text, render_html])
def test_quixotic_evidence_and_counterexample(quixotic, renderer):
    result = renderer(quixotic, analyze_q1(quixotic))
    for phrase in ("🛡", "COVERED_SHIELD", "A2_SIGNATURE", "A2_CONSIDERATION_SWAP", "shield_id = s1",
                   "counter_edge_path = pay", "🚨 SUSPICIOUS", "partitions", "{buyer}", "flags", "listed",
                   "true", "reach = {U}", "missing_reason", "diagnostic_breaks", "r1", "grantee=S",
                   "✗ HARD_RED_LINE_CONTRACT_SPENDER", "Contract allowance does not authorize the caller."):
        assert phrase in result


def test_quixotic_reciprocal_curves_are_symmetric_about_user_ports(quixotic):
    root = xml(quixotic)
    def curve(edge):
        path = root.find(f's:path[@data-edge="{edge}"]', SVG)
        assert path is not None
        return path.attrib["d"].replace("M", "").replace("Q", " ").split()

    x1, y1, mid, top, x2, _ = map(float, curve("sale"))
    x3, y3, mid2, bottom, x4, _ = map(float, curve("pay"))
    cy = float(root.find('s:g[@data-node="seller"]/s:circle', SVG).attrib["cy"])
    assert (x1, x2, mid) == (x4, x3, mid2)
    assert top < y1 < cy < y3 < bottom
    assert cy - top == pytest.approx(bottom - cy)
    assert root.find('s:g[@data-node="seller"]', SVG).get("fill") == "#F1F5F9"
    assert root.find('s:g[@data-node="buyer"]', SVG).get("fill") == "#FEE2E2"
    assert root.find('s:path[@data-edge="r1"]', SVG).get("stroke-dasharray")
    mermaid = render_mermaid(quixotic, analyze_q1(quixotic))
    for phrase in ("🛡 A2_CONSIDERATION_SWAP: NFT", "🚨 ETH", "linkStyle 1 stroke:#DC2626",
                   '-.->|"✗ HARD_RED_LINE_CONTRACT_SPENDER"|'):
        assert phrase in mermaid


def test_shield_only_applies_to_target_edge(scoped):
    root = xml(scoped)
    assert root.find('s:g[@data-node="b"]', SVG).get("stroke") == "#DC2626"
    for edge, color in (("covered", "#1D4ED8"), ("uncovered", "#DC2626")):
        assert root.find(f's:path[@data-edge="{edge}"]', SVG).get("stroke") == color
    page = render_html(scoped, analyze_q1(scoped))
    assert page.count("<article ") == 2
    protected, alarm = page.split("<article ")[1:]
    assert "A3_FIXED_RECIPIENT" in protected and "partitions" not in protected
    assert "partitions" in alarm and "A3_FIXED_RECIPIENT" not in alarm


def test_path_and_edge_infeasibility(infeasible):
    report = analyze_q1(infeasible)
    assert "PATH_INFEASIBLE" in render_text(infeasible, report)
    assert "guard 无法同时满足" in render_html(infeasible, report)
    g = graph_with()
    g.add_path_constraint(And((Not(Eq("a", "b")), Or((Flag("ready"), Neq("a", "b"))))))
    g.add_money_edge("U", "S", asset="T", guard=[Eq("a", "b")])
    result = render_text(g, analyze_q1(g))
    assert "SAFE" in result and "EDGE_INFEASIBLE" in result
    assert "¬(a = b) ∧ (ready ∨ a ≠ b)" in result


def test_special_labels_round_trip_and_stay_data(special):
    title = '</title><script>alert(1)</script>\n"'
    report = analyze_q1(special)
    root = xml(special, title=title)
    assert root.find("s:title", SVG).text == title
    assert ODD in [node.get("data-node") for node in root.findall("s:g", SVG)]
    assert any(ODD in (t.text or "") for t in root.findall(".//s:text", SVG))
    mm = render_mermaid(special, report, title=title)
    assert ODD not in mm and "<script>" not in mm and "&#" not in mm
    assert "((" + '"#60;a#62;#38;#34; #124;#35;quot#59; #91;0#93; #96;"' + "))" in mm
    page = render_html(special, report, title=title)
    assert "<script>" not in page and "src=" not in page and "<link " not in page
    assert render_svg(special, report, title=title) in page


def test_dense_parallel_and_self_loop_labels_fit_inside_viewbox():
    g = graph_with("b", "c")
    for src, dst in (("b", "b"), ("U", "S"), ("b", "c"), ("c", "b"), ("b", "c"), ("b", "b")):
        g.add_money_edge(src, dst, asset="资产<&>" * 12)
    root = xml(g)
    assert " C" in root.find('s:path[@data-edge="m1"]', SVG).get("d")
    _, _, width, height = map(float, root.get("viewBox").split())
    boxes = []
    for rect in root.findall("s:g[@data-label]/s:rect", SVG):
        x, y, w, h = (float(rect.get(k)) for k in ("x", "y", "width", "height"))
        assert 0 <= x < x+w <= width and 0 <= y < y+h <= height
        boxes.append((x, y, x+w, y+h))
    assert len(boxes) == 6
    for (x1, y1, x2, y2), (a1, b1, a2, b2) in combinations(boxes, 2):
        assert x2 <= a1 or a2 <= x1 or y2 <= b1 or b2 <= y1


def test_single_ended_rejection_is_an_annotation():
    g = graph_with("b")
    g.record_rejected_evidence(RejectionCode.UNENFORCED_CHECK, "failed", subject="b")
    note = xml(g).find('s:path[@data-edge="r1"]', SVG)
    assert note.get("stroke-dasharray") and note.get("marker-end") is None
    assert 'n1 -.- note0["✗ UNENFORCED_CHECK"]' in render_mermaid(g, analyze_q1(g))


def test_a3_settlement_proof_preserves_hop_order():
    g = graph_with("seller", "buyer")
    g.add_money_edge("seller", "buyer", asset="NFT", edge_id="goods")
    g.add_money_edge("buyer", "S", asset="T", edge_id="collect")
    g.add_money_edge("S", "seller", asset="T", edge_id="settle")
    g.add_edge_shield("goods", kind=ShieldKind.A3_ONCHAIN_COMMITMENT, mode=ShieldMode.A3_CONSIDERATION_SWAP,
                      principal="seller", asset="NFT", counter_edge_paths=[["collect", "settle"]])
    for renderer in (render_text, render_html):
        output = renderer(g, analyze_q1(g))
        assert "A3_ONCHAIN_COMMITMENT" in output and "counter_edge_path = collect → settle" in output
