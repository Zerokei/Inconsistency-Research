#!/usr/bin/env python3
"""Merge the three expert partitions and build experiment 62 audit artifacts."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/62-protected-object-role-contrast-audit"
INVENTORY = EXP / "results/gt-inventory-v1.json"
ADJUDICATIONS = EXP / "config/root-adjudications-v1.json"
PARTITIONS = [
    EXP / "evaluation/review-partition-a.json",
    EXP / "evaluation/review-partition-b.json",
    EXP / "evaluation/review-partition-c.json",
]
OUTPUT = EXP / "results/object-role-audit-v1.json"
MATRIX = EXP / "results/per-gt-formalization-v1.md"

ANCHOR_KINDS = {
    "local_storage",
    "external_state_effect",
    "authorization_decision",
    "workflow_capability",
    "blocked_transition",
}
ANCHORED_KINDS = {"local_storage", "external_state_effect"}
COMPARISON_KINDS = {"strong_same_object", "weak_policy_only", "none"}
FIT_KINDS = {"direct", "conditional", "route_other"}
EVIDENCE_CEILINGS = {
    "source_confirmable",
    "requires_project_semantics",
    "requires_deployment",
    "insufficient_source",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def encode_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def write_text(path: Path, value: str, *, check: bool) -> None:
    if check:
        if not path.exists() or path.read_text(encoding="utf-8") != value:
            raise SystemExit(f"stale generated file: {relative(path)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8")


def fail(ordinal: int, message: str) -> None:
    raise SystemExit(f"ordinal {ordinal}: {message}")


def normalize_identity(identity: Any) -> dict[str, str]:
    if not isinstance(identity, dict):
        raise ValueError("identity must be an object")
    case_id = identity.get("case_id")
    finding_id = identity.get("finding_id", identity.get("finding"))
    if not isinstance(case_id, str) or not isinstance(finding_id, str):
        raise ValueError("identity must contain case_id/finding_id")
    return {"case_id": case_id, "finding_id": finding_id}


def count_values(records: list[dict[str, Any]], field: str) -> dict[str, int]:
    return dict(sorted(Counter(str(row[field]) for row in records).items()))


def percent(numerator: int, denominator: int) -> float:
    return round(numerator * 100 / denominator, 2) if denominator else 0.0


def normalize_source_refs(inventory_row: dict[str, Any]) -> list[dict[str, Any]]:
    case_id = inventory_row["identity"]["case_id"]
    refs = []
    for source_ref in inventory_row["reference"]["source_refs"]:
        source_path = Path("datasets/test_cases") / case_id / source_ref["path"]
        absolute = ROOT / source_path
        if not absolute.exists():
            raise SystemExit(f"missing registered source: {source_path.as_posix()}")
        line_count = len(absolute.read_text(encoding="utf-8", errors="replace").splitlines())
        if source_ref["start_line"] > source_ref["end_line"]:
            raise SystemExit(f"invalid source range: {source_path.as_posix()}")
        if source_ref["end_line"] > line_count:
            raise SystemExit(f"source range exceeds file: {source_path.as_posix()}")
        refs.append({
            **{key: value for key, value in source_ref.items() if value is not None},
            "path": source_path.as_posix(),
        })
    if not refs:
        raise SystemExit(f"finding has no registered source refs: {case_id}")
    return refs


def normalize_additional_refs(refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = []
    for source_ref in refs:
        source_path = Path(source_ref["path"])
        absolute = ROOT / source_path
        if not absolute.exists():
            raise SystemExit(f"missing adjudication source: {source_path.as_posix()}")
        line_count = len(absolute.read_text(encoding="utf-8", errors="replace").splitlines())
        start_line = source_ref["start_line"]
        end_line = source_ref["end_line"]
        if start_line < 1 or start_line > end_line or end_line > line_count:
            raise SystemExit(f"invalid adjudication range: {source_path.as_posix()}:{start_line}-{end_line}")
        normalized.append({**source_ref, "path": source_path.as_posix()})
    return normalized


def validate_record(record: dict[str, Any], expected: dict[str, Any]) -> None:
    ordinal = record.get("ordinal")
    required = {
        "ordinal",
        "identity",
        "anchor_kind",
        "anchored",
        "object_anchor",
        "transition",
        "buggy_principal",
        "buggy_constraint",
        "comparison_kind",
        "comparison_path",
        "comparison_constraint",
        "formal_filter_fit",
        "evidence_ceiling",
        "source_refs",
        "rationale",
        "canonical_projection",
        "review",
    }
    missing = sorted(required - record.keys())
    if missing:
        fail(ordinal, f"missing fields: {missing}")
    if record["identity"] != expected["identity"]:
        fail(ordinal, "identity mismatch")
    if record["anchor_kind"] not in ANCHOR_KINDS:
        fail(ordinal, f"unknown anchor_kind {record['anchor_kind']}")
    if record["anchored"] != (record["anchor_kind"] in ANCHORED_KINDS):
        fail(ordinal, "anchored flag disagrees with anchor_kind")
    if record["comparison_kind"] not in COMPARISON_KINDS:
        fail(ordinal, f"unknown comparison_kind {record['comparison_kind']}")
    if record["formal_filter_fit"] not in FIT_KINDS:
        fail(ordinal, f"unknown formal_filter_fit {record['formal_filter_fit']}")
    if record["evidence_ceiling"] not in EVIDENCE_CEILINGS:
        fail(ordinal, f"unknown evidence_ceiling {record['evidence_ceiling']}")
    if record["formal_filter_fit"] == "direct":
        if not record["anchored"] or record["comparison_kind"] != "strong_same_object":
            fail(ordinal, "direct requires anchored + strong_same_object")
    if record["comparison_kind"] == "strong_same_object" and not record["comparison_path"]:
        fail(ordinal, "strong_same_object requires a comparison path")
    if not isinstance(record["source_refs"], list) or not record["source_refs"]:
        fail(ordinal, "source_refs must be non-empty")


def build_markdown(bundle: dict[str, Any]) -> str:
    summary = bundle["summary"]["raw_findings"]
    lines = [
        "# 173 条 GT 的 Protected Object / Role Contrast 形式化矩阵",
        "",
        "每行是一条登记 finding，不把同一源码投影到不同 case 的记录静默删除。`强对照` 只表示登记源码内存在同一具体状态/效果的另一条写入、删除或同类生效路径；角色配置的 setter 与只读取该配置的业务 consumer 不算同对象对照。",
        "",
        f"- 对象锚定：{summary['anchored']}/{summary['total']}（{summary['anchored_percent']}%）",
        f"- 对象锚定且有强同对象对照：{summary['anchored_and_strong']}/{summary['total']}（{summary['anchored_and_strong_percent']}%）",
        f"- 初始 Detector 可直接筛选：{summary['direct']}/{summary['total']}（{summary['direct_percent']}%）",
        "",
        "| # | GT | 具体对象 / 效果 | 漏洞路径的主体与约束 | 同对象对照 | 适用性 |",
        "|---:|---|---|---|---|---|",
    ]
    labels = {
        "strong_same_object": "强对照",
        "weak_policy_only": "仅政策线索",
        "none": "无对照",
        "direct": "direct",
        "conditional": "conditional",
        "route_other": "route_other",
    }
    for row in bundle["records"]:
        identity = row["identity"]
        comparison = labels[row["comparison_kind"]]
        if row["comparison_path"]:
            comparison += f"：{row['comparison_path']}"
        cells = [
            str(row["ordinal"]),
            f"`{identity['case_id']}/{identity['finding_id']}`",
            f"**{row['anchor_kind']}** — {row['object_anchor']}；转换：{row['transition']}",
            f"{row['buggy_principal']}；{row['buggy_constraint']}",
            comparison,
            f"{labels[row['formal_filter_fit']]} / {row['evidence_ceiling']}",
        ]
        escaped = [cell.replace("|", "\\|").replace("\n", " ") for cell in cells]
        lines.append("| " + " | ".join(escaped) + " |")
    lines.extend([
        "",
        "## 说明",
        "",
        "- `local_storage` 与 `external_state_effect` 才计为严格对象锚定；授权判定、流程能力与合法转换受阻单列。",
        "- `conditional` 表示关系可以形式化，但仍缺少同对象强政策证据，或依赖部署、项目语义、跨交易、动态 payload / 外部行为。",
        "- `route_other` 表示应交给 predicate、workflow、temporal、provenance、deployment 或 blocked-transition 等其他 Detector，而不是把本 Detector 无限扩张。",
        "- `source_refs`、逐条理由、主审覆盖与重复投影信息见同目录 JSON。",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    inventory = load_json(INVENTORY)
    inventory_rows = {row["ordinal"]: row for row in inventory["records"]}
    if sorted(inventory_rows) != list(range(1, 174)):
        raise SystemExit("inventory denominator is not 173 contiguous findings")

    expert_rows: dict[int, tuple[str, dict[str, Any]]] = {}
    partition_hashes = []
    for partition_path in PARTITIONS:
        partition = load_json(partition_path)
        partition_id = partition.get("partition_id", partition.get("partition"))
        if partition_id not in {"A", "B", "C"}:
            raise SystemExit(f"invalid partition id: {partition_path}")
        partition_hashes.append({"path": relative(partition_path), "sha256": sha256(partition_path)})
        for source_record in partition["records"]:
            record = copy.deepcopy(source_record)
            ordinal = record["ordinal"]
            if ordinal in expert_rows:
                fail(ordinal, "duplicate expert record")
            try:
                record["identity"] = normalize_identity(record["identity"])
            except ValueError as error:
                fail(ordinal, str(error))
            expert_rows[ordinal] = (partition_id, record)
    if sorted(expert_rows) != list(range(1, 174)):
        raise SystemExit("expert partitions do not cover exactly ordinals 1..173")

    adjudications = load_json(ADJUDICATIONS)
    overrides: dict[int, dict[str, Any]] = {}
    for item in adjudications["records"]:
        ordinal = item["ordinal"]
        if ordinal in overrides:
            fail(ordinal, "duplicate root adjudication")
        overrides[ordinal] = item

    merged: list[dict[str, Any]] = []
    for ordinal in range(1, 174):
        partition_id, record = expert_rows[ordinal]
        expected = inventory_rows[ordinal]
        if record["identity"] != expected["identity"]:
            fail(ordinal, "expert identity differs from frozen inventory")
        review_source_refs = record.pop("source_refs", [])
        override = overrides.get(ordinal)
        if override:
            for key, value in override["set"].items():
                record[key] = value
        record["source_refs"] = normalize_source_refs(expected)
        if override:
            record["source_refs"].extend(
                normalize_additional_refs(override.get("additional_source_refs", []))
            )
        if review_source_refs:
            record["review_source_refs"] = review_source_refs
        canonical_ordinal = int(record.pop("canonical_duplicate_of", ordinal))
        record["canonical_projection"] = {
            "mechanism_id": f"gt-mechanism-{canonical_ordinal:03d}",
            "is_canonical": canonical_ordinal == ordinal,
            "canonical_ordinal": canonical_ordinal,
        }
        record["review"] = {
            "partition": partition_id,
            "source_expert_reviewed": True,
            "root_reviewed": True,
            "root_adjudicated": override is not None,
            "root_adjudication_reason": override["reason"] if override else None,
        }
        record["legacy_semantics"] = expected["legacy_semantics"]
        validate_record(record, expected)
        merged.append(record)

    canonical = [row for row in merged if row["canonical_projection"]["is_canonical"]]
    if len(canonical) != 153:
        raise SystemExit(f"expected 153 canonical mechanisms, got {len(canonical)}")

    def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
        anchored = [row for row in rows if row["anchored"]]
        anchored_strong = [
            row for row in rows
            if row["anchored"] and row["comparison_kind"] == "strong_same_object"
        ]
        direct = [row for row in rows if row["formal_filter_fit"] == "direct"]
        return {
            "total": len(rows),
            "anchored": len(anchored),
            "anchored_percent": percent(len(anchored), len(rows)),
            "anchored_and_strong": len(anchored_strong),
            "anchored_and_strong_percent": percent(len(anchored_strong), len(rows)),
            "direct": len(direct),
            "direct_percent": percent(len(direct), len(rows)),
            "anchor_kind": count_values(rows, "anchor_kind"),
            "comparison_kind": count_values(rows, "comparison_kind"),
            "formal_filter_fit": count_values(rows, "formal_filter_fit"),
            "evidence_ceiling": count_values(rows, "evidence_ceiling"),
        }

    by_primary: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in merged:
        by_primary[row["legacy_semantics"]["primary"]].append(row)
    bundle = {
        "schema_version": "protected-object-role-contrast-audit-v1",
        "registry_version": inventory["registry_version"],
        "inputs": {
            "inventory": {"path": relative(INVENTORY), "sha256": sha256(INVENTORY)},
            "expert_partitions": partition_hashes,
            "root_adjudications": {"path": relative(ADJUDICATIONS), "sha256": sha256(ADJUDICATIONS)},
        },
        "summary": {
            "raw_findings": summarize(merged),
            "canonical_mechanisms": summarize(canonical),
            "by_legacy_primary": {
                key: summarize(value) for key, value in sorted(by_primary.items())
            },
            "root_adjudication_count": len(overrides),
        },
        "records": merged,
    }
    write_text(OUTPUT, encode_json(bundle), check=args.check)
    write_text(MATRIX, build_markdown(bundle), check=args.check)
    print(json.dumps(bundle["summary"]["raw_findings"], ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
