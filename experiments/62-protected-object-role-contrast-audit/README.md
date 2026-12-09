# 实验62：Protected Object / Role Contrast 全量 GT 审计

本实验只回答一个适用性问题：当前 registry 203 的 173 条 GT 中，有多少可以由“以关键状态或效果对象为锚点，枚举所有修改路径及其角色/约束，再比较同一对象的授权条件”这一模式表达并筛选。

实验分成两个彼此独立的判断：

1. **对象锚定**：finding 是否能落到具体的 storage 对象或确定的外部状态效果；
2. **同对象对照**：登记 buggy source 中，是否存在作用于同一对象的另一条写入或生效路径，并带有不同的角色、guard 或状态条件。

只有两项同时成立，才计入初始 Detector 的强适用集合。项目其他位置出现 `owner`、报告建议增加 `onlyOwner`、或仅能从业务常识推断管理角色，都不能冒充同对象强对照。

本实验是评估侧人工 Oracle 审计：允许读取 GT、evaluation reference 和登记 buggy source；不运行 Detector/Taint，不修改 GT、分类、源码、网页或历史实验。完整判定协议见 [PROTOCOL.md](PROTOCOL.md)。

状态：已完成。三个同模型/同推理等级子专家完成 173/173 分片正向复核和 weak/none 逆向复核，主线程对 28 条边界作显式裁决。最终 145/173 有具体对象锚，81/173 同时有强同对象约束对照，31/173 属保守 `direct` 范围；去重机制口径为 125/153、77/153、27/153。完整结论见 [REPORT.md](REPORT.md)，逐案结果见 [results/per-gt-formalization-v1.md](results/per-gt-formalization-v1.md)。

