# 实验 52：主体绑定偏离预分类

本实验按类别式开发方法，只处理第一个候选风险机制 `principal_binding`，不一次性给全部 173 条 GT 强制定类。

本轮完成：

- 冻结 `principal-binding-risk-class-v1` 的定义、判定测试和与其他三类的排除边界；
- 从既有 finding 级语义预分类中提出 20 条记录、16 个语义 finding 家族作为 `proposed_in_class`；
- 单列 9 条容易与 `enforcement` 或 `authorization_basis` 混淆的边界候选；
- 单列 6 条其他类别的 separation controls；
- 保留全部结果为研究提案，不修改正式 GT、`datasets/ac_categories.json` 或网页。

本轮使用“主体替换测试”控制类别边界：保持授权谓词与业务效果不变，只重新绑定 guard 主体、身份键、caller context、授权查询主体或效果受益主体即可修复，才优先归入 `principal_binding`。若必须新增一条此前不存在的授权谓词，优先归 `enforcement`；若被接受的身份、凭证或来源本身不足以证明权限，优先归 `authorization_basis`；若授权主体和依据正确但超出对象、生命周期或上下文，优先归 `scope_or_context`。

入口：

- [类别定义](spec/principal-binding-risk-class-v1.json)
- [逐案候选与边界](selection/principal-binding-cohort-v1.json)
- [人工 Review 表](REVIEW.md)
- [接续说明](CONTINUE.md)

本实验不运行 Detector 或 Taint，不产生检测效果指标。
