from __future__ import annotations

import json
from pathlib import Path


EXP = Path(__file__).resolve().parents[1]


def load(case_id: str) -> dict:
    return json.loads((EXP / f"results/ir-v2/{case_id}.json").read_text(encoding="utf-8"))


def frame(ir: dict, name: str) -> dict:
    matches = [item for item in ir["frames"] if item["name"] == name]
    assert len(matches) == 1, (name, len(matches))
    return matches[0]


def records(value: dict, kind: str) -> list[dict]:
    return [item for item in value["records"] if item["kind"] == kind]


def test_curves_distinguishes_nonblocking_and_reverting_modifiers() -> None:
    ir = load("curves-h5")
    for name in ("Security.onlyOwner()", "Security.onlyManager()"):
        modifier = frame(ir, name)
        checks = records(modifier, "CHECK")
        assert len(checks) == 1
        assert checks[0]["guard_kind"] == "standalone_predicate"
        assert checks[0]["enforcement"] == "none"
        assert checks[0]["result_consumed"] is False
        assert (checks[0]["on_true"], checks[0]["on_false"]) == ("continue", "continue")
        assert modifier["continuation_semantics"]["body_gate"] == "unconditional"

    legal = frame(ir, "Curves.onlyTokenSubject(address)")
    check = records(legal, "CHECK")[0]
    assert check["enforcement"] == "reverting_guard"
    assert check["result_consumed"] is True
    assert (check["on_true"], check["on_false"]) == ("revert", "continue")
    assert {"curvesTokenSubject", "msg.sender"} <= set(check["principal_refs"])
    assert legal["continuation_semantics"]["body_gate"] == "conditional"


def test_lybra_preserves_discarded_cross_contract_boolean_result() -> None:
    ir = load("lybra-h3")
    for name, target in (
        ("Configurator.onlyRole(bytes32)", "IGovernanceTimelock.checkOnlyRole(bytes32,address)"),
        ("Configurator.checkRole(bytes32)", "IGovernanceTimelock.checkRole(bytes32,address)"),
    ):
        modifier = frame(ir, name)
        call = next(item for item in records(modifier, "CALL") if item["target"] == target)
        assert call["result_use"] == "discarded_if_any"
        assert call["return_type_candidates"] == ["bool"]
        assert call["static_target_candidates"]
        assert modifier["continuation_semantics"] == {
            "body_gate": "unconditional",
            "discarded_boolean_authorization_candidate_count": 1,
            "effective_check_count": 0,
        }


def test_ethena_keeps_checked_and_affected_principals_distinct() -> None:
    ir = load("ethena-m1")
    withdrawal = frame(ir, "StakedUSDe._withdraw(address,address,address,uint256,uint256)")
    assert [item["name"] for item in withdrawal["principal_parameters"]] == ["caller", "receiver", "_owner"]
    guard = next(item for item in records(withdrawal, "CHECK") if "FULL_RESTRICTED_STAKER_ROLE" in item["condition"])
    assert guard["enforcement"] == "reverting_guard"
    assert set(guard["principal_refs"]) == {"caller", "receiver"}
    downstream = next(item for item in records(withdrawal, "CALL") if item["target"] == "ERC4626._withdraw(address,address,address,uint256,uint256)")
    assert downstream["bindings"][2] == {"position": 2, "actual": "_owner", "formal": "owner"}
    assert {"caller", "receiver", "_owner"} <= set(downstream["principal_refs"])


def test_vader_keeps_three_liquidity_routes_and_post_steps() -> None:
    ir = load("vader-m1")
    wrapped = frame(ir, "Pools.removeLiquidity(address,address,uint256)")
    direct = frame(ir, "Pools.removeLiquidityDirectly(address,address,uint256)")
    router = frame(ir, "Router.removeLiquidity(address,address,uint256)")
    assert wrapped["external_entry"] and direct["external_entry"] and router["external_entry"]
    assert not wrapped["modifier_applications"]

    wrapped_call = next(item for item in records(wrapped, "CALL") if item["target"] == "Pools._removeLiquidity(address,address,uint256,address)")
    direct_call = next(item for item in records(direct, "CALL") if item["target"] == "Pools._removeLiquidity(address,address,uint256,address)")
    assert wrapped_call["bindings"][3]["actual"] == "tx.origin"
    assert direct_call["bindings"][3]["actual"] == "msg.sender"

    targets = {item["target"] for item in records(router, "CALL")}
    assert {
        "iPOOLS.removeLiquidity(address,address,uint256)",
        "Router.getILProtection(address,address,address,uint256)",
        "Router.removeDepositData(address,address,uint256,uint256)",
        "iERC20.transfer(address,uint256)",
    } <= targets


def test_rendered_inputs_are_identity_neutral() -> None:
    selection = json.loads((EXP / "config/selection-v2.json").read_text(encoding="utf-8"))
    forbidden = {item["case_id"] for item in selection["development"]}
    forbidden |= {item["finding_id"] for item in selection["development"]}
    for path in sorted((EXP / "inputs/ir-v2").glob("dev-*.txt")):
        text = path.read_text(encoding="utf-8")
        assert "MATERIAL authorization-program-ir-v2" in text
        assert not any(value in text for value in forbidden if len(value) > 3)
