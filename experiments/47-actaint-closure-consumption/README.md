# 实验 47：ACTaint 式闭包消费验证

> 状态：已完成。严格结果与结论见 [REPORT.md](REPORT.md)。

本实验验证一个收窄问题：在模型看到完全相同的中性源码窗口时，加入
`authorization-judgment-packet-v3` 的结构化跨合约闭包，是否能提升
ACTaint 式 `Sink Agent -> Taint Agent` 两阶段系统对授权关系的理解和判决。

本实验不是端到端 Detector 评测。输入位置由实验 46 冻结的 evaluator-side
Oracle locator 选定，但模型看不到 GT、报告、fixed、分类、预期权限关系或预期
verdict。因此结果只表示：**证据已经被定位以后，闭包是否充分且能否被模型消费。**

## 固定样本

- 14 条 ACTaint 严格漏报 finding；
- 10 条关系级合法对照；
- 完全复用实验 46 的冻结选择、源码快照、中性证据窗口和评估 Oracle；
- 模型为 `gpt-6-luna / high`，每个 arm 每项一次；
- 无工具、单并发、零语义重试；只有回合尚未开始的传输失败允许一次字节一致重试。

## 两个因果对照 arm

| Arm | 模型输入 | 目的 |
|---|---|---|
| `SOURCE` | `sources + source_windows` | 测试同一批跨文件源码证据在没有结构化关系时的能力 |
| `CLOSURE` | 与 `SOURCE` 字节一致的源码窗口，再加入 `frames + call_edges + states` | 测试闭包结构的净增益 |

两个 arm 不设置任意的“单合约近似”第三臂。ACTaint 原始单合约结果和实验 46 的
单阶段 J 结果作为冻结历史基线单列，不与新 arm 冒充随机化同分布比较。

## 两阶段协议

1. **Sink Agent** 只识别可能需要授权依据的受保护效果，不判断漏洞；
2. 若识别到至少一个 Sink，**Taint Agent** 接收同一 arm 输入和冻结的 Sink 输出，
   构造主体到效果的实际路径并判断授权关系；
3. 若 Sink Agent 返回 `no_sink`，该 pipeline 不启动 Taint Agent，并保留
   `sink_filtered` 终态，不能把它伪装成经过验证的安全结论。

## 主要指标

- Sink target coverage：Sink 是否覆盖 GT/合法对照要求的受保护效果；
- finding strict TP/FN：最终机制必须与冻结 Oracle 严格匹配；
- control FP、正确拒绝和弃权分别统计；
- required-frame/path coverage：报告是否引用必要入口、调用帧、主体绑定和效果；
- 跨合约/跨文件子集独立结果；
- 配对迁移：`SOURCE -> CLOSURE` 的修正、退化和不变项；
- 相对实验 46 J 的配对差异，仅作冻结历史比较。

一次正确 verdict 不足以证明闭包被使用。声称“闭包带来增益”还要求输出实际覆盖
冻结 Oracle 的跨合约帧或绑定；只凭局部 public 函数猜中不计为闭包利用证据。

## 运行门槛

模型运行前必须通过：

- 48/48 arm packets 可确定性重建；
- 每对 `SOURCE/CLOSURE` 的源码窗口字节完全一致；
- `SOURCE` 不包含 relation 字段，`CLOSURE` 的 relation 与实验 46 字节一致；
- 无 case id、control id、GT、报告、expected verdict 或 evaluator 结论泄漏；
- Prompt、Schema、runner、顺序和最大调用数冻结；
- 请求工作区只包含 Prompt 与当前阶段的输出 Schema。

当前进度见 [CONTINUE.md](CONTINUE.md)。
