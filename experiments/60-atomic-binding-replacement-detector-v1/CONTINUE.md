# 接续

Atomic Binding Replacement Detector v1 已在实验60冻结：

- 三条lane对每个项目统一运行，不再按已知案例路由；
- 7个IR分析单元生成1,120条完整候选，0截断、0模型调用；
- development静态恢复8/8家族、12/12登记记录；
- 实验57–59历史语义结果归一为8/8目标confirmed、8/8合法对照refuted、0误报；
- Claim v2现在合法覆盖五种carrier；Verdict v1将模糊的`effect_reachability`改为`unauthorized_effect_reachability`；
- Vader通用principal lane的867条候选是当前主要成本缺口；
- Ethena与Malt继续路由到其他Detector，保留GT且不是负例；
- 未修改GT、数据集、分类、网页或历史实验。

恢复时先读 `DETECTOR-V1.md`、`REPORT.md` 和 `results/candidate-index-v1.json`。README中的四条命令都是只读复算，不调用模型。

下一步另开实验建立独立验证cohort，并先研究跨lane支配/等价关系与可继续展开的批次调度。不要用当前8/8历史回放声称泛化率，也不要回写v1的三条lane规则。
