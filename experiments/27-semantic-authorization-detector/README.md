# 实验 27：Semantic Direct Detector 首轮 micro-development

本实验承接实验 26 的中性静态事实服务，冻结 Portfolio 的三项接口，并实现、运行第一个独立 Detector：`semantic-direct-v1`。

最终结果见 [REPORT.md](REPORT.md)：6/6 项目得到有效决策输出，巡检保留 9/10 条已暴露 GT，但决策层生成 0 个候选 Claim；最终 TP=0、FN=10、unknown=0，semantic anchor 为 0/5，未通过 4/5 最低门槛，不进入 checkpoint。

## 架构

```text
静态事实服务 ──> Semantic Detector ──┐
                                     ├──> 统一 Claim ──> 后续验证、去重与报告
静态事实服务 ──> Relational Detector ─┘
```

两个 Detector 独立运行；本实验只实现 Semantic Detector。任一 Detector 未发现问题，都不能否定另一个 Detector 的候选。它们只共享实验 26 的中性事实服务和 `authorization-claim-v1` 输出契约。

## 冻结接口与数据

- [接口协议](design/interfaces.md)：`semantic-detector-request-v1`、`relational-detector-request-v1`、`authorization-claim-v1`；
- [开发/测试协议](design/evaluation-protocol.md)：development、checkpoint、final locked test 的分离；
- [micro-development-v1](selection/micro-development-v1.json)：6 个项目血缘、5 条 semantic anchor、1 条 relation-only 边界、同案全部 10 条已暴露 GT、4 个合法近邻；
- registry 203 与实验 26 `static-to-llm-handoff-v1` 固定快照。

预分类只用于分层抽样和离线切片，不进入模型输入。模型可见请求不含 case/finding 身份、GT、报告、fixed 或项目分类。

## 已实现内容

- 中性 triage 请求适配器、覆盖账本和泄漏检查；
- sparse triage、机械 normalizer 与私有 entry oracle；
- effect-centered decision pack 与兼容字符上限的 v1.3 投影；
- `gpt-6-luna / high`、工具关闭、单并发、零语义重试的 runner；
- `authorization-claim-v1` 服务端 wire schema、本地严格校验与引用闭合；
- GT/合法近邻评分、成本账本和私有证据充分性审计。

关键离线结果：

- [triage evaluation](evaluation/triage-evaluation-v1.json)
- [decision evaluation](evaluation/decision-evaluation-v1.json)
- [evidence sufficiency audit](evaluation/evidence-sufficiency-audit-v1.json)
- [最终报告](REPORT.md)

## 当前判断

首轮失败主要来自四个通用问题：授权 hook/modifier/downstream target 没有形成闭包；跨入口/跨交易关系没有组装；Detector 候选阈值与 Validator 最终裁决阈值混用；caller-context transformation 入口缺少独立巡检容量。

下一轮仍属于同一 development 历史。修复上述一般能力、在合法近邻上回归，并重新通过 micro 门槛之前，不揭示 checkpoint。

