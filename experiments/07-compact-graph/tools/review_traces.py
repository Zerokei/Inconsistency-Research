"""Persist reviewer-selected trace checks AFTER inference; never model input.

Assertions verify the exact scoped bindings/branches cited in both candidates.
They do not solve path conditions or establish the inferred product policy.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.analysis.compact_graph import unpack_tables


def main():
    graph = json.loads((EXP / "inputs/semantic-graph.compact.json").read_text())
    nodes = {n["id"]: n for n in unpack_tables(graph["nodes"])}
    edges = {e["id"]: e for e in unpack_tables(graph["edges"])}
    reverse = {v:k for k,v in json.loads((EXP / "provenance/id-map.json").read_text())["original_to_compact"].items()}
    review = []

    def record(candidate, eid, explanation):
        edge = edges[eid]
        review.append({"candidate": candidate, "edge_id": eid, "original_edge_id": reverse[eid],
                       "review": explanation, "status": "matches_claim",
                       "edge": edge, "source_node": nodes[edge["source"]], "target_node": nodes[edge["target"]]})

    def binding(candidate, eid, frame, text, scope, target_unit, name, position):
        edge = edges[eid]
        src, dst = nodes[edge["source"]], nodes[edge["target"]]
        assert edge["type"] == "binds_argument" and edge["call_frame"] == frame and edge["position"] == position
        assert src["text"] == text and src["scope"] == scope
        assert dst["unit"] == target_unit and dst["name"] == name and dst["position"] == position
        record(candidate, eid, f"{scope}:{text} -> {target_unit}:{name}, position {position}, only in frame {frame}")

    def flow(candidate, eid, predicate, outcome):
        edge = edges[eid]
        assert edge["type"] == "control_flow" and edge["mode"] == "expanded"
        assert edge["predicate"] == predicate and edge["outcome"] == outcome
        record(candidate, eid, f"Expanded branch {predicate!r} takes {outcome}; not a global policy assertion")

    def call(candidate, eid, frame, caller, callee, returning=False):
        edge = edges[eid]
        src, dst = nodes[edge["source"]], nodes[edge["target"]]
        assert edge["call_frame"] == frame
        if returning:
            assert edge["type"] == "return_from_call" and edge["stack_action"] == "pop_same_frame"
            assert src["unit"] == callee and src["boundary"] == "exit" and dst["unit"] == caller
        else:
            assert edge["type"] == "invoke" and edge["stack_action"] == "push"
            assert src["unit"] == caller and dst["unit"] == callee and dst["boundary"] == "entry"
        record(candidate, eid, f"{'Return from' if returning else 'Invoke'} {callee} in matched frame {frame}; caller {caller}")

    flow("A1", "J739", "shares <= maxRedeem(owner)", "true")
    assert edges["J719"]["requires_normal_completion_of_opaque_calls"] == ["O14"]
    record("A1", "J719", "Preview result boundary requires O14 success before entering the withdrawal call")
    for args in [
        ("J2098","K29","_msgSender()","vault.redeem","staked.withdraw","caller",0),
        ("J2100","K29","receiver","vault.redeem","staked.withdraw","receiver",1),
        ("J2102","K29","owner","vault.redeem","staked.withdraw","_owner",2),
        ("J2295","K46","caller","staked.withdraw","vault.withdraw.internal","caller",0),
        ("J2297","K46","receiver","staked.withdraw","vault.withdraw.internal","receiver",1),
        ("J2299","K46","_owner","staked.withdraw","vault.withdraw.internal","owner",2),
        ("J2142","K32","owner","vault.withdraw.internal","erc20.spend","owner",0),
        ("J2144","K32","caller","vault.withdraw.internal","erc20.spend","spender",1),
        ("J2146","K32","shares","vault.withdraw.internal","erc20.spend","amount",2),
        ("J2155","K33","owner","vault.withdraw.internal","erc20.burn","account",0),
        ("J1982","K20","account","erc20.burn","staked.before","from",0),
        ("J1984","K20","address(0)","erc20.burn","staked.before","to",1),
        ("J2169","K34","receiver","vault.withdraw.internal","safe.transfer","to",1),
    ]:
        binding("A1", *args)
    call("A1", "J2108", "K29", "vault.redeem", "staked.withdraw")
    call("A1", "J2305", "K46", "staked.withdraw", "vault.withdraw.internal")
    flow("A1", "J952", "hasRole(FULL_RESTRICTED_STAKER_ROLE, caller) || hasRole(FULL_RESTRICTED_STAKER_ROLE, receiver)", "false")
    flow("A1", "J756", "caller != owner", "true")
    flow("A1", "J1010", "hasRole(FULL_RESTRICTED_STAKER_ROLE, from) && to != address(0)", "false")
    flow("A1", "J990", "hasRole(FULL_RESTRICTED_STAKER_ROLE, to)", "false")
    flow("A1", "J575", "accountBalance >= amount", "true")
    for args in [
        ("J2149", "K32", "vault.withdraw.internal", "erc20.spend"),
        ("J1989", "K20", "erc20.burn", "staked.before"),
        ("J2160", "K33", "vault.withdraw.internal", "erc20.burn"),
        ("J2306", "K46", "staked.withdraw", "vault.withdraw.internal"),
    ]:
        call("A1", *args, returning=True)
    for eid, fact, pattern, operator, value in [
        ("J1656", "FE05", "_balances[account]", "=", "accountBalance - amount"),
        ("J1662", "FE06", "_totalSupply", "-=", "amount"),
    ]:
        edge = edges[eid]
        assert edge["type"] == "writes_storage" and edge["source"] == fact and edge["operator"] == operator and edge["value"] == value
        assert nodes[edge["target"]]["text"] == pattern
        record("A1", eid, f"Conditional burn write {pattern} {operator} {value}; transaction persistence not established")
    call("A1", "J2310", "K47", "staked.withdraw", "staked.minShares")
    assert edges["J2312"]["type"] == "propagate_revert" and edges["J2312"]["call_frame"] == "K47"
    record("A1", "J2312", "Post-operation minimum-supply failure propagates; earlier writes roll back")

    for args in [
        ("J2051","K26","_msgSender()","vault.deposit","staked.deposit","caller",0),
        ("J2053","K26","receiver","vault.deposit","staked.deposit","receiver",1),
        ("J2277","K44","caller","staked.deposit","vault.deposit.internal","caller",0),
        ("J2279","K44","receiver","staked.deposit","vault.deposit.internal","receiver",1),
        ("J2118","K30","caller","vault.deposit.internal","safe.transferFrom","from",1),
        ("J2131","K31","receiver","vault.deposit.internal","erc20.mint","account",0),
        ("J1960","K18","address(0)","erc20.mint","staked.before","from",0),
        ("J1962","K18","account","erc20.mint","staked.before","to",1),
    ]:
        binding("A2", *args)
    call("A2", "J2059", "K26", "vault.deposit", "staked.deposit")
    flow("A2", "J912", "hasRole(SOFT_RESTRICTED_STAKER_ROLE, caller) || hasRole(SOFT_RESTRICTED_STAKER_ROLE, receiver)", "false")
    call("A2", "J2125", "K30", "vault.deposit.internal", "safe.transferFrom", returning=True)
    call("A2", "J1967", "K18", "erc20.mint", "staked.before", returning=True)
    assert nodes["V18"]["expression"] == "isFullBlacklisting ? FULL_RESTRICTED_STAKER_ROLE : SOFT_RESTRICTED_STAKER_ROLE"
    result = {
        "procedure": "Post-inference reviewer inspection plus exact scoped-binding/branch assertions, selected from the raw answer; never used for compaction or detection input.",
        "checks": review, "count_by_candidate": dict(__import__('collections').Counter(r["candidate"] for r in review)),
        "all_selected_relations_match": True,
        "additional_review": [
            "V18 preserves the role-choice ternary; FULL does not automatically grant SOFT in this path.",
            "AA04 states the broad restriction; AA05 and U57 preserve privileged redistribution. This supports candidate policy recovery, not a uniquely proven product policy.",
            "Both candidates retain positive amount, balances/allowance, zero-address-role, minShares and normal-return/rollback conditions. No execution was performed.",
            "A2 spends unrestricted underlying tokens and credits another share owner; it does not release the FULL account's existing frozen shares. Historical C4 issue #110 was treated as QA after sponsor discussion.",
        ],
        "limits": "Not exhaustive semantic verification of R1-R8, not an automated policy proof, not SMT/EVM feasibility or a reproduction test.",
    }
    target = EXP / "results/trace-review.json"
    if target.exists() and json.loads(target.read_text()) != result:
        raise ValueError("Saved manual trace review differs")
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ["count_by_candidate", "all_selected_relations_match", "limits"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
