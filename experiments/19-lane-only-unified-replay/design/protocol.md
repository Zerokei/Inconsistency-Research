# 实验协议

## 研究问题

冻结实验 18 的 lane v3 后，不使用 baseline 并集，在全部 117 个案例上统一运行时，静态证据保留率、案例完整率和数据量如何？

## 固定样本

- 实验 16 的 26 个案例、99 个 required anchors；
- 实验 17 的完整 91 案余集、经冻结裁决后的 320 个 effective anchors；
- 总计 117 案、419 个锚点；
- 实验 17 原四个基础设施失败使用 2026-11-12 已版本化修复的 active plan；其余计划保持原样。

案例及锚点均只用于运行选择与事后评估。Oracle、finding 描述、分类、报告和锚点行号不进入提取器。

## 冻结实现

- lane 算法：实验 18 `extract_evidence_lanes_v3.py`；
- target-scope 适配：实验 17 `extract_infrastructure_retest.py`；
- lane 配置：实验 18 `evidence-lanes-v1.json`；
- capsule 物化：实验 16 `materialize_capsule_v2.py`；
- 只物化 lane capsules，不物化 baseline capsules；
- 不因本次结果修改 lane 排序、配额、闭包、编译计划或锚点。

## 指标

- 编译/提取成功案例数；
- 必需锚点覆盖数与完整案例数；
- 按实验 16 / 实验 17 cohort 分列结果；
- lane capsule 每案合计和最大单 capsule 的字节分布；
- facts 字节分布；
- 未解析边界按 kind 汇总；
- 每案缺失锚点清单。

## 解释边界

本实验继续使用已知、中性的源码 focus。覆盖表示静态证据保留，不表示自动候选发现、授权语义恢复、漏洞结论、precision 或 recall。实验 16 的 26 案和实验 18 的规则开发均非严格未见数据；本实验是统一工程基线，不是盲测泛化实验。

