# 接续说明 v3

实验 52 已新增逐步覆盖路线，不覆盖 v1/v2 冻结文件。

当前实现位置仍为 PB-0，仅有三个 smoke 案例；尚未设计或运行 Detector。后续顺序固定为：

1. PB-1 增加 TraitForge H6、Malt M-05、Olas H-02；
2. PB-2 增加 BendDAO H-07、Vault H-04；
3. PB-3 增加去重后的 Vader USDV/VADER origin 两个家族。

最终当前-GT目标是 10 个语义家族、8 个项目、14 条记录。主指标按语义家族计数，Vader 的重复登记不能扩大分母。

Axelar/Maia identity domain、TIME/Holograph 动态 caller context、INIT/Yield object binding 已明确移出本路线。每版必须同时回归历史正例、合法近邻和跨类哨兵；若 PB-2 需要不同的风险关系，应拆 Detector，不强行合并。

在 PB-1 修改 Detector 前，还需按同一纳入规则冻结至少 6 个独立项目的外部 validation；否则最终只能报告当前 GT coverage prototype。
