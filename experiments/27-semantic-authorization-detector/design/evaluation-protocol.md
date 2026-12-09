# Development、Checkpoint 与 Final Test 协议

## 为什么不是简单二分

如果查看“测试集”的逐案结果并据此继续修改系统，该集合已经参与开发，不能继续充当独立测试。因此本实验采用三层协议：

| 分区 | 能否查看逐案答案 | 能否据此迭代 | 结果用途 |
|---|---:|---:|---|
| development | 是 | 是 | 快速开发与回归 |
| checkpoint | 首次运行后才可 | 是，但揭示批次永久转为开发历史 | 决定是否扩大、停止或重构 |
| final locked test | 仅冻结版本的一次评估 | 否 | 内部锁定效果估计 |

若 final test 结果促使修改 Detector，修改后的版本必须等待新的、此前未揭示的数据；不能在同一 final test 上循环并仍报告为独立结果。

## 数据宇宙与分组

- 数据绑定：registry 203 的 `datasets/manifest.json` 和当前 `semantic-preclassification.json`。
- 正向语义宇宙：primary 属于五个现有语义关系的记录；这些标签只用于抽样与离线切片统计。
- `relation_only`：作为路线边界，不给 Semantic Detector 设置强制召回；正确 Claim 可计跨路线发现，unsupported Claim 计错误。
- 合法近邻：只使用已人工确认的具体路径，不能把整个 buggy 项目当作 clean negative。
- 分组键：对 classified 案例建立并查集；项目名相同或任意登记源码 SHA-256 相同即合并。多标签记录、同案 GT 和同组案例不得跨分区。

## Micro-development v1

首轮固定 6 个组：Basin、BendDAO、RabbitHole、PoolTogether Draw Auction、Holograph、Malt。选择依据同时覆盖：

- 五种现有语义预分类各一个锚点；
- 一个 `relation_only` 边界锚点；
- 单函数、同合约、跨文件/跨合约和转发上下文；
- 直接身份、对象归属、凭证、可信来源和委托作用域；
- 4 个与漏洞共享项目源码的合法近邻；
- 不同源码规模与静态候选量。

这 6 案一经用于设计，案内全部 10 条 GT 都视为已暴露。主表必须同时给出 anchor recall 与 exposed-GT recall，不能只挑 6 条锚点计分。

## 锁定余集与揭示

除上述 6 个血缘组外，registry 203 中其余 classified 组均进入 locked remainder。未来 checkpoint 在任何模型运行前，按固定 manifest 与预分类生成分层批次，至少约束：

- 五种语义关系均有代表；
- 单合约与跨文件/跨合约路径均有代表；
- 高频治理类不得挤掉稀有类别；
- medium 与 high confidence 均单列；
- 多标签记录整组保留；
- 项目/source lineage 不与 development 重合。

checkpoint 的确切身份与顺序必须在首版运行前另存并哈希；当前不因挑选结果而修改 micro-development。

## 评估单位

- TP/FN 按 canonical `(case_id, finding_id)` 计数，同一 GT 被两个 Detector 命中只计一个 TP；
- 同一 Claim 的重复报告另计重复率；
- GT 外候选先进入人工裁决，不自动记 FP；
- 对合法近邻作出的错误漏洞主张直接计 control FP；
- 模型/工具失败、证据不足和未审查尾部单列 unknown，不从分母删除；
- 同时报告按 finding、case、project lineage、预分类切片和跨边界切片的结果。

## 迭代停止与扩大条件

每一轮 development 变更都保存 prompt、请求、响应、Claim、裁决、用量和哈希。满足以下条件后才揭示下一 checkpoint：

1. micro-development 通过条件满足；
2. 两次相同配置运行的关键 Claim 身份稳定，或明确记录随机差异；
3. 查询与 token 预算不高于预注册上限；
4. 没有项目名、预分类、GT 或 fixed 泄漏；
5. 每项规则变更有一般化理由和合法近邻回归。

checkpoint 低于预注册门槛时，可选择停止、重构或把该批次纳入开发后继续；不得原地重跑挑最好结果。

## 结论边界

当前数据不是 fresh holdout。即使 final locked test 表现良好，也只能说明冻结 Detector 在当前历史 GT 上的内部泛化；面向新项目的结论必须由之后新增且未参与设计的数据验证。

