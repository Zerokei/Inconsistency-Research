# 接续

实验57已经完成 Atomic Binding Replacement 的范围澄清和方向谓词离线重投影：

- 当前四个目标关系命中4/4，四个合法近邻正确排除4/4，误报0；
- 冻结实验56仍保持3/5严格结果，不回写；
- 当前100%只属于已知、Oracle选中关系的聚焦评估，不是自动全项目 Detector recall；
- Ethena与Malt分别路由到 Coverage Omission、Workflow/Temporal Detector，均保留GT且不是负例；
- 0次新模型调用。

下一步为 ABR-2：冻结 BendDAO H-07、Vault H-04 的目标关系与合法近邻，先运行零模型候选恢复门；只有静态关系完整到达判断层后，才使用当前冻结的谓词接口与Taint规则进行E2E验证。
