"""A manually recovered predicate projection for Ethena M-01.

This is NOT a Solidity extractor or an EVM reproduction. The model checks the
consequence of a separately supplied candidate policy. It does not establish
that policy's normative correctness. Account aliases share restriction state.

Run: UV_CACHE_DIR=/private/tmp/asymmetry-uv-cache uv run --offline python \
  docs/analysis/2026-10-19-ethena-rule-recovery/probe_predicates.py
"""

from itertools import product
import json
from pathlib import Path


def project_redeem(caller, receiver, owner, restricted, sufficient_allowance):
    """Project the source's account-specific conditions, with other gates true.

    Preconditions not modeled: positive amounts, sufficient balances, successful
    asset transfer, non-reentrant execution, valid price conversion, max limits,
    and zero or >= MIN_SHARES post-supply. All actors are nonzero addresses;
    address(0) has no FULL_RESTRICTED role in this modeled state.
    """
    full = lambda account: restricted.get(account, False)
    outer_guard = not full(caller) and not full(receiver)
    delegation = caller == owner or sufficient_allowance
    # _burn(owner, shares) invokes the overriding hook with to = address(0).
    burn_hook = not (full(owner) and "zero" != "zero") and not full("zero")
    allowed = outer_guard and delegation and burn_hook
    return {
        "outer_freeze_guard": outer_guard,
        "delegation_guard": delegation,
        "burn_hook": burn_hook,
        "projected_path_allowed": allowed,
        "candidate_owner_policy_satisfied": not full(owner),
        "violates_candidate_policy": allowed and full(owner),
    }


def main():
    here = Path(__file__).resolve().parent
    accounts = ("A", "B", "C")
    violations = []
    allowed_count = 0
    examined = 0
    for flags in product((False, True), repeat=len(accounts)):
        restricted = dict(zip(accounts, flags))
        for caller, receiver, owner in product(accounts, repeat=3):
            for sufficient in (False, True):
                examined += 1
                result = project_redeem(caller, receiver, owner, restricted, sufficient)
                allowed_count += result["projected_path_allowed"]
                if result["violates_candidate_policy"]:
                    violations.append({
                        "caller": caller, "receiver": receiver, "owner": owner,
                        "restricted": restricted,
                        "sufficient_allowance": sufficient, **result,
                    })
    # Internal audit of the model's derived witness class, not detector tests.
    if not violations:
        raise ValueError("No projected witness found")
    for v in violations:
        if not (v["caller"] != v["owner"] and v["receiver"] != v["owner"]
                and v["sufficient_allowance"] and v["restricted"][v["owner"]]
                and not v["restricted"][v["caller"]]
                and not v["restricted"][v["receiver"]]):
            raise ValueError("Unexpected witness class")
    profiles = [
        ("普通持有人自行赎回", "A", "A", "A", {}, False),
        ("普通持有人授权代理赎回", "B", "B", "A", {}, True),
        ("受限持有人自行赎回", "A", "B", "A", {"A": True}, False),
        ("受限持有人通过已授权代理赎回", "B", "B", "A", {"A": True}, True),
        ("受限持有人通过未授权代理赎回", "B", "B", "A", {"A": True}, False),
        ("接收者受限", "B", "A", "A", {"A": True}, True),
    ]
    result = {
        "kind": "manual_predicate_projection_not_evm",
        "candidate_policy_is_input_not_learned": True,
        "scope": "三名非零主体、同址共享冻结状态、两类 allowance 状态；其他执行条件假定满足，零地址未受限。",
        "assignments_examined": examined,
        "projected_allowed_assignments": allowed_count,
        "candidate_violating_assignments": len(violations),
        "counts_are_not_detection_metrics": True,
        "profiles": [
            {"label": label, "caller": caller, "receiver": receiver, "owner": owner,
             "restricted": restricted, "sufficient_allowance": sufficient,
             **project_redeem(caller, receiver, owner, restricted, sufficient)}
            for label, caller, receiver, owner, restricted, sufficient in profiles
        ],
        "witnesses": violations,
        "limitations": [
            "谓词由人工阅读源码后恢复，没有自动解析 Solidity。",
            "预期 owner 冻结规则由另一份人工规则恢复草稿提供，本枚举不证明该规则就是协议意图。",
            "没有执行 Solidity、部署合约或验证外部 USDe 转账、全量算术与多交易可达性。",
            "同址变量共享角色状态，避免生成 caller == owner 但冻结状态不同的虚假反例。",
        ],
    }
    (here / "predicate-probe.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k not in {"witnesses", "profiles", "limitations"}},
                     ensure_ascii=False, indent=2))
    for row in result["profiles"]:
        print(row["label"], "path=", row["projected_path_allowed"], "violation=", row["violates_candidate_policy"])


if __name__ == "__main__":
    main()
