#!/usr/bin/env python3
"""Sync the semantic preclassification draft to the current classified inventory.

The script preserves records by their stable ``(case_id, finding_id)`` identity,
renumbers them in current manifest order, and applies only the three semantic
decisions explicitly accepted on 2026-11-11.
"""

from __future__ import annotations

import json

from build_semantic_preclassification import (
    CATEGORIES,
    MANIFEST,
    PARTS,
    expected_inventory,
    load_json,
    validate,
)


EXCLUDED_IDENTITIES = {
    (
        "dc-bsc-0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675-01-report",
        "V-1",
    ),
    ("salty-h1", "H1"),
    ("stader-m11", "M11"),
}

OVERRIDES = {
    ("malt-m5", "M-05"): {
        "primary": "relation_only",
        "secondary": [],
        "control_direction": "escape",
        "protected_state_or_effect": "非 offering 质押与后续解押之间的同一区块执行限制，以及该限制所保护的平均质押值历史快照",
        "rightful_controller": "满足协议同一区块间隔条件的仓位操作主体；offering 的显式例外按原设计保留",
        "authorization_basis": "bondToAccount 对非 offering 调用者执行 _notSameBlock，但仓位归属参数 account；后续解押按仓位持有人自身 lastBlock 检查，两次关联操作应受一致的身份与区块约束",
        "effective_actor": "利用不同付款调用者与仓位接收者分离 lastBlock 记录的操作者；现有示例为同一操作者控制的合约 B 与 A",
        "concrete_effect": "B 为 A 质押后，A 可在自身 lastBlock 检查通过时于同一区块解押；满足快照时间条件时，第二次更新因 diff == 0 跳过，使 lastTotalBonded 与恢复后的 _globalBonded 不一致",
        "confidence": "high",
        "rationale": "跨入口对关联仓位操作采用不同主体键，使操作者绕过协议已明确实施的同一区块执行限制。按用户决定，将这一操作资格关系缺口归 relation_only / escape。质押资产与仓位可均由操作者合法控制，不能据此推断他人资产同意被替代；陈旧快照是绕过后的记账结果，未证明独立的可信来源控制缺口或奖励发行凭证缺口，故不加 secondary。奖励影响仍取决于时间、epoch、配置及后续分配。",
    },
    ("mimo-m6", "M-06"): {
        "primary": "relation_only",
        "secondary": [],
        "control_direction": "escape",
        "protected_state_or_effect": "代理创建与 Registry 既有代理检查、currentProxy 登记之间的完整执行路径",
        "rightful_controller": "按 Registry 检查与登记规则创建代理的请求主体，经 Registry 完整部署路径执行",
        "authorization_basis": "现有 reference 将工厂创建与 Registry 的既有代理检查、currentProxy 登记视为应共同执行的正常流程；这一完整路径要求属于流程语义推断，当前片段未展示具体下游 action 的授权门禁",
        "effective_actor": "绕过 Registry、直接调用 Factory.deploy 或 Factory.deployFor(owner) 的外部创建者",
        "concrete_effect": "跳过 Registry 的既有代理检查并生成未写入 currentProxy 映射的代理；工厂仍将代理交给指定 owner 并标记为工厂创建实例",
        "confidence": "medium",
        "rationale": "按用户决定，将工厂子步骤可脱离 Registry 完整检查与登记流程独立执行归 relation_only / escape，逸出的是创建路径约束。这里不要求先证明某一合法操作被具体阻断，也不将影响方向误写为 blocked。当前证据未证明他人代理或资产被接管，亦未证明代理执行范围独立失守，故不加 secondary；具体业务不可识别范围仍待完整 action 路径支持。",
    },
    ("vader-m1", "M-01"): {
        "primary": "relation_only",
        "secondary": [],
        "control_direction": "escape",
        "protected_state_or_effect": "Pools.removeLiquidity 作为 Router 子步骤的调用链限制，以及 Router 退出流程中的 IL 补偿与存入记录结算",
        "rightful_controller": "配置的 Router 作为该底层入口的完整流程调用者；仓位持有人经 Router 执行带保护结算的退出",
        "authorization_basis": "Pools.removeLiquidity 的注释说明其由 Router 包装，原报告明确建议对该入口增加 onlyRouter，维护者亦说明用户应按设计使用 Router；这一调用限制意图仍保留 reference 的推断性质",
        "effective_actor": "绕过 Router、直接调用 Pools.removeLiquidity 提取自身流动性的仓位持有人",
        "concrete_effect": "完成自身份额对应池资产的提取，却不经过 Router 的 IL 保护计算、removeDepositData 和补偿支付；本来符合保护条件时，本次直接提取不支付相应 IL 补偿",
        "confidence": "high",
        "rationale": "rev7 将缺失边界明确定位为 Pools.removeLiquidity 未限制配置的 Router caller，因而可用跨合约调用链关系表达，按用户决定归 relation_only / escape。用户处理自身份额不消除这一流程入口限制缺口，也未证明其越权处分他人资产或取得无凭证发行。removeLiquidityDirectly 是有意提供的直接接口，其公开调用不计入本项；原报告同时允许通过文档明确接口保护范围，实际资格、补偿和存入记录影响仍取决于业务状态，故不加 secondary。",
    },
}


def main() -> None:
    manifest = load_json(MANIFEST)
    categories = load_json(CATEGORIES)
    category_names = {
        value["id"]: name
        for name, value in categories.items()
        if name != "_retired" and isinstance(value, dict)
    }
    expected = expected_inventory(manifest, category_names)
    expected_by_identity = {
        (row["case_id"], row["finding_id"]): row for row in expected
    }

    source_records: dict[tuple[str, str], dict] = {}
    source_part: dict[tuple[str, str], int] = {}
    for part_index, path in enumerate(PARTS):
        for record in load_json(path):
            identity = (record["case_id"], record["finding_id"])
            if identity in source_records:
                raise ValueError(f"duplicate source identity: {identity}")
            source_records[identity] = record
            source_part[identity] = part_index

    current_identities = set(expected_by_identity)
    source_identities = set(source_records)
    missing = current_identities - source_identities
    unexpected = source_identities - current_identities
    if missing:
        raise ValueError(f"current identities missing from draft: {sorted(missing)}")
    if unexpected - EXCLUDED_IDENTITIES:
        raise ValueError(
            "unexpected draft-only identities: "
            f"{sorted(unexpected - EXCLUDED_IDENTITIES)}"
        )

    synced_records = []
    synced_parts: list[list[dict]] = [[] for _ in PARTS]
    for inventory_row in expected:
        identity = (inventory_row["case_id"], inventory_row["finding_id"])
        record = dict(source_records[identity])
        record["ordinal"] = inventory_row["ordinal"]
        record["old_categories"] = inventory_row["old_categories"]
        if identity in OVERRIDES:
            record.update(OVERRIDES[identity])
        synced_records.append(record)
        synced_parts[source_part[identity]].append(record)

    validate(synced_records, expected)
    expected_part_sizes = [58, 59, 56]
    actual_part_sizes = [len(part) for part in synced_parts]
    if actual_part_sizes != expected_part_sizes:
        raise ValueError(
            f"part sizes changed unexpectedly: {actual_part_sizes} != {expected_part_sizes}"
        )

    for path, records in zip(PARTS, synced_parts, strict=True):
        path.write_text(
            json.dumps(records, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    print(
        json.dumps(
            {
                "records": len(synced_records),
                "parts": actual_part_sizes,
                "removed": sorted(unexpected),
                "overrides": sorted(OVERRIDES),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
