# 实验 12：关系型授权检测器

本实验开发一个面向智能合约授权关系不一致的检测器，并使用五个已知项目组作开发回归：MIMO、Maia DAO、TraitForge、Yield、Connext。五组共 7 个案例身份、8 条 canonical GT。它们已经参与方法设计，因此只是 development smoke/regression set，不是盲测集。

## 冻结基线

`candidates-v2 + policy-v1 + detect-v10 + gpt-6-luna/high` 自 2026-11-06 起冻结为 **Quick-5 development regression baseline**。现有 prompt、请求、响应、裁决、结果和内容哈希不得覆盖或回写；后续规则、候选器或模型配置调整必须另存新版本和运行身份。

该基线的 8/8 只表示已知开发案例回归通过，不构成未知项目、未知命名或未知漏洞家族上的泛化结果。后续不得继续根据 Quick-5 的结果调节本基线，再把同一集合上的指标表述为独立验证；泛化能力须由冻结之后建立的盲测集评估。

检测器由一个零模型静态导航层和两个 Luna 阶段组成：

1. `static_screen`：从冻结源码中高召回筛选身份比较、caller-selected payer、ERC721 主体、owner/allowed-caller、CREATE2 和跨调用等关系候选；候选不是漏洞结论。
2. `policy`：读取完整登记源码和中性范围信息，恢复主体、资源、操作、guard、跨调用身份与正常业务路径。
3. `detect`：仅基于源码、静态候选和第一阶段关系模型，检查身份存在性、路径 gate 覆盖、domain binding、caller/owner/operator 错位、授权沿调用链连续性、资产付款人/受益人绑定，以及跨交易工作流抢占。

`detect-v6` 起，结构化输出必须对每个静态候选给出且只给出一次 `supported_candidate`、`rejected` 或 `unresolved` 结论。执行器会拒绝漏项、重复项以及没有对应 finding 的 supported 结论；这只保证分析覆盖，不把静态候选直接升级为漏洞。

评估信息与检测输入隔离。`evaluation/quickset-v1.json`、案例 description、原审计报告、ACTaint 输出、fixed 差异都不会传给检测模型。额外发现不会因为不在 GT 中自动判为 FP。

## 入口

```sh
UV_CACHE_DIR=/private/tmp/ac12-uv-cache uv run --offline --no-cache python experiments/12-relational-authorization/tools/prepare.py
UV_CACHE_DIR=/private/tmp/ac12-uv-cache uv run --offline --no-cache pytest -q experiments/12-relational-authorization/tests
UV_CACHE_DIR=/private/tmp/ac12-uv-cache uv run --offline --no-cache python experiments/12-relational-authorization/tools/run.py prepare
```

`run.py run --sample <sample_id>` 会使用冻结请求启动 Codex 订阅模型。已有成功请求会被复用而不会重复计费；每个新任务不自动重试，失败、拒绝、超时和用量都保留。当前模型、推理强度和总任务预算见 `manifest.json`。

主检测模型固定为 `gpt-6-luna / high`，与 ACTaint 本轮使用的 LLM 能力对齐。其他模型产生的开发或失败记录不进入主检测指标。

## 最终开发回归结果

冻结的最终统一版本为 `static_screen candidates-v2 + policy-v1 + detect-v10`。五组均使用 `gpt-6-luna / high`、关闭工具、零自动重试。按 canonical GT 去重后：

- 8 TP / 0 FN / 0 unknown；
- 11 条函数级报告，其中 2 条为尚未并入 GT 的条件性额外发现，0 条经确认 FP；
- 五组已知负控均保持；
- 最终五次 policy 与五次 detect 的保存用量为 677,873 input tokens、62,313 output tokens，其中 reasoning output 为 10,976；
- Maia H-02 有一条冗余源码摘录的行范围不完全匹配，其他引用仍完整支持调用链；该诊断不改变语义归因，并保留在评估结果中。

这是已知案例参与设计后的开发回归，不是独立盲测，也不能外推为未知项目上的 100% recall。最终汇总见 `results/aggregates/final-v10-luna1-complete.json`，每组原始输出、裁决、引用诊断和内容哈希均可从该文件追溯。

## 计数口径

- TP/FN 以 canonical GT 身份计数，同一 GT 多次报告只计一个 TP。
- 同根重复报告另记重复率，不增加 TP。
- 已知负控按独立错误主张计；整份合约不因此成为 clean negative。
- 检测失败或评估未完成单列为 unknown，不伪计 0 finding 或 FN。
- Yield 的四段 dependency-only Mock 保留编译与调用上下文，但不能独立产生报告。

