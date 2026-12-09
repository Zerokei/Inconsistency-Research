# 实验 44：storage alias 与旧式 guard 归一化

实验 43 的冻结验证结果为 13/14 finding、7/10 合法对照，结果保持不变。本实验把失败拆成三类通用问题：

1. storage 局部别名的成员赋值只保留为 BIND，没有归一化成状态 WRITE；
2. 单行旧式 `throw` 没有被归一化成 reverting guard；
3. 评分器对等式方向和重复编译 frame 的查询过窄。

v4 只为前两类增加生产编码能力；第三类只修正通用评分语义。开发集是四个暴露问题的已见案例，随后对实验 43 的 18 个 finding 和 10 个合法近邻做完整回归，结果为 18/18 与 10/10。该回归不能冒充 fresh validation。

生产文件冻结后，另选 14 个与实验 42/43 不重叠、由 ACTaint 严格漏报且不以 dynamic payload 为根因的 finding。一次性运行的原始查询结果为 13/14；事后测量审计确认唯一失败是 Oracle 带空格子串与 IR 规范化表达式之间的字面匹配差异，实际 CHECK、主体绑定、阻断语义和源码锚点均已存在。因此：

- 原始自动查询：13/14；
- source-to-IR witness 审计：14/14；
- 双跑字节一致：14/14；
- 模型调用：0。

原始失败结果不回写、不重标。详见[最终报告](REPORT.md)、[原始结果](evaluation/fresh-validation-result-v2.json)和[测量审计](evaluation/fresh-validation-adjudication-v2.json)。

生产编码继续只读取登记 buggy Solidity 与 focus-free 静态事实，不调用模型，不读取 GT、报告、fixed 或 Oracle。
