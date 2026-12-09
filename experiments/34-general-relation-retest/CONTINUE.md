# 实验 34 接续

## 当前状态

- 实验已完成；
- 冻结旧系统在新六案只调度 2/6；
- 通用关系层生成 29 atoms / 13 packets，单 atom 与单 packet 证据完整均为 6/6，隔离违规 0；
- `gpt-6-luna / high` 13/13 回合有效，0 failed/unknown、0 工具事件、0 重试；
- 严格命中 RabbitHole、Basin、Ethena、BendDAO、MIMO，Vader M-01 漏报，汇总为 5/6；
- 使用 118,148 input、23,704 output、8,389 reasoning output tokens；
- 没有冻结干净对照，未测 precision；全部六案均为已暴露 development data。

## 下一步

先增加通用 `workflow_substep_exposure` 关系：显式比较 wrapper 完整路径、公开子步骤、后续效果差和合法 direct sibling。用 Vader 加至少两个合法或非目标近邻做零模型审计与小额回归；同时去重 BendDAO compilation-unit witness。通过后再运行 Olas/Wildcat checkpoint。
