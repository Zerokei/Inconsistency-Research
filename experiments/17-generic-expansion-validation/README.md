# 实验 17：通用扩张规则的全余集验证

状态：已完成。最终报告见 [REPORT.md](REPORT.md)。

## 2026-11-12 四个基础设施失败重测

原实验 17 的四个失败及 87/91 汇总保持冻结。版本化重测使用 [infrastructure-retest-plan-index-v1.json](plans/infrastructure-retest-plan-index-v1.json)：AnySwap 和 Yield 绑定 Solidity 官方的真实 `0.8.1+commit.df193b15`，PoolTogether 复用已修复上下文的 `sample-071-plan-v2`，Wallet 使用规范化后的 0.4.17 登记源码与 `sample-088-plan-v2`。Yield 的四个 `target_scope` 仅依赖段被逐字节传入并验证，参与编译但不作为检测目标。

启动环境错误的首轮失败完整保留；修正后的 [infrastructure-retest-v2](results/infrastructure-retest-v2/run-index.json) 为 4/4 成功。按当前登记源码重新绑定的 17 个锚点，baseline 单 capsule 覆盖 15/17，冻结 evidence-lane v3 覆盖 17/17，portfolio 覆盖 17/17、4/4 案例完整。完整哈希、失败链和验证入口见 [infrastructure-retest-manifest-v1.json](infrastructure-retest-manifest-v1.json)。该结果只说明已知 focus 下的静态证据保留，不回算原实验指标，也不是 Detector recall。

## 2026-11-11 PoolTogether H-02 上下文修复

实验 17/18 的历史输入、失败和汇总保持冻结。后完成审计发现 `sample-071` 的两个 Relayer 编译单元仍引用缺少完整 PRB Math import closure 的旧上下文。当前用于后续复用的单案计划已切换为 [sample-071-plan-v2.json](plans/sample-071-plan-v2.json)，切换记录见 [context-repair-plan-index-v1.json](plans/context-repair-plan-index-v1.json)。

相同提取器和相同 focus 下，三个编译单元现已全部成功。基础 v2 capsule 覆盖 3/5 个登记锚点；叠加实验 18 已冻结的 evidence-lane v3 后，单个 lane capsule 与 capsule union 均覆盖 5/5。完整凭据见 [context-repair-manifest-v1.json](context-repair-manifest-v1.json)。这是单案基础设施修复，不回算或覆盖原 91 案实验指标。

本实验冻结实验 16 的 v2 扩张规则，使用当前固定 registry 中未参与实验 16 的全部 91 个纳入 GT case 做扩展验证。91 条不是结果导向抽样，而是 117 条纳入案例减去原 26 条后的完整余集；每案失败均保留在分母。

验证范围严格限定为：给定中性源码 focus 后，通用扩张是否保留 `source_checked` GT 所需的登记源码证据。自动 focus 发现、expected authorization、漏洞结论和 Detector recall 不在本实验范围。

设计见 [design/protocol.md](design/protocol.md)。

最终结论：规则级通用性审计与 case-ID 变形测试通过，但普遍证据充分性不通过。完整余集 91 条中 87 条成功提取；缺口人工复核后 78/91 案例证据完整，9 个成功提取案例仍缺 12 个 witness 必需锚点，另有 4 个环境/编译失败。失败主要来自统一预算与排序截断，不应再用专案补边修复。
