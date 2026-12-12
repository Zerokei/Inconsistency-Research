import json
from copy import deepcopy
from io import BytesIO
from pathlib import Path

import pytest

from q1_graph.loader import run_case_dict
from q1_graph.snippets import REPO_ROOT, build_source_view
from q1_graph.webapp import DEFAULT_SUITE, _Handler, analyze_payload, get_templates_payload


CASES = {case["case_id"]: case for case in json.loads(DEFAULT_SUITE.read_text())["cases"]}
TEMPLATES = {t["id"]: t["case"] for t in get_templates_payload()["templates"]}
REAL_CASES = [key for key in CASES if not key.startswith("ce_")]
SYNTHETIC_CASES = [key for key in CASES if key.startswith("ce_")]


def check_line_mapping(case, view):
    assert view["has_extra_context"] == any(not b["is_primary"] for b in view["blocks"])
    summaries = view["fact_summaries"]
    assert [s["fact_index"] for s in summaries] == list(range(len(case["facts"])))
    for summary in summaries:
        index = summary["fact_index"]
        assert summary["kind"] == case["facts"][index]["kind"]
        matching = [(b["block_id"], line["line_no"]) for b in view["blocks"]
                    for line in b["lines"] for h in line["highlights"] if h["fact_index"] == index]
        assert matching == [(summary["block_id"], n)
                            for n in range(summary["start_line"], summary["end_line"] + 1)]
    for block in view["blocks"]:
        assert any(line["highlights"] for line in block["lines"]) == block["is_primary"]
        for line in block["lines"]:
            for h in line["highlights"]:
                assert h == {k: summaries[h["fact_index"]][k] for k in h}
                assert {"kind", "status", "category", "edge_id", "shield_ids", "label",
                        "enabled", "rejection_codes", "fact_index"} == h.keys()


def check_real(case, view):
    assert view["mode"] == "real_source"
    check_line_mapping(case, view)
    seen = set()
    for b in view["blocks"]:
        source = (REPO_ROOT / b["file"]).read_text().splitlines()
        for line in b["lines"]:
            n = line["line_no"]
            assert line["code"] == source[n-1]
            assert (b["file"], n) not in seen
            seen.add((b["file"], n))
        for summary in view["fact_summaries"]:
            if summary["block_id"] == b["block_id"]:
                file, suffix = summary["source_ref"].rsplit(":", 1)
                bounds = list(map(int, suffix.split("-")))
                assert (file, bounds[0], bounds[-1]) == (b["file"], summary["start_line"], summary["end_line"])


@pytest.mark.parametrize("key", REAL_CASES)
def test_all_real_cases_match_repository_lines(key):
    assert len(REAL_CASES) == 10
    check_real(CASES[key], analyze_payload(CASES[key])["source_view"])


@pytest.mark.parametrize("key", SYNTHETIC_CASES)
def test_all_synthetic_cases_have_distinct_lines(key):
    assert len(SYNTHETIC_CASES) == 13
    case = CASES[key]
    view = analyze_payload(case)["source_view"]
    assert view["mode"] == "synthesized_solidity"
    check_line_mapping(case, view)
    block, = view["blocks"]
    assert 8 <= len(block["lines"]) <= 20
    code = "\n".join(line["code"] for line in block["lines"])
    assert "function checkPath(" in code
    assert all(f"address {name}" in code for name in case["users"])
    assert len({s["start_line"] for s in view["fact_summaries"]}) == len(case["facts"])


@pytest.mark.parametrize("key", ["quixotic_erc20_demo", "anyswap_permit_demo", "erc20_transfer_from_demo"])
def test_templates_have_real_source(key):
    check_real(TEMPLATES[key], analyze_payload(TEMPLATES[key])["source_view"])


def test_template_facts_point_at_calls():
    quixotic = analyze_payload(TEMPLATES["quixotic_erc20_demo"])["source_view"]
    assert any("allowance(buyer, address(this))" in line["code"] and
               any(h["kind"] == "allowance_spend" for h in line["highlights"])
               for b in quixotic["blocks"] for line in b["lines"])
    anyswap = analyze_payload(TEMPLATES["anyswap_permit_demo"])["source_view"]
    permit, debit = anyswap["fact_summaries"]
    assert permit["start_line"] == 496 and debit["start_line"] == 497
    assert permit["rejection_codes"] == ["HARD_RED_LINE_EXTERNAL_PERMIT"]


def test_disable_deposit_recomputes_preserving_source_and_indices():
    case = deepcopy(CASES["quixotic_fill_sell_order_eth_normal"])
    before = analyze_payload(case)
    payload = {**case, "disabled_fact_indices": [0]}
    original = deepcopy(payload)
    after = analyze_payload(payload)
    assert payload == original
    assert (before["report"]["verdict"], after["report"]["verdict"]) == ("SAFE", "SUSPICIOUS")
    assert "deposit" not in {edge["edge_id"] for edge in after["graph"]["money_edges"]}
    summary = after["source_view"]["fact_summaries"][0]
    assert summary["edge_id"] == "deposit" and not summary["enabled"] and summary["status"] == "DISABLED"
    assert summary["label"] == before["source_view"]["fact_summaries"][0]["label"]
    assert summary["start_line"] == 1622 and summary["end_line"] == 1626
    check_line_mapping(case, after["source_view"])


def test_overlapping_highlights_and_non_q1_context():
    view = analyze_payload(CASES["vader_unlock_units_self_funded"])["source_view"]
    hits = next(line["highlights"] for b in view["blocks"] for line in b["lines"] if line["line_no"] == 752)
    assert [(h["edge_id"], h["status"]) for h in hits] == [("units_out", "COVERED_REACH"), ("units_in", "CONTEXT")]


@pytest.mark.parametrize(("key", "category", "status", "code"), [
    ("ce_contract_spender", "rejected", "REJECTED", "HARD_RED_LINE_CONTRACT_SPENDER"),
    ("ce_unenforced_nft_approval", "rejected", "REJECTED", "UNENFORCED_CHECK"),
    ("ce_signature_zero_signers_bypass", "rejected", "REJECTED", "SIGNATURE_BYPASSABLE_ZERO_SIGNERS"),
    ("ce_commitment_recipient_differs", "rejected", "REJECTED", "COMMITMENT_TERMS_MISMATCH"),
    ("ce_commitment_recipient_equal", "commitment", "COVERED_SHIELD", None),
    ("ce_a2_named_caller_valid", "signature", "COVERED_SHIELD", None),
    ("ce_burn_with_allowance", "auth", "COVERED_REACH", None),
])
def test_evidence_and_shields_match_graph(key, category, status, code):
    result = analyze_payload(CASES[key])
    auth, money = result["source_view"]["fact_summaries"]
    assert (auth["category"], auth["status"]) == (category, status)
    assert auth["rejection_codes"] == ([code] if code else [])
    ids = [s["shield_id"] for s in result["graph"]["edge_shields"]]
    assert ids == auth["shield_ids"] == money["shield_ids"]
    assert bool(ids) == (status == "COVERED_SHIELD")


def test_duplicate_parties_and_source_refs_do_not_confuse_evidence():
    case = deepcopy(CASES["ce_a2_named_caller_valid"])
    sig, debit = case["facts"]
    allowance = dict(kind="allowance_spend", owner="b", spender="U")
    case["facts"] = [sig, {**sig, "enforced": False}, debit, allowance, {**allowance, "consumed": False},
                     {**allowance, "enforced": False}]
    summaries = analyze_payload(case)["source_view"]["fact_summaries"]
    assert [s["status"] for s in summaries] == ["COVERED_SHIELD", "REJECTED", "COVERED_SHIELD",
                                                 "COVERED_REACH", "REJECTED", "REJECTED"]
    assert [s["rejection_codes"] for s in summaries[-2:]] == [["ALLOWANCE_NOT_CONSUMED"], ["UNENFORCED_CHECK"]]


@pytest.mark.parametrize("indices", [-1, [-1], [1], [True], [0.0], "0", None])
def test_invalid_disabled_indices(indices):
    with pytest.raises(ValueError, match="disabled_fact_indices"):
        analyze_payload({"facts": [{"kind": "burn", "account": "U"}], "disabled_fact_indices": indices})


def test_generated_ids_and_infeasible_status_follow_filtered_graph():
    case = {"facts": [{"kind": "burn", "account": "b"},
                      {"kind": "burn", "account": "b", "amount": "0"},
                      {"kind": "burn", "account": "b", "guard": [{"op": "neq", "lhs": "b", "rhs": "b"}]}],
            "disabled_fact_indices": [0]}
    result = analyze_payload(case)
    disabled, zero, infeasible = result["source_view"]["fact_summaries"]
    assert disabled["edge_id"] is None and disabled["status"] == "DISABLED"
    assert zero["edge_id"] == "m1" and zero["rejection_codes"] == ["ZERO_AMOUNT_IGNORED"]
    assert infeasible["edge_id"] == "m2" and infeasible["status"] == "EDGE_INFEASIBLE"


def source_in(root, refs, context=()):
    case = {"case_id": "custom", "facts": [dict(kind="burn", account="U", source_ref=ref) for ref in refs],
            "source_refs": list(context)}
    result = run_case_dict(case)
    return build_source_view(case, result.graph, result.report, repo_root=root)


def test_traversal_symlinks_and_non_source_files_never_read(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "private.sol"
    outside.write_text("PRIVATE")
    (root / "link.sol").symlink_to(outside)
    (root / "secret.txt").write_text("PRIVATE")
    (root / "disguised.sol").symlink_to(root / "secret.txt")
    refs = ["../../../etc/passwd:1-2", "../private.sol:1", "link.sol:1", f"{outside}:1",
            "secret.txt:1", "disguised.sol:1"]
    def forbidden(*args, **kwargs):
        pytest.fail("An untrusted source path was opened")
    monkeypatch.setattr(Path, "read_text", forbidden)
    view = source_in(root, refs)
    assert view["mode"] == "synthesized_solidity"
    assert "PRIVATE" not in json.dumps(view)


def test_ranges_merge_clip_and_subtract_context(tmp_path):
    (tmp_path / "A.sol").write_text("\n".join(f"// line {i}" for i in range(1, 91)))
    view = source_in(tmp_path, ["A.sol:1", "A.sol:10-10", "A.sol:50-89"], ["A.sol:6-53", "A.sol:88-90"])
    assert [(b["range_label"], b["is_primary"]) for b in view["blocks"]] == [
        ("L1–L12", True), ("L48–L90", True), ("L13–L47", False)]
    assert view["has_extra_context"]


def test_unlocated_fact_in_real_case_gets_labeled_synthetic_block(tmp_path):
    (tmp_path / "A.sol").write_text("function burn() external {}")
    view = source_in(tmp_path, ["A.sol:1", "A.sol:0", "A.sol:2"])
    assert view["mode"] == "real_source"
    assert [b["file"] for b in view["blocks"]] == ["A.sol", "SynthesizedPath.sol"]
    assert [s["block_id"] for s in view["fact_summaries"]] == ["b1", "b2", "b2"]


def test_no_fact_source_ref_is_synthetic_even_with_context(tmp_path):
    (tmp_path / "A.sol").write_text("// valid")
    assert source_in(tmp_path, [], ["A.sol:1"])["mode"] == "synthesized_solidity"


def test_analyze_http_response_without_listener():
    # Exercise request decoding, handler dispatch and actual wire serialization.
    payload = {**CASES["quixotic_fill_sell_order_eth_normal"], "disabled_fact_indices": [0]}
    body = json.dumps(payload).encode()
    handler = object.__new__(_Handler)
    handler.rfile = BytesIO(b"POST /api/analyze HTTP/1.0\r\nContent-Length: " +
                            str(len(body)).encode() + b"\r\n\r\n" + body)
    handler.wfile = BytesIO()
    handler.client_address = ("127.0.0.1", 0)
    handler.handle_one_request()
    head, raw = handler.wfile.getvalue().split(b"\r\n\r\n", 1)
    assert b"200 OK" in head
    result = json.loads(raw)
    assert result["report"]["verdict"] == "SUSPICIOUS"
    assert result["source_view"]["fact_summaries"][0]["status"] == "DISABLED"



BLIND = {case["case_id"]: case for case in json.loads(
    (DEFAULT_SUITE.parents[2] / "373-q1-blind-astra-eval/results/blind_suite.json").read_text()
)["cases"]}


@pytest.mark.parametrize(("key", "entry", "bounds", "children"), [
    ("C01", "assertGovernanceApproved", (1855, 1876), []),
    ("C05", "burn", (961, 965), [("_transferFrom", 672, 699)]),
    ("C08", "releaseCoin", (210, 215), []),
    ("C10", "transfer", (396, 400), [("_transfer", 458, 466), ("_update", 923, 952),
                                     ("transform", 955, 961), ("_erc721ToErc20", 1070, 1079)]),
    ("C15", "fillSellOrder", (1610, 1659), [("_checkValidERC20Payment", 1962, 1977),
                                             ("_validateSellerSignature", 1982, 2005),
                                             ("_fillSellOrder", 1893, 1919),
                                             ("_transferNFT", 2124, 2147),
                                             ("_sendERC20PaymentsWithRoyalties", 1937, 1958)]),
    ("C16", "mergeTranches", (389, 402), [("_baseLoanChecks", 645, 652),
                                           ("_mergeTranches", 1088, 1154)]),
    ("C38", "transferFrom", (158, 163), [("_spendAllowance", 324, 332), ("_transfer", 222, 240)]),
    ("C39", "burnFrom", (42, 47), [("_burn", 260, 271)]),
    ("C43", "deposit", (153, 160), [("_mint", 251, 264)]),
    ("C44", "withdraw", (177, 184), [("_spendAllowance", 324, 332)]),
    ("C45", "withdraw", (38, 43), []),
    ("C46", "fillOrderRFQTo", (3654, 3669), [("hash", 3258, 3272), ("_invalidateOrder", 3737, 3744),
                                              ("_fillOrderRFQTo", 3671, 3735)]),
    ("C30", "addLiquidityFor", (154, 156), [("transferFromERC20", 63, 70)]),
])
def test_complete_registered_definitions(key, entry, bounds, children):
    view = analyze_payload(BLIND[key])["source_view"]["views_v2"]
    assert view["available_modes"] == ["formal", "functions"]
    assert view["formal"]["has_real_source"]
    functions = view["functions"]
    first, *helpers = functions["nodes"]
    assert (first["name"], first["start_line"], first["end_line"]) == (entry, *bounds)
    assert first["fn_id"] == functions["entry_id"]
    assert first["dispatch_kind"] == "entry"
    selected = {(n["name"], n["start_line"], n["end_line"]) for n in helpers
                if n["expanded_by_default"]}
    assert set(children) <= selected
    assert len({n["fn_id"] for n in functions["nodes"]}) == functions["stats"]["total_functions"]
    for n in functions["nodes"]:
        start, end = n["start_line"], n["end_line"]
        assert [row["line_no"] for row in n["lines"]] == list(range(start, end + 1))
        assert n["lines"][-1]["code"].rstrip().endswith("}")
        if n["expanded_by_default"]:
            assert n["reasons"]
    if key in {"C30", "C39", "C43", "C44"}:
        name = children[0][0]
        helper, = [n for n in helpers if n["name"] == name]
        assert helper["file"] != first["file"]
        assert helper["dispatch_kind"] == ("library" if key == "C30" else "internal")


@pytest.mark.parametrize(("key", "expanded", "folded"), [
    ("C05", {"ShadowFi.burn", "ShadowFi._transferFrom"},
     {"SafeMath.mul", "SafeMath.sub", "SafeMath.add", "ShadowFi.swapBack"}),
    ("C15", {"ExchangeV4.fillSellOrder", "Pausable.whenNotPaused", "ReentrancyGuard.nonReentrant",
             "ExchangeV4._checkValidERC20Payment", "ExchangeV4._validateSellerSignature",
             "ECDSA.toTypedDataHash", "ECDSA.recover", "ExchangeV4._fillSellOrder",
             "ExchangeV4._transferNFT", "ExchangeV4._sendERC20PaymentsWithRoyalties"},
     {"ERC165Checker.supportsERC165", "ERC165Checker._supportsERC165Interface"}),
])
def test_default_expansion_of_helpers(key, expanded, folded):
    functions = analyze_payload(BLIND[key])["source_view"]["views_v2"]["functions"]
    states = {(f"{n['owner']}.{n['name']}", n["expanded_by_default"]) for n in functions["nodes"]}
    expected = {(name, True) for name in expanded} | {(name, False) for name in folded}
    assert {(name, state) for name, state in states if name in expanded or name in folded} == expected
    assert functions["stats"]["expanded_count"] <= 12


def test_formal_anchors_follow_calls_and_survive_edits():
    view = analyze_payload({**BLIND["C01"], "disabled_constraint_indices": [2]})["source_view"]["views_v2"]
    group, = view["formal"]["groups"]
    rows = {row["line_no"]: row for win in group["windows"] for row in win["lines"]}
    full = {row["line_no"]: row for row in view["functions"]["nodes"][0]["lines"]}
    for source in (rows, full):
        assert source[1861]["fact_indices"] == [0]
        assert source[1861]["constraint_indices"] == [0, 1]
        assert source[1862]["constraint_indices"] == [2]
        assert source[1865]["constraint_indices"] == [3, 4]
    guard = next(e for e in view["evidence"] if e["id"] == "constraint:2")
    assert (guard["role"], guard["status"], guard["enabled"]) == ("guard_check", "DISABLED", False)
    case = deepcopy(BLIND["C01"])
    case["path_constraints"][2]["name"] = "edited expression"
    case["path_constraints"].pop(0)
    formal = analyze_payload(case)["source_view"]["views_v2"]["formal"]
    assert formal["unlocated_evidence_ids"] == ["constraint:1"]
    assert formal["located_constraints_count"] == 3


def test_real_dispatch_and_statement_windows():
    def views(key):
        return analyze_payload(BLIND[key])["source_view"]["views_v2"]

    v = views("C10")
    nodes = v["functions"]["nodes"]
    derived, base = [n for n in nodes if n["name"] == "_update"]
    assert (derived["start_line"], base["start_line"]) == (923, 475)
    assert any(c["callee_id"] == base["fn_id"] and c["call_line"] == 930 for c in derived["calls"])
    leaf = next(g for g in v["formal"]["groups"] if g["fn_name"] == "_erc721ToErc20")
    mint = next(w for w in leaf["windows"] if w["start_line"] <= 1073 <= w["end_line"])
    assert 1076 <= mint["end_line"] <= 1079
    assert any(r["line_no"] == 1076 and ");" in r["code"] for r in mint["lines"])

    v = views("C15")
    nodes = v["functions"]["nodes"]
    modifiers = [n["name"] for n in nodes if n["dispatch_kind"] == "modifier" and n["expanded_by_default"]]
    assert modifiers == nodes[0]["modifiers_used"] == ["whenNotPaused", "nonReentrant"]
    payment = next(g for g in v["formal"]["groups"] if g["fn_name"] == "_sendERC20PaymentsWithRoyalties")
    assert max(w["end_line"] for w in payment["windows"]) <= 1958

    v = views("C16")
    assert v["formal"]["declared_facts_count"] == 0
    assert v["formal"]["located_constraints_count"] == 7
    assert "synthetic_fallback" not in v["formal"]

    v = views("C38")
    entry, *nodes = v["functions"]["nodes"]
    helpers = [n for n in nodes if n["name"] in {"_spendAllowance", "_transfer"}]
    assert [h["name"] for h in helpers] == ["_spendAllowance", "_transfer"]
    assert [(h["parent_calls"][0]["caller_fn_id"], h["parent_calls"][0]["call_line"])
            for h in helpers] == [(entry["fn_id"], 160), (entry["fn_id"], 161)]

    v = views("C46")
    digest = next(n for n in v["functions"]["nodes"] if n["name"] == "hash")
    assert digest["owner"] == "OrderRFQLib" and digest["dispatch_kind"] == "library"
    assert "pure" in digest["signature"] and any("orderHash" in why for why in digest["reasons"])


def test_external_target_keeps_instance_boundary():
    f = analyze_payload(BLIND["C03"])["source_view"]["views_v2"]["functions"]
    entry = f["nodes"][0]
    call, = entry["calls"]
    assert call["call_expr"].startswith("investmentManager.processDeposit(")
    assert call["dispatch_kind"] == "external_boundary" and call["callee_id"] is None
    assert any(b["caller_fn_id"] == entry["fn_id"] for b in f["external_boundaries"])
    target = next(n for n in f["nodes"] if n["fn_id"] in f["related_external_targets"])
    assert (target["owner"], target["name"], target["dispatch_kind"]) == (
        "InvestmentManager", "processDeposit", "external_target")
    assert any("实例绑定" in reason for reason in target["reasons"])
    assert {i for n in f["nodes"] for line in n["lines"] for i in line["fact_indices"]} == {0, 1, 2}


def fixture_views(root, **case):
    case = {"case_id": "fixture", "facts": [], **case}
    analysis = run_case_dict(case)
    return build_source_view(case, analysis.graph, analysis.report, repo_root=root)["views_v2"]


def test_lexical_boundaries_and_selective_recursion(tmp_path):
    (tmp_path / "Demo.sol").write_text("""contract Demo {
    function entry(
        uint x
    ) public {
        /* several lines with a fake function forged() {
        } } */
        string memory a = "brace } and escaped quote \\" {";
        string memory b = 'also {';
        spare(x);
        require(predicate(x));
        recur(x);
        assembly ("memory-safe") { function yul() { } yul() }
    }
    function spare(uint x) internal pure returns (uint) { return x+1; }
    function predicate(uint x) internal pure returns (bool) { return x>2; }
    function recur(uint x) internal { if (x>0) recur(x-1); }
    function noBody() external;
    function(uint) external variable;
}
""")
    view = fixture_views(tmp_path, source_refs=["Demo.sol:2"],
                         path_constraints=[dict(op="flag", name="guard", source_ref="Demo.sol:6")])
    nodes = {n["name"]: n for n in view["functions"]["nodes"]}
    assert set(nodes) == {"entry", "predicate", "spare", "recur"}
    assert nodes["predicate"]["expanded_by_default"]
    assert not nodes["spare"]["expanded_by_default"] and nodes["spare"]["collapsed_reason"]
    assert nodes["recur"]["calls"][0]["callee_id"] == nodes["recur"]["fn_id"]
    assert nodes["entry"]["end_line"] == 13
    assert [c["callee_name"] for c in nodes["entry"]["calls"]] == ["spare", "predicate", "recur"]
    rows = view["formal"]["groups"][0]["windows"][0]["lines"]
    assert next(r for r in rows if r["line_no"] == 6)["in_block_comment_start"]


def test_script_comments_are_literal_and_file_scoped(tmp_path):
    (tmp_path / "A.sol").write_text("function f() pure {\n  require(true);\n  uint a = 1;\n}\n")
    (tmp_path / "B.sol").write_text("function other() pure {}\n")
    (tmp_path / "anchors.py").write_text("""raise RuntimeError("never execute")
def build_case():
    b.require_flag("a")  # A.sol:2, 3
    b.require_flag("b")  # L2
    b.require_eq("x", "y")  # A.sol:2–3
    b.require_flag("c")  # 第 3 行
    b.require_flag("d")  # invalid 2 ether
""")
    case = dict(source_refs=["A.sol:1"], extracted_script="anchors.py", path_constraints=[
        dict(op="flag",name="a"), dict(op="flag",name="b"), dict(op="eq",lhs="x",rhs="y"),
        dict(op="flag",name="c"), dict(op="flag",name="d")])
    one = fixture_views(tmp_path, **case)
    assert [e["role"] for e in one["evidence"]] == [
        "guard_check", "guard_check", "guard_check", "input_or_context", "unlocated"]
    multi = fixture_views(tmp_path, **case, source_files=["A.sol","B.sol"])
    assert multi["formal"]["unlocated_evidence_ids"] == ["constraint:1", "constraint:3", "constraint:4"]
    assert [(l["start_line"],l["end_line"]) for l in multi["evidence"][2]["locations"]] == [(2,3)]


def test_scope_aliases_multiple_bases_overloads_and_shared_lines(tmp_path):
    (tmp_path / "Lib.sol").write_text("""library Real {
    function check(uint x) internal pure returns (bool) { return x>0; }
}""")
    (tmp_path / "Case.sol").write_text("""import {Real as Alias} from "./Lib.sol";
contract A { function ping() internal virtual {} }
contract B is A { function ping() internal virtual override { super.ping(); } }
contract C is A { function ping() internal virtual override { super.ping(); } }
abstract contract Case is B, C {
    using Alias for uint;
    event Logged(uint n);
    modifier guarded { require(msg.sender != address(0)); _; }
    function entry(uint n) public guarded {
        require(n.check());
        overloaded(n);
        overloaded(unknown());
        super.ping();
        emit Logged(n);
    } function neighbor() external {}
    function overloaded(address a) internal {} function overloaded(uint n) internal {}
    function unknown() internal pure returns (uint) { return 1; }
    function() external callback;
    constructor() {}
    receive() external payable {}
    fallback() external {}
}
""")
    case = dict(source_refs=["Case.sol:9"], source_files=["Lib.sol"])
    f = fixture_views(tmp_path, **case)["functions"]
    nodes = {n["fn_id"]: n for n in f["nodes"]}
    entry = nodes[f["entry_id"]]
    calls = entry["calls"]
    assert entry["lines"][-1]["code"].strip() == "}"
    assert nodes[calls[1]["callee_id"]]["owner"] == "Real"
    assert nodes[calls[2]["callee_id"]]["signature"] == "function overloaded(uint n) internal"
    assert calls[3]["dispatch_kind"] == "unresolved" and "重载" in calls[3]["reason"]
    chain = [next(n for n in nodes.values() if n["owner"] == "C")]
    while chain[-1]["calls"]:
        chain.append(nodes[chain[-1]["calls"][0]["callee_id"]])
    assert [n["owner"] for n in chain] == ["C", "B", "A"]
    for name, n in (("neighbor",15),("constructor",19),("receive",20),("fallback",21)):
        view = fixture_views(tmp_path, entry=f"Case.{name}()", source_refs=[f"Case.sol:{n}"])
        assert view["functions"]["nodes"][0]["name"] == name
    assert not fixture_views(tmp_path, source_refs=["Case.sol:18"])["functions"]["has_real_entry"]


def test_registry_fingerprint_and_source_cache_follow_content(tmp_path):
    from hashlib import sha256

    source = tmp_path / "Repo.sol"
    source.write_text("contract A { function f() public { require(true); } }\n")
    scripts = tmp_path / "exp" / "extracted"
    scripts.mkdir(parents=True)
    script = scripts / "case.py"
    script.write_text('def build_case():\n    b.require_flag("yes")  # Repo.sol:1\n')
    case = dict(case_id="case", source_refs=["Repo.sol:1"], entry="A.f()",
                extracted_script="exp/extracted/case.py", path_constraints=[dict(op="flag",name="yes")])
    row = dict(case_id="case", extracted_py=case["extracted_script"], source_files=["Repo.sol"],
               source_sha256={"Repo.sol": sha256(source.read_bytes()).hexdigest()})
    (scripts.parent / "benchmark_registry.json").write_text(json.dumps({"cases": [row]}))
    assert fixture_views(tmp_path, **case)["formal"]["located_constraints_count"] == 1
    source.write_text("contract A { function edited() public {} }\n")
    view = fixture_views(tmp_path, **case)
    assert not view["functions"]["has_real_entry"]
    assert view["formal"]["unlocated_evidence_ids"] == ["constraint:0"]
    custom = fixture_views(tmp_path, source_refs=["Repo.sol:1"])
    assert custom["functions"]["nodes"][0]["name"] == "edited"


def test_missing_super_and_mismatched_extension_remain_unresolved(tmp_path):
    (tmp_path / "A.sol").write_text("""library Math {
    function checked(uint x) internal pure returns (bool) { return x > 0; }
}
contract Known { function foo() internal virtual {} }
contract Example is Known, Missing {
    using Math for uint;
    function f(bytes32 tag) public {
        super.foo();
        tag.checked();
    }
}""")
    view = fixture_views(tmp_path, source_refs=["A.sol:7"])["functions"]
    assert [c["dispatch_kind"] for c in view["nodes"][0]["calls"]] == ["unresolved","unresolved"]
    assert len(view["unresolved_calls"]) == 2
    assert len(view["nodes"]) == 1


def test_disjoint_evidence_windows_and_empty_fallback(tmp_path):
    (tmp_path / "A.sol").write_text("function f() pure {\n" + "  uint x;\n" * 15 + "}\n")
    v = fixture_views(tmp_path, source_refs=["A.sol:1"], path_constraints=[
        dict(op="flag",name="first",source_ref="A.sol:3"),
        dict(op="flag",name="last",source_ref="A.sol:15")])
    assert [(w["start_line"],w["end_line"]) for w in v["formal"]["groups"][0]["windows"]] == [
        (1,5),(13,17)]
    empty = fixture_views(tmp_path)
    assert empty["formal"]["synthetic_fallback"][0]["file"] == "SynthesizedPath.sol"
    assert not empty["functions"]["has_real_entry"]
    assert empty["functions"]["entry_unresolved_reason"]
