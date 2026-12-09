# 实验 44 接续

`authorization-program-ir-v4` 的零模型 Gate 1 已完成。生产编码器、Schema、两轮冻结配置和原始结果均不可回写。

## 最终状态

- 已见完整回归：18/18 finding、10/10 合法近邻；
- 新 14 案冻结验证：原始自动查询 13/14，source-to-IR 测量审计 14/14；
- development、回归和新验证均可逐字节重建；
- 专案字段 0，dynamic-payload 专用字段 0；
- 模型调用 0；
- 26 项实验 42–44 定向测试通过。

新验证唯一自动失败来自评估器的空格敏感子串比较；对应 IR 已包含 `P404Token.transferFrom` 的授权 CHECK、`reverting_guard`、主体绑定和 `S1:L909-L912` 锚点。原始 13/14 结果保留，不能改成盲测 14/14；14/14 仅作为 source-to-IR 人工测量审计报告。

v1 fresh run 因继承的事实层不支持登记 `target_scope`，在评估前中止。九个部分构建产物与中止记录均保留；v2 在首次评估前只替换该不兼容案例，重新冻结后执行。

有效入口：

- [最终报告](REPORT.md)
- [回归冻结](config/regression-freeze-v1.json)与[回归结果](evaluation/regression-result-v1.json)
- [独立验证冻结](config/fresh-validation-freeze-v2.json)
- [独立验证原始结果](evaluation/fresh-validation-result-v2.json)
- [测量审计](evaluation/fresh-validation-adjudication-v2.json)

下一步可以使用 v4 作为固定静态交付，设计 LLM 语义层或确定性候选聚焦；但在此之前应明确文本 IR 的压缩/查询接口。不要用本实验宣称 Detector recall、precision 或优于 ACTaint。
