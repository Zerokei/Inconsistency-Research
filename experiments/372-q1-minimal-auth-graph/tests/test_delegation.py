"""Operation-scoped use receipts, legacy diagnostics and caller code domains."""

from copy import deepcopy
from dataclasses import replace

import pytest

from q1_graph import Q1GraphBuilder, build_from_case_dict, run_case_dict


from q1_graph.loader import case_fingerprint


def confirmed(case):
    return {case_fingerprint(case): list(case["use_proofs"])}


def reviewed(case):
    return run_case_dict(case, verified_uses=confirmed(case))


def example(form="allowance", *, maximum=False, direct=False):
    scope = {"allowance": "ERC20(Unit)", "manager": "LEDGER(Unit, Principal)",
             "item": "NFT(Unit, Item)", "collection": "NFT_ALL(Unit)"}[form]
    asset = scope
    is_item = form in ("item", "collection")
    if is_item:
        asset = "NFT(Unit, Item)" if direct else "LEDGER(Unit, Item_Owed)"
    op, check, debit, writer = (f"Unit.sol:{i}" for i in (1, 2, 3, 4))
    test = {"allowance": "eq_uint256_max" if maximum else "ge_amount", "manager": "is_true",
            "item": "approved_equals_actor", "collection": "operator_is_true"}[form]
    write = {"allowance": "set_quantity", "manager": "set_boolean", "item": "set_item_operator",
             "collection": "set_collection_operator"}[form]
    keys = dict(cell="Unit.grant", owner="Holder", grantee="U", version="BeforeDebit")
    proof = {"grant": dict(keys, form=form, write=write, issuer="Holder", scope=scope, source_ref=writer),
             "check": dict(keys, test=test, flag="Gate", operation_ref=op, source_ref=check),
             "use": dict(target="entry.debit", asset=asset, version=keys["version"], operation_ref=op, source_ref=debit)}
    flag = {"op": "flag", "name": "Gate"}
    fact = dict(kind="delegation", edge_id="allow", owner="Holder", grantee="U", scope=scope,
                use_proof="receipt", guard=[flag], source_ref=check)
    if test == "ge_amount":
        proof["consume"] = dict(keys, update="subtract", amount="Quantity", source_ref="Unit.sol:5")
        fact["amount"] = "Quantity"
    if is_item:
        proof["item"] = dict(item="Item", field="token" if direct else "Owed", holder="Holder",
                             operation_ref=op, source_ref="Unit.sol:6")
    effect = dict(kind="balance_deduct", account="Holder", asset=asset, amount="Quantity")
    if form == "allowance":
        effect = dict(kind="transfer_from", src="Holder", dst="Payee", asset=asset, amount="Quantity")
    if direct:
        effect = dict(kind="nft_transfer_from", src="Holder", dst="Payee", collection="Unit", token_id="Item")
    effect.update(edge_id="debit", source_ref=debit)
    return {"case_id": "path", "caller_code_domain": "either", "caller": "U", "users": ["Holder", "Payee"],
            "contracts": ["Unit"], "extraction_status": "completed", "use_proofs": {"receipt": proof},
            "facts": [fact, effect], "path_constraints": [flag],
            "execution_context": {"frames": [dict(id="entry", kind="ENTRY", target="Unit", source_ref=op)],
                                  "deployment": {}, "origins": {
                                      "facts": [dict(frame="entry", source_ref=check, target="entry.debit"),
                                                dict(frame="entry", source_ref=debit)],
                                      "constraints": [dict(frame="entry", source_ref=check)]}}}


@pytest.mark.parametrize("form,maximum,direct,mode", [
    ("allowance", False, False, "finite"), ("allowance", True, False, "standing"),
    ("manager", False, False, "standing"), ("item", False, False, "standing"),
    ("collection", False, False, "standing"), ("item", False, True, "standing"),
    ("collection", False, True, "standing")])
def test_modes(form, maximum, direct, mode):
    result = reviewed(example(form, maximum=maximum, direct=direct))
    auth = result.graph.auth_edges["entry.allow"]
    assert auth.meta == dict(scope=example(form)["facts"][0]["scope"], use_proof="receipt",
                             target="entry.debit", mode=mode)
    assert result.report.verdict == "SAFE"
    assert any(p.auth_chain == ("entry.allow",) for p in result.report.checked_edges[0].coverage_proof)


@pytest.mark.parametrize("mutation,code", [
    ("foreign", "HARD_RED_LINE_CONTRACT_SPENDER"), ("nongate", "UNENFORCED_CHECK"),
    ("unspent", "ALLOWANCE_NOT_CONSUMED"), ("foreign_spend", "ALLOWANCE_NOT_CONSUMED"),
    ("missing", "DELEGATION_PROOF_INVALID"), ("invented", "DELEGATION_PROOF_INVALID"),
    ("stale", "DELEGATION_PROOF_INVALID"), ("amount", "ALLOWANCE_NOT_CONSUMED"),
    ("target", "DELEGATION_PROOF_INVALID"), ("source", "DELEGATION_PROOF_INVALID"),
    ("issuer", "DELEGATION_PROOF_INVALID"), ("scope", "DELEGATION_PROOF_INVALID"),
    ("cast", "DELEGATION_PROOF_INVALID"), ("fake_max", "UNENFORCED_CHECK"),
    ("operation", "DELEGATION_PROOF_INVALID"), ("other_item", "DELEGATION_PROOF_INVALID"),
    ("other_nft", "DELEGATION_PROOF_INVALID"), ("other_holder", "DELEGATION_PROOF_INVALID")])
def test_rejects(mutation, code):
    case = example("item" if mutation in ("operation", "other_item", "other_nft", "other_holder") else "allowance")
    fact = case["facts"][0]
    proof = case["use_proofs"]["receipt"]
    if mutation == "foreign":
        fact.update(grantee="Unit", guard=[])
        proof.pop("consume")
    elif mutation == "nongate":
        fact["guard"] = []
        proof.pop("consume")
    elif mutation == "unspent":
        del proof["consume"]
    elif mutation == "foreign_spend":
        proof["consume"]["owner"] = "Other"
    elif mutation == "missing":
        case["use_proofs"] = {}
    elif mutation == "invented":
        case["use_proofs"]["receipt"] = {"mode": "standing"}
    elif mutation == "stale":
        proof["use"]["version"] = "After"
    elif mutation == "amount":
        proof["consume"]["amount"] = "Other"
    elif mutation == "target":
        proof["use"]["target"] = "entry.other"
    elif mutation == "source":
        proof["use"]["source_ref"] = "Other.sol:9"
    elif mutation == "issuer":
        proof["grant"]["issuer"] = "Other"
    elif mutation == "scope":
        proof["check"]["cell"] = "Other.grant"
    elif mutation == "cast":
        proof["grant"]["form"] = "manager"
        proof["check"]["test"] = "is_true"
        del proof["consume"]
    elif mutation == "fake_max":
        proof["check"]["test"] = "no_subtraction"
    elif mutation == "other_item":
        proof["item"]["item"] = "Other"
    elif mutation == "other_nft":
        fact["scope"] = proof["grant"]["scope"] = "NFT(Unit, Other)"
    elif mutation == "other_holder":
        proof["item"]["holder"] = "Other"
    else:
        for name in ("item", "check", "use"):
            proof[name]["operation_ref"] = "Other.sol:1"
    result = reviewed(case)
    assert result.report.verdict == "SUSPICIOUS"
    assert not result.graph.auth_edges
    assert [r.code.value for r in result.graph.rejected_evidence] == [code]


def test_target_is_unique_and_gate_is_universal():
    c = example("manager")
    c["facts"].append(dict(c["facts"][1], edge_id="second"))
    c["execution_context"]["origins"]["facts"].append(c["execution_context"]["origins"]["facts"][1].copy())
    assert [e.status for e in reviewed(c).report.checked_edges] == ["COVERED_REACH", "SUSPICIOUS"]
    c["path_constraints"] = []
    c["execution_context"]["origins"]["constraints"] = []
    assert reviewed(c).report.checked_edges[0].status == "SUSPICIOUS"


def test_single_approval_expires_on_transfer_and_cannot_authorize_next_use():
    c = example("item")
    c["facts"].insert(0, dict(kind="nft_transfer_from", edge_id="prior", src="Holder",
                              dst="Payee", collection="Unit", token_id="Item"))
    c["execution_context"]["origins"]["facts"].insert(0, dict(frame="entry", source_ref="Unit.sol:2"))
    assert not reviewed(c).graph.auth_edges


def test_prior_subtraction_version_cannot_cover_second_debit():
    c = example()
    d, e = deepcopy(c["facts"])
    d.update(edge_id="secondUse", use_proof="next")
    e["edge_id"] = "nextDebit"
    c["facts"] += [d, e]
    a, b = deepcopy(c["execution_context"]["origins"]["facts"])
    a["target"] = "entry.nextDebit"
    c["execution_context"]["origins"]["facts"] += [a, b]
    p = deepcopy(c["use_proofs"]["receipt"])
    p["use"]["target"] = "entry.nextDebit"
    c["use_proofs"]["next"] = p
    with pytest.raises(ValueError, match="subtraction version"):
        build_from_case_dict(c, verified_uses=confirmed(c)).build()


def test_wildcard_and_forged_graph_record():
    c = example("collection")
    c["facts"][0]["scope"] = "*"
    with pytest.raises(ValueError):
        build_from_case_dict(c, verified_uses=confirmed(c)).build()
    case = example()
    graph = build_from_case_dict(case, verified_uses=confirmed(case)).build()
    auth = graph.auth_edges["entry.allow"]
    graph.auth_edges["entry.allow"] = replace(auth, asset="*")
    assert graph.validate()


def test_caller_is_a_role_and_equality_does_not_grant():
    b = Q1GraphBuilder(contracts=["Entry", "Callback"], users=["Holder"])
    b.require_eq("U", "Alias").require_eq("Alias", "Callback")
    b.add_transfer_from("Holder", "U", asset="ERC20(Entry)")
    b.add_allowance_spend("Holder", "Callback", asset="ERC20(Entry)")
    g, r = b.analyze()
    assert r.verdict == "SUSPICIOUS" and not g.auth_edges
    assert g.rejected_evidence[0].code.value == "HARD_RED_LINE_CONTRACT_SPENDER"
    b.require_eq("Alias", "Holder")
    assert b.analyze()[1].verdict == "PATH_INFEASIBLE"
    b = Q1GraphBuilder(contracts=["S", "Callback"], caller_code_domain="no_code")
    assert b.require_eq("U", "Callback").analyze()[1].verdict == "PATH_INFEASIBLE"


def test_well_formed_self_endorsement_and_relabelled_maximum_are_rejected():
    c = example()
    index = confirmed(c)
    assert run_case_dict(c, verified_uses=index).report.verdict == "SAFE"
    c["verified_use_ids"] = ["receipt"]
    assert run_case_dict(c).report.verdict == "SUSPICIOUS"
    del c["verified_use_ids"]
    c["use_proofs"]["receipt"]["check"]["test"] = "eq_uint256_max"
    del c["use_proofs"]["receipt"]["consume"]
    result = run_case_dict(c, verified_uses=index)
    assert result.report.verdict == "SUSPICIOUS" and not result.graph.auth_edges


def test_suite_and_case_read_only_consume_an_independent_index(tmp_path, capsys):
    import json
    from q1_graph.cli import main
    c = example("manager")
    model, index = tmp_path / "path.json", tmp_path / "uses.json"
    model.write_text(json.dumps({"cases": [c]}))
    index.write_text(json.dumps(confirmed(c)))
    assert main(["suite", str(model), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["cases"][0]["report"]["verdict"] == "SUSPICIOUS"
    assert main(["suite", str(model), "--json", "--verified-uses", str(index)]) == 0
    suite = json.loads(capsys.readouterr().out)["cases"][0]
    assert main(["case", str(model), "--case-id", "path", "--json", "--verified-uses", str(index)]) == 0
    assert json.loads(capsys.readouterr().out) == suite and suite["report"]["verdict"] == "SAFE"
