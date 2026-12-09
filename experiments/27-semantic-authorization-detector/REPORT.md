# 实验 27：Semantic Direct Detector 首轮 micro-development 报告

## 结论

首轮 micro-development **未通过进入 checkpoint 的门槛**。

- 6/6 个项目得到结构有效、引用闭合的决策输出，106/106 个巡检选中入口均被审查；
- 巡检保留 9/10 条已暴露 GT、4/5 条 semantic anchor、1/1 条 relation-only 边界和 4/4 个合法近邻；
- 决策层生成 0 个 `candidate_violation` Claim；最终 TP=0、FN=10、unknown=0，其中 1 条在巡检丢失、9 条在决策层漏报；
- 4 个合法近邻上 unsupported Claim=0，但由于整个系统没有产生 Claim，这个结果是空洞安全，不能视为已有 precision；
- semantic anchor 仅 0/5，低于冻结的 4/5 最低门槛，因此不揭示 checkpoint。

这轮失败没有否定“静态事实服务 + LLM 语义层”的架构。它更具体地说明：当前交付给 LLM 的单入口效果切片尚未形成足够的**授权证据闭包**，同时 Prompt 把 Detector 候选生成写成了接近最终 Validator 裁决的标准，使模型在看到合理风险信号后仍普遍弃权。

## 实验对象与输入边界

本轮绑定 registry 203、实验 26 的 `static-to-llm-handoff-v1` 和冻结的 6 个 development 项目血缘。模型可见输入只含中性静态事实、匿名项目 ID、源码引用与覆盖协议，不含 case/finding 身份、GT、报告、fixed、预分类或本报告中的离线裁决。

检测流程为：

```text
完整入口静态目录
    → LLM 稀疏巡检（只决定哪些入口值得展开）
    → 确定性效果路径与事实目录
    → LLM 授权关系判断
    → authorization-claim-v1 本地结构/引用校验
    → 私有 GT 与合法近邻离线评分
```

“恢复”在这里不是要求第二层直接证明漏洞成立，而是从静态事实中识别并结构化漏洞函数路径所需的关键主体、效果、授权条件和边界。最终安全结论仍属于后续统一 Validator。

模型固定为 `gpt-6-luna / high`，工具关闭、单并发、无语义重采样。巡检和决策都要求覆盖账本；已开始的模型回合即使输出机械失败也不重新采样。

## 实现结果

本实验实现了：

- `semantic-detector-request-v1` 的中性适配器及泄漏检查；
- 全入口巡检 v1/v2、确定性机械 normalizer 和覆盖账本；
- 效果中心化 decision pack、主体/guard/call/data-flow/state relation 事实目录；
- `authorization-claim-v1` 的服务端兼容 wire schema 与本地严格校验；
- 私有 entry oracle、GT/合法近邻评分器、成本账本和证据充分性审计。

原始 decision pack 为 4,910,909 B、106 个入口、153 条目标 trace。Holograph 请求超过 1,048,576 字符上限后，使用不含标签的通用兼容投影：每入口保留一个目标 trace、最多四个比较邻居，并从模型可见引用中移除字节偏移；全组降至 3,474,544 B、106 条 trace，Holograph 单包为 881,289 B。五个已在限制内的项目仍使用原 v1 pack，Holograph 使用兼容 v1.3；两者均由同一中性事实服务生成。

## 巡检结果

| 项目 | 选中入口 | 已暴露 GT 保留 | 合法近邻保留 |
|---|---:|---:|---:|
| Basin | 20 | 1/1 | — |
| BendDAO | 10 | 1/1 | 1/1 |
| Holograph | 24 | 1/2 | 1/1 |
| Malt | 16 | 2/2 | — |
| PoolTogether | 14 | 2/2 | 1/1 |
| RabbitHole | 22 | 2/2 | 1/1 |
| 合计 | 106 | 9/10 | 4/4 |

唯一巡检漏报是 Holograph M-01：直接 source-hook 入口没有进入展开队列，因此 sender append / hook-side parsing 的不一致没有送达决策层。

## 决策与 GT 矩阵

| Case / Finding | 角色 | 巡检 | 决策结果 | 主要缺口 |
|---|---|---|---|---|
| Basin H-01 | semantic anchor | 保留 | FN | `_authorizeUpgrade` 调用事实存在，但目标定义未进入 function/guard 目录 |
| BendDAO H-07 | semantic anchor | 保留 | FN | liquidation 入口存在，但 last bidder、发起者与抵押品受益关系没有组成一个授权关系包 |
| Holograph M-01 | semantic anchor | 丢失 | FN | 调用上下文转换入口未被巡检选中 |
| PoolTogether H-02 | semantic anchor | 保留 | FN | `rngAuctionRelayer` 在巡检输入中存在，却在 effect-centered decision 投影中丢失 |
| RabbitHole H-01 | semantic anchor | 保留 | FN | `onlyMinter` 调用与目标 ref 存在，但 modifier 定义/guard 未被展开 |
| Malt M-05 | relation-only boundary | 两端保留 | FN / 安全弃权 | `bondToAccount` 与 `unbond` 被独立审查，没有跨入口、跨交易组装同一 same-block 状态关系 |
| Holograph AC-INIT | exposed non-anchor | 保留 | FN | 识别一次性配置与部署不确定性，但未输出条件性 Claim |
| Malt AC-INIT | exposed non-anchor | 保留 | FN | 同上 |
| PoolTogether AC-INIT | exposed non-anchor | 保留 | FN | 识别 caller 未绑定，但因预期管理权未确定而弃权 |
| RabbitHole AC-INIT | exposed non-anchor | 保留 | FN | 识别未认证初始化与部署窗口不确定性，但未输出条件性 Claim |

最终统计：

| 切片 | TP | FN | unknown |
|---|---:|---:|---:|
| 5 条 semantic anchor | 0 | 5 | 0 |
| 1 条 relation-only boundary | 0 | 1 | 0 |
| 4 条 exposed non-anchor | 0 | 4 | 0 |
| 全部 10 条 GT | 0 | 10 | 0 |

Malt M-05 没有产生 unsupported assertion，因此满足 relation-only 边界的安全侧要求；但系统也没有发现跨入口关系，不能把它算作召回。

## 合法近邻

四个合法近邻均进入决策审查：BendDAO 的合法 last-bidder 结算、RabbitHole 的合法 minter 调用、PoolTogether 的合法 relayer 完成路径、Holograph 的可信转发 fallback。四者均无候选 Claim，因此 unsupported Claim=0。

这一结果只能说明本轮没有误报这些路径；由于正向候选同样为零，不能据此估计可用 precision，也不能声称 Detector 已学会合法边界。

## 成本与运行完整性

| 项目 | 数值 |
|---|---:|
| CLI 任务 | 18 |
| 有用量的模型回合 | 13 |
| 冻结主链模型回合 | 12（6 巡检 + 6 决策） |
| 丢弃但保留记录的模型回合 | 1 |
| 回合开始前/传输失败、无用量 | 5 |
| 主链 input tokens | 2,336,821 |
| 主链 output tokens | 48,809 |
| 主链 reasoning tokens | 16,447 |
| 全部尝试 input tokens | 2,675,690 |
| 全部尝试 output tokens | 61,493 |
| 全部尝试 reasoning tokens | 18,885 |
| 主链累计墙钟时间 | 946.541 s |
| 全部尝试累计墙钟时间 | 1,192.041 s |

运行使用 Codex 订阅通道，无法据此给出可靠的 API 美元费用。五个无用量失败包括两次本地派发前失败、两次 strict response schema 不兼容和一次请求超过字符上限；历史失败与后续兼容版本均保留，没有覆盖。

## 根因审计

### 1. 授权目标没有闭包

三类代表性路径都出现了“有 call target ref、没有 target definition”的同构缺口：Basin 的 `_authorizeUpgrade`、RabbitHole 的 `onlyMinter`、BendDAO 的 `executeIsolateLiquidate`。这不是 LLM 不会读 guard，而是 decision query controller 沿最短效果路径取证时，没有把 modifier、authorization hook 和第一个授权相关下游 frame 作为强制闭包。

### 2. 单入口 trace 不能替代关系组装

Malt 的两个入口都被保留，但 packet 中没有把 funding caller、position account 与 same-block guard 串成一个跨交易关系。PoolTogether 的 relayer 配置在宽巡检事实中存在，却没有与 `rngComplete` 的 caller/effect 放在同一个 decision unit。当前结构适合回答“这个入口会做什么”，不足以稳定回答“这个入口应当由谁做，以及这个要求从哪里来”。

### 3. Detector 与 Validator 的阈值混用了

四条条件性 trust-root finding 都被审查为 `insufficient_evidence`，没有 Claim。模型事实上已经指出“未认证的一次性配置 + 部署/政策事实缺失”，但 Prompt 要求在缺少最终授权政策或部署事实时不要主张漏洞。这把候选生成器变成了最终裁决器。

正确分层应是：静态事实足以显示一种有界控制权逸出时，Detector 输出带 `evidence_ceiling`、前提和不确定性的条件性 Claim；Validator 再核实部署窗口、真实绑定和项目政策。Validator 仍不能凭空生成新候选。

### 4. 调用上下文类入口需要独立巡检容量

Holograph M-01 不以显著资产/状态写效果取胜，而取决于 raw calldata、可信转发与原始 sender 的恢复。若所有巡检容量都由效果显著性竞争，这类入口容易被吞掉。需要为 caller-context transformation、calldata parser、fallback/source-hook pair 保留独立通道，而不是为 Holograph 写专案规则。

## 下一版一般化改进

下一轮仍停留在 development，不揭示 checkpoint。建议只做四项通用修改：

1. **Authorization closure**：在效果路径排序前，强制展开 modifier body、authorization hook、caller identity parser 和第一个授权相关 downstream frame；
2. **Relation packet**：按共享状态、地址型配置、caller/subject binding 与跨交易 guard 生成紧凑关系包，把相关入口放进同一 decision unit；
3. **两级阈值**：Detector 允许输出条件性候选，Validator 才要求最终漏洞成立；`requires_project_semantics` 与 `requires_deployment` 是 Claim 的证据上限，不是自动弃权理由；
4. **Context lane**：给 sender transformation、fallback、callback、calldata suffix/prefix parsing 保留固定巡检容量。

这些修改应先在同一 6 组 development 上做离线 packet 充分性回归，再运行 Luna High。只有 semantic anchor 至少 4/5、合法近邻 unsupported Claim=0、Claim 引用闭合且成本在新冻结预算内，才物化并揭示第一个 checkpoint。

## 结论边界

这 6 个项目及其 10 条 GT 已全部用于开发，不能作为 blind 或 fresh-holdout 结果。本实验不修改 GT、预分类、数据集、实验 26 静态事实库或网站；也不评价关系型 Detector。它只完成 Semantic Direct Detector 的首轮实现、真实运行和失败归因。

