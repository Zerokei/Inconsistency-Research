# 设计

## 研究问题

实验 48 在 14 条 ACTaint 漏报上严格命中 9 条，但样本量不足。本实验在不改模型、Prompt
和两阶段协议的前提下，增加 18 条不同的 ACTaint 漏报，回答：

1. 人工聚焦带来的效果能否扩展到更多授权机制？
2. finding 的 Sink 覆盖与严格 TP 是否保持？
3. 在 10 条新的合法近邻上，误报和弃权是否恶化？

## 新增样本

- finding 18 条：Curves H-05、Lybra H3、Ethena M-01、Vader M-01、Axelar M-06、
  BGeoToken V-1、JPEG’d M-09、MIMO H-02、Lens M-08、Olas H-02、Revert Lend H-04、
  Basin H-01、Rubicon M-31、Lens M-04、Decent Bridge M-02、TraitForge M17、
  Tapioca H-19、Behodler M-13；
- legal control 10 条：同批项目中源码可定位的真实 guard、正常入口或合法路径；
- dynamic-payload root finding：0。

这 18 条曾用于 IR 表示验收，不是新的漏洞盲测；但没有进入实验 48 的两阶段运行。

## 固定协议

- `gpt-6-luna / high`；
- 复用实验 47/48 的 common、Sink、Taint Prompt 与输出 Schema；
- 每条一个 Sink 回合；Sink 宽出后一个 Taint 回合；
- 无工具、单并发、零语义重试；
- 仅 `turn_started=false` 的传输失败允许一次字节一致重试；
- 人工 focus 原因、案例身份、GT、报告、fixed 和预期 verdict 不进入模型输入。

## 评价

新增 18 finding 独立统计，并与实验 48 聚合为 32 finding。严格 TP 必须匹配 GT 机制，
额外漏洞不自动计 TP。合法对照按 TN / abstain / FP 统计。

扩展门槛在首个模型回合前冻结：

- 新增 finding Sink 目标覆盖至少 17/18；
- 新增 finding 严格 TP 至少 10/18；
- 新增合法对照 FP 不超过 2/10；
- 聚合 32 finding 严格 TP 至少 19/32；
- 所有输入与源码锚点通过零模型完整性和标签隔离审计。

本实验通过也只证明 perfect-organizer upper bound 扩展成立。
