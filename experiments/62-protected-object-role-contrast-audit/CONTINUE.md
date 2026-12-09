# 接续

实验 62 已完成 registry 203 的 173 条 GT finding 全量对象/角色对照审计。

最终结果：

- 145/173 能锚定具体本地状态或确定外部状态效果；
- 81/173 同时具有强同对象约束对照；
- 31/173 被保守归为初始 Object/Role Contrast Detector 的 `direct` 范围；
- 去除 Vader 的 20 条重复投影后为 125/153、77/153、27/153；
- 三个同模型/同推理等级子专家完成分片正向复核和 weak/none 逆向复核；主审显式裁决 28 条；
- 0 次 Detector/Taint/外部模型 API 运行，未改 GT、分类、源码、网页或历史实验。

恢复时先读 `REPORT.md`、`PROTOCOL.md` 和 `results/object-role-audit-v1.json`。逐条人工形式化见 `results/per-gt-formalization-v1.md`。

下一步若实现该 Detector，应只以 `anchored && strong_same_object` 为候选语义边界，先实现对象等价、writer/effect closure、principal/guard/state 条件恢复和差异生成；不得把 role setter 与业务 consumer 合并为同对象路径。`conditional` 项用于后续扩展与验证，不得直接冒称自动 recall。

