# 实验 16：GT 证据充分性审计与定向优化

状态：已完成。最终报告见 [REPORT.md](REPORT.md)。

本实验回答两个严格分离的问题：

1. 实验 15 冻结的 `control-path-facts-v1` 与 materialized capsule 是否已经包含逐案 GT 所需的源码证据；
2. 若不足，缺口属于事实提取、切片、预算、跨单元绑定还是源码证据上限，能否通过不使用 GT 标签的通用规则修复。

实验不修改数据集、GT、分类或实验 15 的保存结果。GT、报告和评估参考只用于构建 Oracle；待审计事实仍只由 buggy 源码与中性 focus 产生。

## 固定样本

- development：`sample-27..39`，复用实验 15 已保存的 13 条事实；
- representation validation：`sample-40..52`，使用与实验 15 相同的静态前端、限制和 source-only 输入首次运行；
- 样本身份来自实验 15 已冻结的 `selection/additional-26-v1.json`。

## 审计层级

- `index_coverage`：全局函数索引是否至少定位到 Oracle 源码锚点；
- `facts_coverage`：完整 facts 中是否存在锚点所需的 guard、effect、call、dataflow、lifecycle 或 unresolved 事实；
- `capsule_coverage`：交给后续语义层的 capsule 是否仍保留这些事实；
- `connectivity`：所需证据能否通过调用、数据或共享状态关系组成 witness，而非孤立片段；
- `evidence_ceiling`：部署、重建源码、项目规范或输入外文件造成的上限。

首次 validation 结果保持冻结。任何优化写入 `optimized/`，不得覆盖 `baseline/`。

## 最终结果

- 基线：70/99 必需锚点，10/26 案例证据完整；
- v2：facts 与 materialized capsule 均为 99/99 锚点、26/26 案例证据完整；
- v2 关系：19/26 confirmed static connectivity，25/26 在允许 source-compatible dispatch candidate 后连通；
- Behodler M-13 的证据完整，但跨交易“同一 proposal 实例”绑定尚未结构化；
- 两次 26 条完整运行的 facts 与 capsules 全部逐字节一致；
- 本实验模型调用为 0，`semantic_recovery` 未运行。

v2 capsule 中位约 720,866 bytes，说明当前表示已经能承载 GT 证据，但尚未达到适合直接交给 LLM 的最小输入。下一阶段应以 99/99 不回退为约束做压缩与第三层语义恢复，不能把本实验结果当作 Detector recall。

结果入口：

- [最终报告](REPORT.md)
- [机器汇总](evaluation/summary-v1.json)
- [逐案矩阵](evaluation/case-matrix-v1.json)
- [v2 witness 审计](optimized/evaluation/witness-coverage-v2.json)
- [双跑稳定性](optimized/evaluation/byte-stability-v2.json)

保存结果核验：

```bash
UV_CACHE_DIR=/private/tmp/uv-cache-exp16 \
uv run --offline --no-project python \
  experiments/16-gt-evidence-sufficiency-audit/tools/verify_saved_results.py
```

