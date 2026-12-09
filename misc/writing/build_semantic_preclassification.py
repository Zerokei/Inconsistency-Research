#!/usr/bin/env python3
"""Validate and render the finding-level semantic preclassification draft."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "datasets" / "manifest.json"
CATEGORIES = ROOT / "datasets" / "ac_categories.json"
PARTS = [
    ROOT / "misc" / "writing" / "semantic-preclassification-part-a.json",
    ROOT / "misc" / "writing" / "semantic-preclassification-part-b.json",
    ROOT / "misc" / "writing" / "semantic-preclassification-part-c.json",
]
OUTPUT_JSON = ROOT / "misc" / "writing" / "semantic-preclassification.json"
OUTPUT_MD = ROOT / "misc" / "writing" / "semantic-preclassification.md"

DEFINITIONS = {
    "ownership_consent": "权属与同意控制：既有资产、仓位、锁定状态或收益权益的处分，应由权利人或其有效授权主体决定。",
    "governance_control": "管理与治理控制：角色、owner、实现、关键配置、可信组件和一次性设置，应由治理或指定管理主体决定。",
    "issuance_credential": "发行与凭证控制：新增 token、NFT、份额、奖励、信用或领取权，应有发行身份或有效业务凭证。",
    "trusted_source": "可信来源与身份控制：外部身份、来源域、价格、历史、权重或结算输入的影响力，应绑定到可信来源。",
    "delegated_execution": "委托与执行能力控制：代理、virtual account、协议身份、delegatecall 或 allowance 等执行能力，应受委托范围约束。",
    "relation_only": "仅关系路径：五类语义直判不能自然表达，但跨函数、跨合约或跨路径的授权关系比较仍能描述问题。",
    "outside_authorization": "授权分类之外：现有证据只支持业务逻辑、会计、经济机制或状态机错误，不能指出控制权逸出。",
    "uncertain": "待澄清：证据或协议语义不足，暂不能负责地确定归属。",
}

DISPLAY_ORDER = list(DEFINITIONS)
SEMANTIC_CLASSES = set(DISPLAY_ORDER[:5])
ALL_CLASSES = set(DISPLAY_ORDER)
REQUIRED_FIELDS = {
    "ordinal",
    "case_id",
    "finding_id",
    "old_categories",
    "primary",
    "secondary",
    "control_direction",
    "protected_state_or_effect",
    "rightful_controller",
    "authorization_basis",
    "effective_actor",
    "concrete_effect",
    "confidence",
    "rationale",
}

CANDIDATE_IDENTITIES = {
    "strong_candidates": [
        ("decent-bridge-m2", "M-02"),
        ("ethena-m1", "M-01"),
        ("jpegd-m9", "M-09"),
    ],
    "conditional_candidate": [("lens-m4", "M-04")],
    "boundary_tests": [
        (
            "dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report",
            "AC-REWARD-GENERATION-01",
        ),
        (
            "dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report",
            "AC-ROUTER-01",
        ),
        ("rubicon-m31", "M-31"),
    ],
}


def load_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def normalized(text: str) -> str:
    return " ".join(text.split())


def markdown_cell(value) -> str:
    if isinstance(value, list):
        value = "、".join(value) if value else "—"
    if value is None or value == "":
        value = "—"
    return normalized(str(value)).replace("|", "\\|")


def expected_inventory(manifest: dict, category_names: dict[str, str]) -> list[dict]:
    expected = []
    ordinal = 0
    for case in manifest["cases"]:
        if case.get("status") != "classified":
            continue
        case_json = load_json(ROOT / case["case_json"])
        for finding in case_json.get("evaluation_reference", {}).get("judge", []):
            ordinal += 1
            expected.append(
                {
                    "ordinal": ordinal,
                    "case_id": case["case_id"],
                    "finding_id": finding["id"],
                    "description": finding["description"],
                    "old_categories": [
                        category_names.get(pattern_id, pattern_id)
                        for pattern_id in case.get("pattern_ids", [])
                    ],
                }
            )
    return expected


def validate(records: list[dict], expected: list[dict]) -> None:
    if len(records) != len(expected):
        raise ValueError(f"record count mismatch: {len(records)} != {len(expected)}")

    seen = set()
    for record, source in zip(records, expected, strict=True):
        missing = REQUIRED_FIELDS - record.keys()
        if missing:
            raise ValueError(f"ordinal {record.get('ordinal')} missing fields: {sorted(missing)}")
        identity = (record["case_id"], record["finding_id"])
        if identity in seen:
            raise ValueError(f"duplicate identity: {identity}")
        seen.add(identity)
        for field in ("ordinal", "case_id", "finding_id"):
            if record[field] != source[field]:
                raise ValueError(
                    f"inventory mismatch at ordinal {source['ordinal']}: "
                    f"{field}={record[field]!r}, expected {source[field]!r}"
                )
        if set(record["old_categories"]) != set(source["old_categories"]):
            raise ValueError(
                f"old category mismatch at ordinal {source['ordinal']}: "
                f"{record['old_categories']!r} != {source['old_categories']!r}"
            )
        record["old_categories"] = source["old_categories"]
        if record["primary"] not in ALL_CLASSES:
            raise ValueError(f"unknown primary at ordinal {source['ordinal']}: {record['primary']}")
        if not isinstance(record["secondary"], list):
            raise ValueError(f"secondary must be a list at ordinal {source['ordinal']}")
        if any(item not in SEMANTIC_CLASSES for item in record["secondary"]):
            raise ValueError(f"unknown secondary at ordinal {source['ordinal']}")
        if record["primary"] in record["secondary"]:
            raise ValueError(f"primary repeated as secondary at ordinal {source['ordinal']}")
        if record["control_direction"] not in {"escape", "blocked", "none", "uncertain"}:
            raise ValueError(f"unknown direction at ordinal {source['ordinal']}")
        if record["confidence"] not in {"high", "medium", "low"}:
            raise ValueError(f"unknown confidence at ordinal {source['ordinal']}")

    duplicate_groups = defaultdict(list)
    for record, source in zip(records, expected, strict=True):
        duplicate_groups[(source["finding_id"], source["description"])].append(record)
    for group in duplicate_groups.values():
        classifications = {
            (row["primary"], tuple(row["secondary"]), row["control_direction"])
            for row in group
        }
        if len(classifications) > 1:
            identities = [(row["case_id"], row["finding_id"]) for row in group]
            raise ValueError(f"duplicated finding classified inconsistently: {identities}")


def table_rows(records: list[dict], detailed: bool = False) -> list[str]:
    lines = []
    if detailed:
        lines.extend(
            [
                "| # | Case / Finding | 主类 | 次类 | 受保护对象或效果 | 应有控制主体 | 授权依据 | 实际主体 | 具体效果 | 置信度 | 判断理由 |",
                "|---:|---|---|---|---|---|---|---|---|---|---|",
            ]
        )
    else:
        lines.extend(
            [
                "| # | Case / Finding | 归属 | 方向 | 置信度 | 判断理由 |",
                "|---:|---|---|---|---|---|",
            ]
        )
    for row in records:
        identity = f"`{row['case_id']}` / `{row['finding_id']}`"
        if detailed:
            lines.append(
                "| {ordinal} | {identity} | {primary} | {secondary} | {protected} | "
                "{rightful} | {basis} | {actor} | {effect} | {confidence} | {rationale} |".format(
                    ordinal=row["ordinal"],
                    identity=identity,
                    primary=markdown_cell(row["primary"]),
                    secondary=markdown_cell(row["secondary"]),
                    protected=markdown_cell(row["protected_state_or_effect"]),
                    rightful=markdown_cell(row["rightful_controller"]),
                    basis=markdown_cell(row["authorization_basis"]),
                    actor=markdown_cell(row["effective_actor"]),
                    effect=markdown_cell(row["concrete_effect"]),
                    confidence=markdown_cell(row["confidence"]),
                    rationale=markdown_cell(row["rationale"]),
                )
            )
        else:
            lines.append(
                f"| {row['ordinal']} | {identity} | {markdown_cell(row['primary'])} | "
                f"{markdown_cell(row['control_direction'])} | {markdown_cell(row['confidence'])} | "
                f"{markdown_cell(row['rationale'])} |"
            )
    return lines


def render_markdown(
    records: list[dict],
    expected: list[dict],
    manifest_sha256: str,
    unique_groups: dict,
) -> str:
    ordinal_by_identity = {
        (row["case_id"], row["finding_id"]): row["ordinal"] for row in records
    }
    candidate_ordinals = {
        group: [ordinal_by_identity[identity] for identity in identities]
        for group, identities in CANDIDATE_IDENTITIES.items()
    }
    case_count = len({row["case_id"] for row in records})
    primary_counts = Counter(row["primary"] for row in records)
    canonical_counts = Counter(group[0]["primary"] for group in unique_groups.values())
    confidence_counts = Counter(row["confidence"] for row in records)
    secondary_counts = Counter(
        secondary for row in records for secondary in row["secondary"]
    )
    old_category_counts: dict[str, Counter] = defaultdict(Counter)
    for row in records:
        for old_category in row["old_categories"]:
            old_category_counts[old_category][row["primary"]] += 1
    outside = [
        row
        for row in records
        if row["primary"] in {"relation_only", "outside_authorization", "uncertain"}
    ]
    boundary = [row for row in records if row["confidence"] != "high"]

    lines = [
        "# 当前 GT 的语义控制主体预分类",
        "",
        f"日期：{date.today().isoformat()}  ",
        "状态：研究草案；不修改正式 GT、当前标签或网站分类。",
        "",
        "## 范围与判据",
        "",
        f"- 数据快照：`datasets/manifest.json`，SHA-256 `{manifest_sha256}`。",
        f"- 正式预分类单位：`(case_id, finding_id)`，共 {len(records)} 条，来自 {case_count} 个 classified case。",
        f"- 按 `(finding_id, description)` 去重后为 {len(unique_groups)} 个语义 finding；重复来自 Vader 三个 case 共享的 10 条 finding。",
        "- 核心判据：本应受授权约束的控制权，是否被缺乏相应授权依据的主体实际行使。",
        "- 主类按真正逸出的根控制权选择；次类只记录同一 finding 中可独立定位、可独立修复的另一项控制权缺口，不按经济后果重复贴标。",
        "- `relation_only` 与 `outside_authorization` 含义不同：前者仍有授权关系或合法路径比较价值；后者目前不能指出授权控制权逸出。",
        "",
        "## 预分类定义",
        "",
    ]
    for key in DISPLAY_ORDER:
        lines.append(f"- `{key}`：{DEFINITIONS[key]}")

    lines.extend(
        [
            "",
            "## 合并复核中的关键改判",
            "",
            "- `#25` 虚假成交量：`issuance_credential → trusted_source`。直接失守的是伪 factory/pair 陈述成交事实的资格，奖励是采信后的下游结果；与 `#17` 假旧池历史统一。",
            "- `#103` Malt M-05：`outside_authorization → relation_only / escape`。关联质押与解押使用不同主体键，使同一操作者绕过已经实施的同区块资格限制。",
            "- `#109` MIMO M-06：`outside_authorization → relation_only / escape`。公开 Factory 子步骤可脱离 Registry 的既有代理检查和登记流程独立执行；完整流程要求仍属中置信语义推断。",
            "- `#144` Vader M-01：`outside_authorization → relation_only / escape`。rev7 将问题限定为 `Pools.removeLiquidity` 缺少配置 Router 的 caller 边界；有意公开的 `removeLiquidityDirectly` 不计入本项。",
            "",
            "旧快照中的 #20 库存兑付、#124 Salty H1 和 #128 Stader M11 已转为 excluded，不再进入当前分母；历史草案保存在 `archive/semantic-preclassification-2026-11-10-176-records/`。这些改判只更新本研究草案，没有回写正式 GT 分类。",
            "",
            "## 五类暴露出的候选第六类",
            "",
            "本轮发现一个不能靠扩大 `governance_control` 安全吸收的剩余语义：`eligibility_policy`（资格／政策约束控制）。它指协议已用名单状态、暂停状态、付费记录或执行窗口明确限制业务能力，主体未满足该资格却仍完成操作。治理类保护“谁能设置政策”，资格类保护“政策在执行时约束谁”。这只是候选定义，尚未加入本轮主类枚举。",
            "",
            "| # | 当前主类 | 候选强度 | 为什么形成压力 |",
            "|---:|---|---|---|",
            f"| {candidate_ordinals['strong_candidates'][0]} | relation_only | 强 | 用户绕过 UTB 收费／签名路径取得同一桥接服务；五类没有自然表达服务准入。 |",
            f"| {candidate_ordinals['strong_candidates'][1]} | governance_control | 强 | 黑名单限制的实际份额 owner 经代理完成赎回；没有改写治理配置，也不缺 owner 同意。 |",
            f"| {candidate_ordinals['strong_candidates'][2]} | issuance_credential | 强 | 未白名单合约真实入金并取得正常份额，失守的是参与者资格而非资产背书。 |",
            f"| {candidate_ordinals['conditional_candidate'][0]} | governance_control | 条件性强 | 若暂停应覆盖所有 unfollow，替代入口绕过的是暂停期业务资格；成立范围仍需协议规范。 |",
            f"| {candidate_ordinals['boundary_tests'][0]} | issuance_credential | 边界测试 | 总 remain 已存在，任意 caller 控制的是分期释放节奏；另有独立 coinPrice 来源缺口。 |",
            f"| {candidate_ordinals['boundary_tests'][1]} | trusted_source | 边界测试 | 假 Router 身份取得费率优惠，可解释为外部身份来源，也可解释为收费待遇资格。 |",
            f"| {candidate_ordinals['boundary_tests'][2]} | delegated_execution | 边界测试 | 普通 caller 使用自有资产走 authorized-contract 专用模式，没有明显借用另一 principal 的执行身份。 |",
            "",
            "为防止该候选类吞并普通业务逻辑，至少应要求一个可独立陈述的离散准入谓词；一般价格抗操纵、快照精度、算术和会计不变量不因也表现为 guard 就进入此类。",
            "",
            "## 总体分布",
            "",
            f"| 主类 | {len(records)} 条记录 | {len(unique_groups)} 个去重 finding |",
            "|---|---:|---:|",
        ]
    )
    for key in DISPLAY_ORDER:
        lines.append(f"| `{key}` | {primary_counts[key]} | {canonical_counts[key]} |")
    lines.extend(
        [
            "",
            f"置信度：high {confidence_counts['high']}，medium {confidence_counts['medium']}，low {confidence_counts['low']}。",
            "",
            "次类使用次数："
            + "，".join(
                f"`{key}` {secondary_counts[key]}"
                for key in DISPLAY_ORDER[:5]
                if secondary_counts[key]
            )
            + "。",
            "",
            "## 旧分类到新主类的诊断矩阵",
            "",
            "旧标签目前是 case-level 上下文，而新结果是 finding-level；一个多 finding case 的旧标签会出现在该案全部行上，因此本表只用于发现重组方向，不能直接当作逐 finding 迁移计数。",
            "",
            "| 旧分类 | ownership | governance | issuance | trusted | delegated | relation | outside | uncertain | 行数 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    short_order = DISPLAY_ORDER
    for old_category in sorted(old_category_counts):
        counts = old_category_counts[old_category]
        total = sum(counts.values())
        lines.append(
            "| {old} | {values} | {total} |".format(
                old=markdown_cell(old_category),
                values=" | ".join(str(counts[key]) for key in short_order),
                total=total,
            )
        )
    lines.extend(
        [
            "",
            "## 五类之外的案例",
            "",
            "这一节是本轮最需要 review 的部分。`relation_only` 不是自动排除；`outside_authorization` 才表示现有证据更像普通业务逻辑问题。",
            "",
        ]
    )
    lines.extend(table_rows(outside))

    lines.extend(
        [
            "",
            "## 中低置信度与边界案例",
            "",
        ]
    )
    lines.extend(table_rows(boundary))

    lines.extend(
        [
            "",
            "## 全量逐 finding 预分类",
            "",
        ]
    )
    for key in DISPLAY_ORDER:
        selected = [row for row in records if row["primary"] == key]
        lines.extend([f"### `{key}`（{len(selected)}）", ""])
        lines.extend(table_rows(selected, detailed=True))
        lines.append("")

    lines.extend(
        [
            "## 配套审计",
            "",
            "- [全量边界复核](semantic-preclassification-boundary-audit.md)：专门检查资格政策、relation-only 与 outside 的边界。",
            "- [跨段一致性复核](semantic-preclassification-consistency-audit.md)：检查 governance/source、source/issuance、ownership/delegation 的相似机制是否口径一致。",
            f"- [独立结构与计数 QA](semantic-preclassification-qa.md)：独立重建 {len(records)} 条身份、{len(unique_groups)} 条去重 finding，并校验字段、重复组与统计。",
            "- 分段说明：[A 段](semantic-preclassification-part-a-notes.md)、[B 段](semantic-preclassification-part-b-notes.md)、[C 段](semantic-preclassification-part-c-notes.md)。",
            "",
            "## 限制",
            "",
            "- 这是预分类，不是用户确认的 taxonomy 变更；不会自动回写 `datasets/ac_categories.json`。",
            "- 旧分类是 case-level 上下文，同一 case 内多个 finding 可能具有不同语义，因此不能直接把旧标签当作逐 finding 标签。",
            "- `rightful_controller` 与 `authorization_basis` 是根据当前 reference 归纳的研究表述；协议语义证据不足时已降低置信度。",
            "- 欠授权案例与纯业务逻辑案例不能用于证明五类过度授权 Pattern 的覆盖率。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    manifest_bytes = MANIFEST.read_bytes()
    manifest = json.loads(manifest_bytes)
    categories = load_json(CATEGORIES)
    category_names = {
        value["id"]: name
        for name, value in categories.items()
        if name != "_retired" and isinstance(value, dict)
    }
    expected = expected_inventory(manifest, category_names)
    records = []
    for path in PARTS:
        records.extend(load_json(path))
    records.sort(key=lambda row: row["ordinal"])
    validate(records, expected)

    duplicate_groups = defaultdict(list)
    for record, source in zip(records, expected, strict=True):
        duplicate_groups[(source["finding_id"], source["description"])].append(record)

    manifest_sha256 = hashlib.sha256(manifest_bytes).hexdigest()
    ordinal_by_identity = {
        (row["case_id"], row["finding_id"]): row["ordinal"] for row in records
    }

    def current_reference(case_id: str, finding_id: str) -> dict:
        identity = (case_id, finding_id)
        return {
            "ordinal": ordinal_by_identity[identity],
            "case_id": case_id,
            "finding_id": finding_id,
        }

    payload = {
        "schema_version": 1,
        "status": "research_draft",
        "generated_on": date.today().isoformat(),
        "dataset_manifest": "datasets/manifest.json",
        "dataset_manifest_sha256": manifest_sha256,
        "classification_unit": "(case_id, finding_id)",
        "record_count": len(records),
        "unique_finding_count": len(duplicate_groups),
        "definitions": DEFINITIONS,
        "candidate_extensions": {
            "eligibility_policy": {
                "status": "candidate_not_applied",
                "definition": "协议以身份资格、名单状态、暂停状态、付费记录或执行窗口限制业务能力；主体未满足该离散准入依据，却实际完成该操作。",
                "strong_candidates": [
                    current_reference(*identity)
                    for identity in CANDIDATE_IDENTITIES["strong_candidates"]
                ],
                "conditional_candidate": [
                    current_reference(*identity)
                    for identity in CANDIDATE_IDENTITIES["conditional_candidate"]
                ],
                "boundary_tests": [
                    current_reference(*identity)
                    for identity in CANDIDATE_IDENTITIES["boundary_tests"]
                ],
            }
        },
        "inventory_migration": {
            "previous_snapshot": {
                "classified_case_count": 120,
                "record_count": 176,
                "unique_finding_count": 156,
                "archive": "misc/writing/archive/semantic-preclassification-2026-11-10-176-records",
            },
            "current_snapshot": {
                "classified_case_count": len({row["case_id"] for row in records}),
                "record_count": len(records),
                "unique_finding_count": len(duplicate_groups),
            },
            "removed_from_classified_inventory": [
                {
                    "previous_ordinal": 20,
                    "case_id": "dc-bsc-0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675-01-report",
                    "finding_id": "V-1",
                    "current_status": "excluded",
                },
                {
                    "previous_ordinal": 124,
                    "case_id": "salty-h1",
                    "finding_id": "H1",
                    "current_status": "excluded",
                },
                {
                    "previous_ordinal": 128,
                    "case_id": "stader-m11",
                    "finding_id": "M11",
                    "current_status": "excluded",
                },
            ],
        },
        "review_adjustments": [
            {
                **current_reference(
                    "dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report",
                    "V-1",
                ),
                "from": "issuance_credential",
                "to": "trusted_source",
            },
            {
                **current_reference("malt-m5", "M-05"),
                "from": "outside_authorization / none",
                "to": "relation_only / escape",
            },
            {
                **current_reference("mimo-m6", "M-06"),
                "from": "outside_authorization / none",
                "to": "relation_only / escape",
            },
            {
                **current_reference("vader-m1", "M-01"),
                "from": "outside_authorization / none",
                "to": "relation_only / escape",
            },
        ],
        "records": records,
    }
    OUTPUT_JSON.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    OUTPUT_MD.write_text(
        render_markdown(records, expected, manifest_sha256, duplicate_groups),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "records": len(records),
                "unique_findings": len(duplicate_groups),
                "json": str(OUTPUT_JSON.relative_to(ROOT)),
                "markdown": str(OUTPUT_MD.relative_to(ROOT)),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
