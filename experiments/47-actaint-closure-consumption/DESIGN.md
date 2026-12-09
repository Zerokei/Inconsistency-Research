# 设计与归因协议

## 研究问题

- RQ1：在相同源码证据下，结构化闭包能否提高 Sink 识别？
- RQ2：结构化闭包能否提高跨合约 caller、callee-visible caller、参数绑定、guard
  与最终效果的路径恢复？
- RQ3：ACTaint 式两阶段分解能否缓解实验 46 单阶段 J 的保守漏报，而不显著增加
  合法对照误报？

## 可识别的因果差异

`SOURCE` 和 `CLOSURE` 来自同一个实验 46 packet。构造器只删除或保留
`relation`；`sources` 与 `source_windows` 使用规范 JSON 字节哈希逐对绑定。因此
两臂差异可归因于结构化关系，而不是更多源码、不同定位或不同上下文窗口。

运行采用确定性交错顺序。对奇数 task 先运行 `SOURCE`，偶数 task 先运行
`CLOSURE`，降低固定顺序与服务时间漂移完全重合的风险。实验仍是每臂一次观察，
不把单次差异解释为稳定 pass@k。

## Agent 责任边界

### Sink Agent

Sink 是某个主体实际行使后可能需要授权依据的控制效果。Agent 必须给出具体函数、
受保护对象、affected subject、效果、可达入口和源码位置。guard 的存在不会使操作
失去敏感性；是否授权由下一阶段判断。

### Taint Agent

Taint Agent 将“污点”解释为主体控制传播，而不是把任意数据依赖当成漏洞。它必须：

1. 确认外部可达主体；
2. 逐帧追踪 caller context 与参数/主体绑定；
3. 区分身份/能力授权、主体所有权绑定、资格/状态条件和非授权保护；
4. 说明受保护效果以及它为何超出主体可以自由处分的自身范围；
5. 给出 strongest benign boundary，并用源码证据支持；
6. 只在缺失事实确实可能反转结论时返回 `insufficient_evidence`。

近似判据为：

```text
reachable(principal, effect)
and protected(effect)
and not effective_authorization(principal, effect, context)
```

敏感性本身不是漏洞，数据到达本身也不是漏洞。

## 评分层次

1. **接口完整性**：回合、Schema、引用和隔离是否有效；
2. **Sink 层**：目标效果是否被覆盖；
3. **Path 层**：必要帧、主体绑定和 guard 是否被恢复；
4. **Verdict 层**：finding 严格命中、control 误报/拒绝/弃权；
5. **Closure-use 层**：CLOSURE 独有修正是否实际引用闭包提供的跨边界事实。

GT 外发现不自动计 FP；只有与当前关系包冲突的漏洞主张才进入 control FP。finding
中报告同包内其他问题不算目标 TP。

## 解释矩阵

| SOURCE | CLOSURE | 主要解释 |
|---|---|---|
| 失败 | 成功且覆盖必需边 | 闭包结构提供可消费增益 |
| 成功 | 成功 | 聚焦源码已足够；闭包可能只改善解释 |
| 成功 | 失败 | 结构化界面或噪声导致退化 |
| Sink 成功、Taint 失败 | 同 | 判断/授权推理瓶颈，不是 Sink 发现 |
| 两臂 Sink 都失败 | 同 | 源码窗口、Sink 语义或模型能力瓶颈 |
| finding 提升、control FP 上升 | 同 | 高召回姿态改善但授权边界表达不足 |

## 声明边界

本实验不能证明闭包可以从未知项目自动生成，也不能给出全 GT recall、生产成本或
项目级自主发现能力。它只测冻结 focused evidence 上的闭包消费能力。
