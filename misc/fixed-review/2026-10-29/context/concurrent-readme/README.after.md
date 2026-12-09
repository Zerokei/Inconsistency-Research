# 漏洞案例数据集

这里只维护一套案例。`test_cases/` 保存实验案例，`excluded_cases/` 保存排除案例；目录成员关系表示纳入或排除，不另设状态文件。

```text
datasets/
├── ac_categories.json
├── manifest.json
├── test_cases/<case_id>/
│   ├── description/
│   │   ├── case.json
│   │   ├── index.html
│   │   └── assets/
│   ├── buggy/
│   └── fixed/
└── excluded_cases/<case_id>/
    ├── description/
    ├── buggy/
    └── fixed/
```

- `case.json`：各案共有的身份、来源和源码登记元数据，并包含有 schema 的 `fixed_version` 和 `evaluation_reference`。后者是 Judge 专用事实参考的唯一维护入口，包含 finding 描述、源码范围、行级位置、证据和审核状态；不承载完整案例分析。原始编号、候选合并、地址更正及原始记录保存在来源元数据中，不再独立维护 `finding_ref`。
- `index.html`：完整漏洞详情、分类或排除理由、逐标签说明、源码注释、操作对照、修复建议、来源引用和复核记录。
- `assets/`：HTML 使用的图片、PoC 和必要附件；网页预览截图不充当漏洞证据。
- `buggy/`：已登记的漏洞版本源码。重建代码、报告摘录和公开复现的来源性质仍显式记录，不能当作项目完整原始实现。
- `fixed/`：保存已核验、可追溯到准确版本的真实修复源码；未找到或尚未核验的案例保持为空。当前只搜集测试案例，排除案例暂不处理。详情里的修复代码示例不能自动作为已核验的完整 fixed 版本。
- 修复来源与核验：`description/case.json` 的 `fixed_version` 记录来源、准确 commit 或链上版本、文件哈希、核验依据及限制，详情 HTML 展示相应说明；`manifest.json` 用独立的 `fixed_source_files` 登记修复文件，默认检测输入仍只读取原有 buggy 源码。修复本 finding 不代表合约整体安全。
- `ac_categories.json`：以分类英文名称为第一层，保存定义、稳定分类 ID、中文名称及以 `case_id` 索引的手工分类结果；多标签案例不重复计数。
- `manifest.json`：当前数据的机器清单及哈希。新实验保存该文件的固定快照，避免分类后续变化影响实验可复核性。

用于 Judge 的专用 GT 字段已按 [Evaluation Reference 制定规范](../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md) 实现工作台导入、源码证据校验、HTML 展示和 manifest 哈希登记。全部 120 个 `test_cases` 已各保存一条原 finding 的参考：106 条 `source_checked`、8 条 `disputed`、6 条 `insufficient_evidence`。本轮核验均由 agent 完成，人工复核为 0 条；争议和证据不足项保留为未就绪状态。源码/分类不变；完整制定记录见工作台的 `evaluation-reference-runs/20261029-v1/`。

Judge v7 已接入新字段，v1–v6 的冻结输入、裁决和分母仍保持原样。v7 在 prepare 时显式固定可接受的审核状态，当前仅允许 `source_checked`、`human_reviewed`；对 detector 实际输入进行路径和 SHA-256 绑定，并冻结 manifest、case JSON、引用证据及源码。只把 `judge_projection()` 中的白名单事实送入模型。部分未就绪参考会单列；它们不记 FN、FP 或额外发现，案例级 recall/precision 留空并暂停额外漏洞分析。所有参考未就绪时不调用模型。adapter 的 120 条 smoke 是合成输入验证，不代表 120 个合约已经过 ACTaint 检测或编译。

当前共 170 个案例：120 个测试案例、50 个排除案例。排除案例中 17 个缺少漏洞实现的原始 Solidity；排除不等于源码安全，也不能直接用作干净负例。

工具与网页代码位于 [数据工作台](../misc/dataset-workbench/README.md)。默认检测输入读取器：

```sh
PYTHONPATH=experiments/_shared uv run --offline python -m src.detection.curated
```

只读审计全部案例可加 `--all-statuses`。输入只使用 manifest 登记的源码与中性上下文，分类标签、理由、证据和报告不进入检测输入。

历史实验、旧 V1 登记及旧来源路径保持原字节，通过[冻结归档和迁移记录](../misc/planning/datasets-flat-2026-10-29/README.md)追溯，不恢复常驻 `raw/` 或 `curated/`。
