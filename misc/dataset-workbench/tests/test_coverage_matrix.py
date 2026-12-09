"""Regression checks for the selected Scanner evaluations."""
import gzip
import json
import sys
from pathlib import Path

WORKBENCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKBENCH))
import coverage_matrix


def test_state_evidence_keeps_frozen_coverage_only_for_additions():
    folder = "datasets/test_cases/sample"
    original = {"directory": folder, "ref": "H-01",
                "assets": [{"path": f"{folder}/description/assets/source-records.json", "sha256": "a"}]}
    state = {"path": f"{folder}/description/assets/storage-snapshots/deploy-all.json", "sha256": "b"}
    imports = {"path": f"{folder}/description/assets/instance-binding-imports.json", "sha256": "d"}
    updated = {**original, "assets": [*original["assets"], state, imports]}
    assert coverage_matrix.matches_frozen_cases([updated], [original])
    assert not coverage_matrix.matches_frozen_cases([{**updated, "ref": "H-02"}], [original])
    assert not coverage_matrix.matches_frozen_cases([{**updated, "assets": [state]}], [original])
    assert not coverage_matrix.matches_frozen_cases([{**updated, "assets": [
        {**original["assets"][0], "sha256": "c"}, state]}], [original])


def test_selected_versions_and_aliases():
    root = WORKBENCH.parents[1]
    # This historical matrix includes the Bean revision and predates later case admissions.
    snapshot = root / "experiments/277-bean-tool-comparison/registry.json.gz"
    data = coverage_matrix.collect(root, json.loads(gzip.decompress(snapshot.read_bytes())))
    columns = {c["key"]: c for c in data["columns"]}
    rows = {r["id"]: r for r in data["rows"]}
    assert len(columns) == 12
    assert len(rows) == 173
    assert sum(len(r["items"]) for r in rows.values()) == 193
    assert sum(bool(r["hits"]) for r in rows.values()) == 134
    assert data["actaint"] == {"registry": 256, "cases": 117, "findings": 193, "tp": 83, "fn": 90}
    assert data["precision"] == {
        "scanner": {"tp": 134, "fp": 29, "pending": 0},
        "actaint": {"tp": 83, "fp": 81, "pending": 0},
        "trace-4o": {"tp": 16, "fp": 48, "pending": 0},
        "trace-luna-json": {"tp": 30, "fp": 35, "pending": 0},
    }
    assert len(data["reviewed_claims"]) == 6
    assert sum(len(item["arms"]) for item in data["reviewed_claims"]) == 7
    assert all(item["status"] == "fp" for item in columns["forward"]["reassessment"])
    assert columns["forward"]["fp"] == 3
    assert {r["id"] for r in rows.values() if r["actaint"]["hit"] and not r["hits"]} == {
        "20", "21", "23", "85", "155"}
    assert sum(r["actaint"]["hit"] and bool(r["hits"]) for r in rows.values()) == 78
    assert all(len(r["items"]) == len(r["actaint"]["evidence"]) for r in rows.values())
    redemption = rows["vader-h14/M-17"]["actaint"]
    assert redemption["hit"] and redemption["evidence"][0]["blocks"] == ["B-8"]
    assert not rows["maple-h1/M-02"]["actaint"]["hit"]
    arms = [arm["key"] for arm in data["trace"]]
    assert arms == ["trace-4o", "trace-luna", "trace-luna-json"]
    assert [arm["key"] for arm in data["trace"] if arm["show_in_matrix"]] == ["trace-4o", "trace-luna-json"]
    trace_hits = [{r["id"] for r in rows.values() if r["trace"][key]["hit"]} for key in arms]
    assert [len(hits) for hits in trace_hits] == [16, 0, 30]
    assert len(trace_hits[0] & trace_hits[2]) == 13
    assert trace_hits[0] - trace_hits[2] == {"27", "65", "117"}
    for row in rows.values():
        for key in arms:
            assert [(e["case"], e["finding"]) for e in row["trace"][key]["evidence"]] == [
                (f["case"], f["finding"]) for f in row["items"]]
    targets = {gt for column in columns.values() for gt in column["targets"]}
    assert {k for k, r in rows.items() if not r["hits"] and k in targets} == {"23", "25", "80", "144"}
    assert sum(not r["hits"] and k not in targets for k, r in rows.items()) == 35
    pair = columns["pair"]
    assert tuple(pair[k] for k in ("tp", "fp", "fn", "other")) == (6, 3, 2, 0)
    assert pair["alarm_counts"] == {"target": 7, "Other_TP": 0, "FP": 3, "pending": 0}
    assert {r["id"] for r in rows.values() if set(r["hits"]) == {"pair"}} == {
        "7", "82", "89", "94", "97", "171"}
    assert set(pair["targets"]) - {r["id"] for r in rows.values() if "pair" in r["hits"]} == {"53", "76"}
    assert len(rows["82"]["hits"]["pair"][1].splitlines()) == 2
    business = columns["business-config-address"]
    assert (business["tp"], business["fn"], business["fp"], business["other"]) == (25, 0, 2, 7)
    assert business["alarm_counts"] == {"target": 27, "Other_TP": 8, "FP": 3, "external": 1, "pending": 0}
    assert {r["id"] for r in rows.values() if set(r["hits"]) == {business["key"]}} == {"9", "37", "39", "59"}
    assert len(rows["88"]["hits"][business["key"]][1].splitlines()) == 3
    assert sum(e["status"] == "external" for e in business["unmatched"]) == 1
    cross = columns["cross"]
    assert [cross[k] for k in ("tp", "fp", "fn", "other", "external_other")] == [11, 8, 2, 5, 1]
    assert set(cross["targets"]) - {k for k, r in rows.items() if "cross" in r["hits"]} == {"80", "144"}
    assert rows["109"]["hits"]["cross"][0] == "target"
    assert rows["vader-h14/H-13"]["hits"]["cross"][0] == "other"
    cooldown = "vader-h14/AC-REDEEM-COOLDOWN-01"
    assert cooldown in cross["targets"] and rows[cooldown]["hits"]["cross"][0] == "target"
    assert len(rows["135"]["items"]) == 3
    assert rows["16"]["hits"].keys() >= {"debit", "substep"}
    assert rows["172"]["hits"]["cross"][0] == "other"
    assert "cross" not in rows["80"]["hits"] and "80" in cross["targets"]
    assert columns["init"]["tp"] == 38
    assert columns["forward"]["fn"] == 1
    substep = columns["substep"]
    assert substep["alarm_counts"] == {"target": 9, "Other_TP": 2, "FP": 3, "pending": 0}
    assert (substep["tp"], substep["other"], substep["fp"], substep["fn"]) == (9, 2, 3, 0)
    lp = "vader-h14/AC-LP-COLLATERAL-CONSENT-01"
    assert substep["version"] == "211"
    for root_id in (lp, "78", "124"):
        assert root_id in substep["targets"] and rows[root_id]["hits"]["substep"][0] == "target"
    assert substep["unmatched"][0]["status"] == "FP"
    assert rows["vader-h14/M-17"]["hits"]["substep"][0] == "other"
    assert rows["spartan-m3/AC-DAO-LP-REWARD-RESET-01"]["hits"]["substep"][0] == "other"
    assert {r["entry"].split()[2] for r in substep["unmatched"]} == {
        "Pool.addForMember", "Pool.removeForMember", "Pool.swapTo"}
    role = columns["role"]
    assert [role[k] for k in ("tp", "other", "fp", "fn")] == [16, 13, 1, 0]
    assert role["alarm_counts"] == {"target": 17, "Other_TP": 13, "FP": 1, "pending": 0}
    assert {e["status"]: e["entry"] for e in role["unmatched"]} == {
        "FP": "NFTX · __NFTXVault_init L1996"}
    assert rows["113"]["hits"]["role"][0] == "other"
    assert "__NFTXVaultFactory_init L3349" in rows["113"]["hits"]["role"][1]
    assert "initialize L1993" in rows["119"]["hits"]["role"][1]
    extras = [r for r in rows.values() if r["hits"].get("role", [None])[0] == "other"]
    assert {r["id"] for r in extras if "init" not in r["hits"]} == {"maple-h1/M-02"}
    maple = rows["maple-h1/M-02"]
    assert "fundLoan L1584" in maple["hits"]["role"][1]
    assert maple["items"][0]["original_report"].startswith("https://code4rena.com/reports/2021-12-maple#")
    groups = data["groups"]
    assert [(group["code"], group["title"], group["members"]) for group in groups] == [
        ("A", "跨路径授权一致性", ["substep", "cross", "pair"]),
        ("B", "受信状态的建立与使用一致性", ["init", "role", "business-config-address"]),
        ("C", "授予权限与实际行使范围的一致性", ["forward", "identity"]),
        ("D", "鉴权表达与执行的一致性", ["guard"]),
        ("E", "经济操作授权", ["debit", "order", "entitlement-credit"]),
    ]
    assert list(columns) == [member for group in groups for member in group["members"]]
    assert groups[2]["aliases"] == ["external-auth"]
    assert groups[4]["key"] == "economic"
    for group in groups:
        for index, member in enumerate(group["members"], 1):
            assert columns[member]["title"].startswith(f'{group["code"]}{index} ')
    assert (pair["title"], pair["version"]) == ("A3 独立入口授权对照", "V2 · 240")
    for key, tp, fp, pending in [("debit", 6, 0, 0), ("order", 10, 3, 0), ("entitlement-credit", 9, 2, 0)]:
        col = columns[key]
        assert (col["tp"], col["fp"], col["fn"], col["other"]) == (tp, fp, 0, 0)
        assert col["alarm_counts"]["pending"] == pending
        assert sum(e["status"] == "pending" for e in col["unmatched"]) == pending
    credit = "entitlement-credit"
    assert columns[credit]["version"] == "V2 · 248" and columns[credit]["precision_scope"] == "已审"
    assert columns[credit]["alarm_counts"] == {"target": 9, "Other_TP": 0, "FP": 8, "pending": 0}
    assert len(columns[credit]["unmatched"]) == 8
    assert set(columns[credit]["targets"]) == {"11", "27", "35", "46", "51", "65", "91", "99", "168"}
    assert all(rows[k]["hits"].keys() == {credit} for k in ("11", "35", "168"))
    assert len(rows["65"]["hits"][credit][1].splitlines()) == 1
    assert "实验 238" in rows["99"]["hits"][credit][1]
    order = columns["order"]
    anyswap = next(r for r in rows.values() if any(i["finding"] == "AC-PERMIT-ORDER-01" for i in r["items"]))
    assert order["version"] == "V2 · 251" and order["precision_scope"] == "已裁决"
    assert order["alarm_counts"] == {"target": 11, "Other_TP": 0, "FP": 3, "pending": 0, "discovery": 2}
    discoveries = {r["id"] for r in rows.values() if r["hits"].get("order", [None])[0] == "discovery"}
    assert {root.split("/")[-1] for root in discoveries} == {"AC-EOA-DEPOSIT-CONSENT-01", "AC-DUTCH-AUCTION-BUYER-CONSENT-01"}
    assert discoveries == {r["root"] for r in data["reviewed_claims"] if r["status"] == "registered_tp"}
    assert discoveries.isdisjoint(order["targets"]) and order["discoveries"] == 2
    for root_id in discoveries:
        row = rows[root_id]
        assert set(row["hits"]) == {"order"} and not row["actaint"]["hit"]
        assert all(not a["hit"] for a in row["trace"].values())
        assert row["trace"]["trace-luna"]["evidence"][0]["coverage"] == "partial"
    assert set(order["targets"]) == {"4", "8", "26", "55", "77", "95", "166", anyswap["id"]}
    assert set(anyswap["hits"]) == {"order"} and anyswap["hits"]["order"][0] == "target"
    assert len(anyswap["hits"]["order"][1].splitlines()) == 3
    assert len(rows["166"]["hits"]["order"][1].splitlines()) == 2
    assert all((root / "experiments" / c["report"]).is_file() for c in columns.values())
