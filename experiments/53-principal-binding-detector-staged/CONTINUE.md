# 接续

实验 53 已在 PB-0 首个失败门槛停止。当前输入、Oracle、Claim、任务、Prompt、请求、原始模型事件、工具结果、解析结果和裁决全部视为冻结，不再回写。

## 已完成

- 固定 registry 203、16 个项目及源码哈希；
- 16/16 项目的 Authorization IR v4；
- 2,913 个 effect、2,249 个 decision；
- 9,890 个 principal slot、2,372 个 call binding；
- PB-0 六个项目 36 个宽 Claim，单项目最大 13，无 overflow；
- 静态目标候选 3/3；
- 三个 Luna High 目标回合，结果 2/3；
- 失败归因、阶段评估和完整原始审计材料。

## 停止点

TraitForge M17 的目标是第二个授权调用中 `isApprovedForAll.owner` 形参绑定到了 `msg.sender`，导致合法 operator 路径被错误阻止。v1 Claim 将该 formal slot 与 payout、burn、initial owner 等多个角色和效果合并，Taint 因而裁决了错误的问题。

这不是缺源码、IR 丢边、工具不可查询或运输失败。不要在当前宽 Claim 上重采样模型，也不要把静态 `3/3` 报告为 Detector recall。

## 下一步入口

若继续，建议另开实验 54 或显式的 Claim v2 版本，只做以下工作：

1. 将 authorization consumer 的每个主体形参拆成原子 binding relation；
2. 为 relation 固定 `decision_ref + call_edge_ref + formal slot + observed actual + expected producer + controlled continuation/effect`；
3. 将静态 Oracle 从词项共现升级为 tuple 完整性检查；
4. 先在同一 PB-0 三个目标与三个跨类哨兵上做零模型回归；
5. 零模型门通过后，冻结新 Prompt/Schema/请求，再重新运行 PB-0；
6. 只有新 PB-0 同时满足目标 3/3、合法近邻与哨兵门，才能进入 PB-1。

不得把 TraitForge 的具体函数名或修复表达写成 Detector 专案规则。PB-1 至 PB-3 的原路线仍保留为候选计划，但它们没有在实验 53 中执行或通过。
