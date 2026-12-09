# Atomic Binding Replacement 路线 v5：拆开组合路线与单一 Detector 范围

状态：用户确认后的范围澄清。v5 继承 v4 对 Malt 的路由，并进一步落实此前“先只实现 binding replacement、剔除 coverage omission”的决定。它只调整未来 Detector 的活跃范围，不修改 GT、正式分类或实验 53–56 的历史输入与结果。

## 三层范围

此前的 Principal Binding 路线是候选组合，并不等于一个 Detector。当前需要分别计数：

1. **当前完成 E2E 投影的 Atomic Binding Replacement**：Lens M-08、TraitForge M17、TraitForge H6、Olas H-02，共4个语义家族、4条GT记录、3个项目；
2. **未来完整 Atomic Binding Replacement 路线**：在上述四项基础上增加 BendDAO H-07、Vault H-04、Vader USDV/VADER 两个 origin 家族，共8个语义家族、12条GT记录、6个项目；
3. **转交其他 Detector**：Ethena M-01 与 Malt M-05 均保留为GT，不作为当前 Detector 的正例或负例。

## 为什么 Ethena 也不在 Replacement 范围

实验54已经冻结了这一边界：Ethena M-01 描述的是应有授权约束没有覆盖到相关路径，即 `missing`；Atomic Binding Replacement v1 要求同一关系槽中已经存在 observed 与 competing 两个主体绑定，并比较二者的 `replace`。

因此，Ethena 后续应进入 `authorization_coverage_omission` Detector。它不能为了凑齐 Principal Binding 路线而计入 Replacement 的分母。

## Malt 的路由保持不变

Malt M-05 仍交给 `workflow_temporal_invariant` Detector。确认它需要组合 `bondToAccount → unbond`、同一仓位、同区块键域、受控合约编排和下游经济效果，不属于单个原子槽替换。

## 当前与未来目标

### ABR-1：当前已完成关系级 E2E 的四个家族

- Lens M-08；
- TraitForge M17；
- TraitForge H6；
- Olas H-02。

这四项及其四个合法近邻进入实验57的方向谓词离线重投影。

### ABR-2：新增两个家族，累计六个

- BendDAO H-07；
- Vault H-04。

### ABR-3：新增两个去重 origin 家族，累计八个

- Vader USDV origin family；
- Vader VADER origin family。

Vader 六条登记记录仍只对应两个语义家族；主指标同时报告语义家族数与去重后的GT记录数，不能将重复投影冒充更多独立模式。

## 结果口径

- 实验54–56保持冻结；
- 实验57是已知 development 关系上的离线范围与表示投影，不是重新运行模型；
- 当前检出率分母只包含四个已经进入关系级 E2E 的 Replacement 目标；
- 8家族/12记录是未来开发路线，不能提前计入已实现检出率；
- Ethena、Malt均不是合法对照，不能用于提高 specificity。
