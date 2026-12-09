# 实验 32 协议

## 1. 输入与拆分

完整冻结实验 31 v2 的 10 个 relation packet、28 个 atom。atom 是必须独立审查的语义单位；packet 是一次模型调用，最多包含 4 个共享源码的 atom。不得合并回项目级大包，也不得按 GT 只选择目标 atom。

## 2. 模型行为

- 模型固定为 `gpt-6-luna / high`；
- 每个 packet 一个独立回合；
- 逐 atom 输出，必须恰好覆盖 packet 中全部 atom；
- 每 atom 最多 3 个宽候选；
- 候选必须引用 packet 中真实 evidence handle；
- 不因另一个 atom 看起来更危险而跳过当前 atom；
- 项目语义或部署信息不足时保留条件性候选和 validation questions。

## 3. 预算与失败

计划 10 个主任务，另有 2 个仅限 `turn.started` 前传输失败的字节一致重试名额。单并发、工具关闭、自动语义重试为 0。任何已经开始的失败直接记 unknown，不重采样；缺 usage 时停止后续派发。

## 4. 严格评价

沿用实验 30 冻结 oracle。每案至少一个候选必须同时满足：目标入口或关系、有效主体错配、受保护 effect、授权缺口、`escape` 方向和不矛盾的成立条件。相同机制但落在其他 effect 只记 diagnostic partial。

主比较是实验 30 项目大包的 `1/4` 与本实验 atom packet 的 strict hit 数。额外候选没有干净负例，不自动记 FP。

## 5. 结论边界

如果 strict hit 上升，只能说明在这四个已暴露样本上，关系聚焦改善了 Luna 的目标恢复；不能外推 fresh-project recall、precision 或整个 Portfolio 的效果。
