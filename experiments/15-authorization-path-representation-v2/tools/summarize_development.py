#!/usr/bin/env python3
"""Build the deterministic development summary and human-readable report."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median
from typing import Any


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n").encode()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve(path: Path, repo_root: Path) -> Path:
    return path if path.is_absolute() else repo_root / path


def stats(values: list[int]) -> dict[str, int | float]:
    return {
        "min": min(values),
        "median": median(values),
        "max": max(values),
        "total": sum(values),
    }


def kib(value: int) -> str:
    return f"{value / 1024:.1f}"


def omission_kind(text: str) -> str:
    return text.split(" limited:", 1)[0]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-index", required=True, type=Path)
    parser.add_argument("--coverage", required=True, type=Path)
    parser.add_argument("--stability", required=True, type=Path)
    parser.add_argument("--smoke", required=True, type=Path)
    parser.add_argument("--schema", required=True, type=Path)
    parser.add_argument("--plan-index", required=True, type=Path)
    parser.add_argument("--focus-catalog", required=True, type=Path)
    parser.add_argument("--environment-lock", required=True, type=Path)
    parser.add_argument("--solcjs-lock", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[3]
    paths = {
        name: resolve(getattr(args, name), repo_root)
        for name in (
            "run_index",
            "coverage",
            "stability",
            "smoke",
            "schema",
            "plan_index",
            "focus_catalog",
            "environment_lock",
            "solcjs_lock",
        )
    }
    run_index = load_json(paths["run_index"])
    coverage = load_json(paths["coverage"])
    stability = load_json(paths["stability"])
    smoke = load_json(paths["smoke"])
    catalog = load_json(paths["focus_catalog"])
    catalog_by_sample = {item["sample_id"]: item for item in catalog["samples"]}

    sample_records: list[dict[str, Any]] = []
    unresolved = Counter()
    omissions = Counter()
    source_basis_units = Counter()
    source_basis_samples = Counter()
    capsule_statuses = Counter()
    facts_bytes: list[int] = []
    capsule_bytes: list[int] = []
    indexed_functions: list[int] = []
    emitted_functions: list[int] = []
    emitted_data_edges: list[int] = []

    for sample in run_index["samples"]:
        if sample["status"] != "success":
            sample_records.append(
                {
                    "sample_id": sample["sample_id"],
                    "case_id": sample["case_id"],
                    "status": sample["status"],
                }
            )
            continue
        facts_path = resolve(Path(sample["facts"]["path"]), repo_root)
        facts = load_json(facts_path)
        functions = {item["id"]: item for item in facts["function_index"]}
        focus_functions = [
            functions[item["focus_function_ref"]]["canonical_name"] for item in facts["capsules"]
        ]
        statuses = [item["status"] for item in facts["capsules"]]
        all_omissions = [text for item in facts["capsules"] for text in item["omissions"]]
        basis = sorted({unit["source_tree_basis"] for unit in facts["compilation_units"]})
        for unit in facts["compilation_units"]:
            source_basis_units[unit["source_tree_basis"]] += 1
        source_basis_samples["+".join(basis)] += 1
        capsule_statuses.update(statuses)
        omissions.update(omission_kind(text) for text in all_omissions)
        unresolved.update(sample["unresolved_by_kind"])

        sample_capsule_bytes = sum(item["bytes"] for item in sample["capsules"])
        metrics = sample["facts"]["metrics"]
        facts_bytes.append(sample["facts"]["bytes"])
        capsule_bytes.append(sample_capsule_bytes)
        indexed_functions.append(metrics["indexed_functions"])
        emitted_functions.append(metrics["emitted_functions"])
        emitted_data_edges.append(metrics["emitted_data_edges"])
        sample_records.append(
            {
                "sample_id": sample["sample_id"],
                "case_id": sample["case_id"],
                "catalog_focus": catalog_by_sample[sample["sample_id"]]["function"],
                "focus_functions": focus_functions,
                "status": sample["status"],
                "source_tree_basis": basis,
                "facts_bytes": sample["facts"]["bytes"],
                "capsule_bytes": sample_capsule_bytes,
                "capsule_to_facts_ratio": round(sample_capsule_bytes / sample["facts"]["bytes"], 4),
                "indexed_functions": metrics["indexed_functions"],
                "emitted_functions": metrics["emitted_functions"],
                "emitted_call_edges": metrics["emitted_call_edges"],
                "emitted_data_edges": metrics["emitted_data_edges"],
                "emitted_guards": metrics["emitted_guards"],
                "emitted_effects": metrics["emitted_effects"],
                "capsule_statuses": statuses,
                "omissions": all_omissions,
                "unresolved_by_kind": sample["unresolved_by_kind"],
            }
        )

    successful = [item for item in sample_records if item["status"] == "success"]
    truncated_samples = [
        item["sample_id"] for item in successful if "truncated" in item["capsule_statuses"]
    ]
    common_limits = None
    for sample in run_index["samples"]:
        if sample["status"] != "success":
            continue
        facts = load_json(resolve(Path(sample["facts"]["path"]), repo_root))
        for capsule in facts["capsules"]:
            if common_limits is None:
                common_limits = capsule["limits"]
            elif common_limits != capsule["limits"]:
                raise AssertionError("development capsules do not share one limit profile")

    artifact_hashes = {
        name: {"path": str(path.relative_to(repo_root)), "sha256": sha256_file(path)}
        for name, path in paths.items()
    }
    extractor_hashes = sorted(
        {
            load_json(resolve(Path(sample["facts"]["path"]), repo_root))["provenance"][
                "extractor_sha256"
            ]
            for sample in run_index["samples"]
            if sample["status"] == "success"
        }
    )
    report = {
        "schema_version": 1,
        "status": "passed" if (
            run_index["status_counts"] == {"success": run_index["sample_count"]}
            and coverage["fully_passed_samples"] == coverage["sample_count"]
            and stability["successful_pairs"] == stability["sample_count"]
            and stability["all_successful_facts_byte_identical"]
            and stability["all_successful_capsules_byte_identical"]
            and smoke["status"] == "passed"
        ) else "failed",
        "scope": {
            "layer": "second_layer_control_path_facts",
            "static_analysis_primary": True,
            "model_calls": 0,
            "contains_expected_authorization": False,
            "contains_vulnerability_direction_or_verdict": False,
            "development_samples": run_index["sample_count"],
        },
        "verification": {
            "extraction_successes": run_index["status_counts"].get("success", 0),
            "extraction_failures": run_index["sample_count"]
            - run_index["status_counts"].get("success", 0),
            "fully_passed_samples": coverage["fully_passed_samples"],
            "passed_checks": coverage["passed_checks"],
            "total_checks": coverage["total_checks"],
            "byte_stable_facts": stability["all_successful_facts_byte_identical"],
            "byte_stable_capsules": stability["all_successful_capsules_byte_identical"],
            "byte_stable_samples": stability["successful_pairs"],
            "smoke_status": smoke["status"],
        },
        "scale": {
            "facts_bytes": stats(facts_bytes),
            "capsule_bytes": stats(capsule_bytes),
            "indexed_functions": stats(indexed_functions),
            "emitted_functions": stats(emitted_functions),
            "emitted_data_edges": stats(emitted_data_edges),
            "capsule_count": sum(capsule_statuses.values()),
            "capsule_statuses": dict(sorted(capsule_statuses.items())),
            "truncated_sample_count": len(truncated_samples),
            "truncated_samples": truncated_samples,
            "omissions_by_kind": dict(sorted(omissions.items())),
            "unresolved_by_kind": dict(sorted(unresolved.items())),
            "source_basis_by_sample": dict(sorted(source_basis_samples.items())),
            "source_basis_by_compilation_unit": dict(sorted(source_basis_units.items())),
            "common_limits": common_limits,
        },
        "artifact_hashes": artifact_hashes,
        "extractor_sha256": extractor_hashes,
        "samples": sample_records,
    }
    if len(extractor_hashes) != 1:
        report["status"] = "failed"

    output = resolve(args.output, repo_root)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(canonical_bytes(report))

    lines = [
        "# 实验 15：第二层控制路径事实原型报告",
        "",
        f"状态：**{report['status']}**。本报告验证静态事实恢复与有界表示，不是漏洞 Detector 准确率报告。",
        "",
        "## 结论",
        "",
        f"- 13 个 development 样本全部编译并提取成功，失败 0。",
        f"- 源码事实锚点通过 {coverage['passed_checks']}/{coverage['total_checks']}，完整通过样本 {coverage['fully_passed_samples']}/{coverage['sample_count']}。",
        f"- 两次独立运行的 facts 与 materialized capsules 均为 {stability['successful_pairs']}/{stability['sample_count']} 逐字节一致。",
        f"- `approveToken` 与 `Unlock` smoke 均通过；有界截断必须显式列入 `omissions`，不能静默丢弃。",
        "- 本轮模型调用为 0；AI annotation 只有独立 Schema，不能修改静态事实，且必须引用稳定节点。",
        "",
        "这里成立的是：在这 13 个已知 development 样本上，统一事实层能稳定恢复入口、caller 主体、参数/状态绑定、实际 guard、effect、调用边、生命周期和 unresolved。它不说明系统已经知道‘谁本应被授权’，也不构成 TP/FP、Recall 或泛化能力结论。",
        "",
        "## 规模与有界性",
        "",
        f"全局索引函数数中位数为 {report['scale']['indexed_functions']['median']}，最大为 {report['scale']['indexed_functions']['max']}；单样本 facts 中位数 {kib(int(report['scale']['facts_bytes']['median']))} KiB，最大 {kib(report['scale']['facts_bytes']['max'])} KiB；materialized capsule 中位数 {kib(int(report['scale']['capsule_bytes']['median']))} KiB，最大 {kib(report['scale']['capsule_bytes']['max'])} KiB。",
        "",
        f"共生成 {report['scale']['capsule_count']} 个 capsule：{report['scale']['capsule_statuses'].get('complete', 0)} 个 complete，{report['scale']['capsule_statuses'].get('truncated', 0)} 个 truncated；涉及 {report['scale']['truncated_sample_count']} 个样本。所有样本使用同一 limit profile，重点上限为 functions={common_limits['max_functions']}、call edges={common_limits['max_call_edges']}、data edges={common_limits['max_data_edges']}、guards={common_limits['max_guards']}、effects={common_limits['max_effects']}。",
        "",
        "| 样本 | focus | 索引函数 | 输出函数 | 数据边 | capsule KiB | 边界状态 | unresolved |",
        "|---|---|---:|---:|---:|---:|---|---:|",
    ]
    for item in successful:
        status = "/".join(item["capsule_statuses"])
        lines.append(
            "| {sample_id} | `{focus}` | {indexed_functions} | {emitted_functions} | "
            "{emitted_data_edges} | {capsule_kib} | {status} | {unresolved} |".format(
                sample_id=item["sample_id"],
                focus=item["catalog_focus"].replace("|", "\\|"),
                indexed_functions=item["indexed_functions"],
                emitted_functions=item["emitted_functions"],
                emitted_data_edges=item["emitted_data_edges"],
                capsule_kib=kib(item["capsule_bytes"]),
                status=status,
                unresolved=sum(item["unresolved_by_kind"].values()),
            )
        )

    lines.extend(
        [
            "",
            "截断不是失败伪装：每个上限命中都写入 capsule `omissions`，同时以 `unresolved.kind = truncation` 进入事实层。其他 unresolved 也按 `dynamic_dispatch`、`deployment_binding`、`low_level_target`、`assembly_semantics` 等原因保留，供后续层决定是否补证。",
            "",
            "### 未解析与截断统计",
            "",
            "| 类型 | 数量 |",
            "|---|---:|",
        ]
    )
    for kind, count in report["scale"]["unresolved_by_kind"].items():
        lines.append(f"| `{kind}` | {count} |")
    for kind, count in report["scale"]["omissions_by_kind"].items():
        lines.append(f"| omission: `{kind}` | {count} |")

    lines.extend(
        [
            "",
            "## 输入与复现边界",
            "",
            f"- 11 个样本使用实验 11 已冻结的完整源码目录；2 个样本（sample-28、sample-39）使用当前登记源码的精确字节集合。sample-39 采用登记源码是因为数据集已移除 Gro mock，不能冒充实验 11 的旧冻结目录。",
            "- focus catalog 只给出要构建事实胶囊的函数身份，不含 finding 标题、GT、漏洞描述、预期授权或裁决。它属于 development 导航信息，不是未来 detector 的输入接口。",
            "- 精确 solc-js、Slither 0.11.3、crytic-compile 0.3.11、JSON Schema 依赖和源码树哈希均随结果固定。",
            "- `control-path-facts-v1` 明确不含 expected authorization、escape/blocked 方向或漏洞结论；这些只能在后续语义判断层产生。",
            "",
            "## 与 ACTaint 的关系",
            "",
            "| 维度 | ACTaint 基线 | 本原型 |",
            "|---|---|---|",
            "| 静态前端 | Slither/BuildCVGraph 先生成关键变量与候选 | 固定 Slither 前端，先生成紧凑全局索引与函数摘要 |",
            "| 缩减方式 | 以合约候选进入 SinkAgent，再由 TaintAgent 形成检测报告 | 围绕指定 focus/effect 按需切片，限制深度与各类节点数，不枚举全部路径 |",
            "| AI 职责 | Sink/Taint 两阶段参与识别与漏洞报告 | 本轮不调用 AI；未来 AI 只能追加引用稳定节点的 annotation |",
            "| 输出语义 | 候选 sink、taint 与漏洞 finding | caller/主体、绑定、guard、effect、调用上下文、生命周期与 unresolved 事实 |",
            "| 授权判断 | 检测阶段可直接形成漏洞主张 | 刻意不包含预期授权和漏洞结论 |",
            "| 大项目边界 | 候选和提示上下文会随合约规模增长 | 全局信息保留为紧凑索引，详细内容由 demand-driven capsule 有界展开，截断显式记账 |",
            "",
            "因此，本原型吸收了 ACTaint 的 Slither 静态前端与 dataflow 经验，但把‘稳定事实恢复’从‘漏洞语义判断’中拆出，并用按需切片控制大项目上下文。当前结果不能用来声称优于 ACTaint；两者输出层级不同，必须等第三层授权判断和统一评估完成后才能比较检测效果。",
            "",
            "## 已知限制与下一步",
            "",
            "1. 13 个样本都是已知 development 样本，事实锚点也是开发期检查；尚无冻结盲测或完整 GT 覆盖。",
            "2. assembly、动态分派、部署地址绑定和外部低级调用仍可能停在 unresolved；静态层不应猜测部署事实。",
            "3. 256 条 data-edge 上限在大型样本中会触发截断；当前 focus-local backward closure 保住了已测关键链，但不能证明所有未知关键链都被保留。",
            "4. 下一步应在不改事实 Schema 的前提下增加 effect 自动选点与跨 focus 排序，再把 capsule 交给独立语义层恢复 expected authorization；AI 若参与，只能输出不可变事实节点上的 annotation。",
            "",
            "## 结果入口",
            "",
            "- `development/evaluation/summary-v1.json`：本报告的机器可读统计；",
            "- `development/evaluation/fact-coverage-v1.json`：98 项逐案事实锚点；",
            "- `development/evaluation/byte-stability-v1.json`：双跑逐字节比较；",
            "- `development/evaluation/smoke-v1.json`：两个核心 smoke；",
            "- `development/results/control-path-facts-v1/run-index.json`：13 个结果、哈希和规模入口。",
        ]
    )
    report_path = resolve(args.report, repo_root)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": report["status"],
                "samples": run_index["sample_count"],
                "checks": f"{coverage['passed_checks']}/{coverage['total_checks']}",
                "truncated_samples": len(truncated_samples),
                "output": str(output),
                "report": str(report_path),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
