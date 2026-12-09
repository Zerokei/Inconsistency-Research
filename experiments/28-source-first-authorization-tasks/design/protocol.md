# 实验 28 协议：源码优先的授权任务编排

## 冻结假设

任务切分的对象是授权问题，而不是源码文件。一个任务应至少同时呈现：公开入口、到具体效果的调用帧、调用主体传播、实际 modifier/guard 源码、关键状态声明，以及同一效果或关系上的可比较入口。

任务生成只使用实验 27 v2 已冻结的中性输入和实验 26 静态事实。实验 27 的自然语言 selection rationale、authorization question、模型响应和后续裁决一律不进入新任务。

## 生产流程

1. 读取中性入口、trace、closure、relation packet 与 address-like candidate；
2. 按 effect、relation 和 caller context 形成允许重叠的任务；
3. 从登记 buggy 源码逐字节恢复函数、modifier、状态声明及必要近邻；
4. 对 guard 补充可机械观察的控制效果，例如 `revert_on_true`，但保留原始谓词和完整函数源码；
5. 标记独立比较表达式的结果是否被控制流消费，例如 `msg.sender == minterAddress;`；
6. 生成内容寻址的源码目录、任务规范、完整任务队列及确定性模型输入哈希；
7. 独立 evaluator 才读取 GT oracle，检查是否至少有一个任务保留每条已暴露 finding 的必要证据。

## 初始源码包与按需接口

初始源码包优先级固定为：

1. 入口和有序 trace frame；
2. 目标 effect 所在函数；
3. 实际 modifier 的完整函数体；
4. authorization closure；
5. relation packet 明确连接的函数；
6. guard/effect 涉及的状态声明；
7. 相关状态的有限 writer/reader 近邻。

如果任务仍有 unresolved 或未内联近邻，模型只能通过固定查询接口拉取原始源码，不得要求另一个模型先作语义摘要。

## 冻结验收门槛

- 6/6 项目构造成功；
- 113/113 冻结入口至少属于一个任务；
- 10/10 已暴露 GT 满足其 entry-group 覆盖规则；
- Malt M-05 的两个入口组在同一个 relation task 中闭合；
- 实验 27 v2 的 closure、Holograph caller-context、PoolTogether authority candidate 检查继续成立；
- RabbitHole `onlyMinter` 的未消费比较被程序化标记；
- PoolTogether `setDrawManager` 的 guard 被标记为 `revert_on_true`，成功路径条件为谓词取反；
- 所有内联源码逐字节对应登记 buggy 源码，信息隔离违规为 0；
- 最大单任务确定性模型输入不超过 160 KiB；
- 单任务输入的源码文本占比中位数不低于 50%；
- 任务总数不超过 220；
- 模型调用为 0。

结构总量、重复源码量、相对完整项目源码和实验 27 大包的比例作为描述性指标报告，不为满足结果而改变门槛。

## 评价隔离

生产结果不得出现 `case_id`、finding、GT、expected authorization、violation、漏洞方向或 fixed/description 路径。私有 project→sample 映射只用于装载既有静态快照，模型可见输入只保留 opaque project/task ID 和虚拟源码路径。

## 冻结结果

最终 `task-planner-v10` 通过全部门槛：6/6 项目、214 个任务、113/113 入口、10/10 已暴露 GT 证据完整、4/4 合法近邻源码保留、601/601 源码范围有效，信息隔离违规和模型调用均为 0。

第一次使用 v9 的 evaluator 结果保持在 `evaluation/evidence-sufficiency-v1.json`。它暴露 Holograph caller-context 路由缺口，同时发现 evaluator 错把该项目初始化证据限定为名为 `initializer` 的符号。v10 通用修复前者；`evidence-requirements-v2.json` 根据真实源码改为 `init(bytes) → _isInitialized/_setInitialized`，不覆盖历史失败。
