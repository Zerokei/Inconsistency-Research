from __future__ import annotations

import json
from pathlib import Path

import pytest


EXP = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def ir_a() -> dict:
    return json.loads((EXP / "results/ir-v1/project-a.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def ir_b() -> dict:
    return json.loads((EXP / "results/ir-v1/project-b.json").read_text(encoding="utf-8"))


def frames(ir: dict, name: str) -> list[dict]:
    return [item for item in ir["frames"] if item["name"] == name]


def frame(ir: dict, name: str) -> dict:
    matches = frames(ir, name)
    assert len(matches) == 1, (name, len(matches))
    return matches[0]


def rows(value: dict, kind: str) -> list[dict]:
    return [item for item in value["records"] if item["kind"] == kind]


def test_curves_write_and_consumer_chain(ir_a: dict) -> None:
    setter = frame(ir_a, "FeeSplitter.setCurves(Curves)")
    assert (setter["visibility"], setter["external_entry"], setter["modifiers"]) == ("public", True, [])
    assert any(
        item["target"] == "curves"
        and "curves_" in item["value_sources"]
        and item["source_ref"] == "S1:L1308"
        for item in rows(setter, "WRITE")
    )

    balance = frame(ir_a, "FeeSplitter.balanceOf(address,address)")
    assert any(
        item["destination"] == "curves"
        and item["target"] == "curvesTokenBalance(address,address)"
        and [binding["actual"] for binding in item["bindings"]] == ["token", "account"]
        and item["callee_visible_caller"] == "address(FeeSplitter)"
        for item in rows(balance, "CALL")
    )

    supply = frame(ir_a, "FeeSplitter.totalSupply(address)")
    supply_calls = rows(supply, "CALL")
    assert {item["target"] for item in supply_calls} >= {
        "curvesTokenSupply(address)",
        "curvesTokenBalance(address,address)",
    }
    assert any(
        item["target"] == "curvesTokenBalance(address,address)"
        and "address(curves)" in item["statement"]
        for item in supply_calls
    )

    update = frame(ir_a, "FeeSplitter.updateFeeCredit(address,address)")
    assert any(
        item["target"] == "FeeSplitter.balanceOf(address,address)"
        and [binding["actual"] for binding in item["bindings"]] == ["token", "account"]
        and item["caller_context"] == "preserved"
        for item in rows(update, "CALL")
    )
    assert {item["source_ref"] for item in rows(update, "WRITE")} >= {"S1:L1340", "S1:L1341"}


def test_curves_nonblocking_and_blocking_modifier_neighbors(ir_a: dict) -> None:
    for name, statement in [
        ("Security.onlyOwner()", "msg.sender == owner;"),
        ("Security.onlyManager()", "managers[msg.sender] == true;"),
    ]:
        modifier = frame(ir_a, name)
        assert not rows(modifier, "CHECK")
        assert any(item["kind"] == "BIND" and item["statement"] == statement for item in modifier["records"])

    ownable = frame(ir_a, "Ownable.onlyOwner()")
    assert any(item["target"] == "Ownable._checkOwner()" for item in rows(ownable, "CALL"))
    owner_check = frame(ir_a, "Ownable._checkOwner()")
    assert any(
        item["enforcement"] == "revert_if_false"
        and "owner() == _msgSender()" in item["condition"]
        for item in rows(owner_check, "CHECK")
    )
    mint = frame(ir_a, "CurvesERC20.mint(address,uint256)")
    assert any(item["name"] == "onlyOwner()" and item["function_ref"] == ownable["id"] for item in mint["modifiers"])

    rendered = (EXP / "inputs/ir-v1/project-a.txt").read_text(encoding="utf-8")
    assert "NONBLOCKING_EXPR msg.sender == owner;" in rendered
    assert "CHECK[require] stop=revert" in rendered


def test_pool_relayer_configuration_and_entry_boundary(ir_b: dict) -> None:
    relayer = next(item for item in ir_b["states"] if item["name"] == "rngAuctionRelayer")
    assert relayer["source_ref"] == "S1:L10402"
    assert relayer["documentation"]["source_ref"] == "S1:L10400-L10401"
    assert relayer["reader_function_refs"] == []

    constructor = frame(ir_b, "RngRelayAuction.constructor(PrizePool,address,uint64,uint64)")
    assert any(
        item["target"] == "rngAuctionRelayer"
        and item["value_sources"] == ["_rngAuctionRelayer"]
        and item["source_ref"] == "S1:L10439"
        for item in rows(constructor, "WRITE")
    )

    complete = frame(ir_b, "RngRelayAuction.rngComplete(uint256,uint256,address,uint32,AuctionResult)")
    assert complete["external_entry"] is True
    assert complete["modifiers"] == []
    assert not any(
        "msg.sender" in item.get("condition", "") or "rngAuctionRelayer" in item.get("condition", "")
        for item in rows(complete, "CHECK")
    )
    assert {item["target"] for item in rows(complete, "WRITE")} >= {"_auctionResults", "_lastSequenceId"}


def test_pool_cross_frame_caller_and_runtime_unknown(ir_b: dict) -> None:
    complete = frame(ir_b, "RngRelayAuction.rngComplete(uint256,uint256,address,uint32,AuctionResult)")
    close_draw = next(item for item in rows(complete, "CALL") if item["target"] == "PrizePool.closeDraw(uint256)")
    assert close_draw["destination"] == "prizePool"
    assert close_draw["bindings"] == [{"position": 0, "actual": "_randomNumber", "formal": "winningRandomNumber_"}]
    assert close_draw["caller_context"] == "changes_to_calling_contract"
    assert close_draw["callee_visible_caller"] == "address(RngRelayAuction)"

    prize_close = frame(ir_b, "PrizePool.closeDraw(uint256)")
    draw_modifier_ref = next(item["function_ref"] for item in prize_close["modifiers"] if item["name"] == "onlyDrawManager()")
    draw_modifier = next(item for item in ir_b["frames"] if item["id"] == draw_modifier_ref)
    assert draw_modifier["name"] == "PrizePool.onlyDrawManager()"
    assert any(item["condition"] == "msg.sender != drawManager" for item in rows(draw_modifier, "CHECK"))
    assert any("revert CallerNotDrawManager" in item.get("statement", "") for item in draw_modifier["records"])

    relay = frame(ir_b, "RngAuctionRelayerDirect.relay(IRngAuctionRelayListener,address)")
    assert any(
        item["target"] == "RngAuctionRelayer.encodeCalldata(address)"
        and item["bindings"][0]["actual"] == "_relayRewardRecipient"
        for item in rows(relay, "CALL")
    )
    low_level = next(item for item in rows(relay, "CALL") if item["call_kind"] == "low_level")
    assert low_level["caller_context"] == "unknown"
    assert low_level["callee_visible_caller"] == "unknown"
    assert any(
        item["unresolved_kind"] == "low_level_target" and item["required_evidence"] == "runtime"
        for item in rows(relay, "UNRESOLVED")
    )


def test_ir_text_is_smaller_than_same_scope_line_numbered_source() -> None:
    for project in ("project-a", "project-b"):
        source = (EXP / f"inputs/source-v1/{project}.txt").stat().st_size
        ir = (EXP / f"inputs/ir-v1/{project}.txt").stat().st_size
        assert ir < source, (project, ir, source)
