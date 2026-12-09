# 接续说明 v4

用户已确认将 `malt-m5 / M-05` 从当前 Principal/Binding Replacement Detector 候选中移出，转交未来 `workflow_temporal_invariant` Detector。

当前路线为：

1. PB-0：Ethena M-01、Lens M-08、TraitForge M17；
2. PB-1：只增加 TraitForge H6、Olas H-02；
3. PB-2：增加 BendDAO H-07、Vault H-04；
4. PB-3：增加 Vader USDV/VADER 两个去重 origin 家族。

当前目标共 9 个语义家族、7 个项目、13 条记录。Malt 仍是 GT，不是负例；历史实验 54–56 不回写。

后续实现 Principal Binding Detector 时，输入选择必须使用 `selection/principal-binding-roadmap-v4.json`，不得继续从 v3 自动带入 Malt。设计 Workflow/Temporal Detector 时，从 v4 的 `routed_out` 读取 Malt 的交接事实与证据义务。
