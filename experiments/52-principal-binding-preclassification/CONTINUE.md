# 接续说明

实验 52 已冻结 `principal-binding-risk-class-v1` 和第一轮 proposed cohort：20 条 GT 记录、16 个语义 finding 家族，其中 escape 18 条、blocked 2 条；另有 9 条边界候选和 6 条类别分离对照。

所有分类仍等待用户 Review，不修改正式 GT taxonomy。

下一步优先确认 [REVIEW.md](REVIEW.md) 中三个边界决定：

1. 身份域是否属于 principal 组成部分；
2. principal binding 是否覆盖效果受益人／受影响主体绑定，而不只覆盖 guard；
3. 完全缺少 caller→payer/owner 关系的案例是否统一归 enforcement。

用户确认后：

- 若定义不变，冻结 principal-binding 的 development / validation / legal-neighbor / cross-category-sentinel 划分；
- 若定义变化，另存 cohort v2，不回写 v1；
- 在 principal-binding 类内达到约定效果后，再处理 `authorization_basis`，同时回归本类；
- 不在分类 Review 完成前修改 Detector 或 Taint Prompt。
