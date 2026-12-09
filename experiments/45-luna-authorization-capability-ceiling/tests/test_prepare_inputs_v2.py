from __future__ import annotations

import json
from pathlib import Path
import sys


EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP / "tools"))


def packet_for(case_id: str) -> dict:
    index = json.loads((EXP / "results/input-index-v2.json").read_text(encoding="utf-8"))
    row = next(item for item in index["judgment_tasks"] if item["case_id"] == case_id)
    root = EXP.parents[1]
    return json.loads((root / row["input"]["path"]).read_text(encoding="utf-8"))


def names(packet: dict) -> set[str]:
    return {frame["name"] for frame in packet["frames"]}


def test_v2_packets_contain_complete_development_relations() -> None:
    basin = packet_for("basin-h1")
    assert {
        "WellUpgradeable.upgradeTo(address)",
        "WellUpgradeable._authorizeUpgrade(address)",
        "ERC1967UpgradeUpgradeable._setImplementation(address)",
    } <= names(basin)
    assert basin["closure"]["external_entry_frame_ids"]

    bend = packet_for("benddao-h7")
    assert {
        "IsolateLiquidation.isolateAuction(uint32,address,uint256[],address,uint256[])",
        "IsolateLogic.executeIsolateAuction(InputTypes.ExecuteIsolateAuctionParams)",
        "IsolateLiquidation.isolateLiquidate(uint32,address,uint256[],address,uint256[],bool)",
        "IsolateLogic.executeIsolateLiquidate(InputTypes.ExecuteIsolateLiquidateParams)",
    } <= names(bend)

    lens = packet_for("lens-m4")
    assert {
        "LensHub.unfollow(uint256,uint256[])",
        "FollowNFT.removeFollower(uint256)",
        "FollowNFT.burn(uint256)",
        "FollowNFT._unfollowIfHasFollower(uint256)",
        "FollowNFT._unfollow(uint256,uint256)",
    } <= names(lens)


def test_v2_packets_are_neutral_and_source_anchored() -> None:
    for case_id in ("basin-h1", "benddao-h7", "lens-m4"):
        packet = packet_for(case_id)
        serialized = json.dumps(packet, sort_keys=True)
        assert packet["schema_version"] == "authorization-judgment-packet-v2"
        assert case_id not in serialized
        assert "expected_authorization" not in serialized
        assert "No finding name" in packet["evidence_note"]
        assert "expected authorization policy" in packet["evidence_note"]
        available = {
            (window["source_id"], line["line"])
            for window in packet["source_windows"]
            for line in window["lines"]
        }
        for frame_id in packet["closure"]["located_frame_ids"]:
            frame = next(item for item in packet["frames"] if item["id"] == frame_id)
            source, lines = frame["source_ref"].split(":L", 1)
            start = int(lines.split("-L", 1)[0])
            assert (source, start) in available

