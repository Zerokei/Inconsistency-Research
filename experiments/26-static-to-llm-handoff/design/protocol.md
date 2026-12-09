# 实验 26 协议：静态层交付验收

## 研究问题

在不调用模型、不给生产流程任何 GT、报告、fixed 或分类信息的前提下，现有静态分析能力能否形成一个适合后续 Decision API 或 `gpt-6-luna/high` 消费的稳定交付层？

这里验收的是“事实交付能力”，不是漏洞检测率。静态层只回答：公开入口实际可达哪些函数、主体如何传递、经过哪些调用边界、实际存在什么 guard、状态对象和效果、哪里仍然 unresolved。它不回答“本来应当由谁做”，也不作漏洞结论。

## 冻结架构

生产侧固定为四层：

1. 实验 22 的项目级共享事实库是完整、可寻址的机器事实层；
2. 实验 20 的 focus-free 队列只提供软排序，不构成截断边界；
3. 实验 24 的 exact alias、conservative virtual dispatch、lifecycle entry 修复补全入口与调用图；
4. 实验 26 在其上提供完整候选尾部和按需查询，不预物化所有路径。

固定 Top-k、Relation Stub 的 `certified_filtered` 状态和任意模型预算都不得删除候选。排序靠前只表示先看，排序靠后仍然可查询。

## Static-to-LLM Handoff v1

每个候选入口至少交付：

- 入口函数、精确源码引用、入口 caller principal 和地址参数；
- 有序的实际调用帧，逐边保留调用方式、caller-context、参数绑定和通用图修复假设；
- 路径上的实际 guard、modifier、lifecycle、data edge 和 unresolved；
- 受保护对象候选及具体 effect；
- 共享对象或状态关系上的 comparison neighbors，只陈述可观察差异，不标记哪个是合法路径；
- 分页状态、剩余 frontier、证据缺口、事实库与配置哈希。

完整接口由四类查询组成：

- `candidate_queue`：软排序后的完整入口集合；
- `expand_entry`：从入口按调用/状态关系增量扩图；
- `list_effects`：分页列出入口可达的敏感效果句柄；
- `trace_to_target`：给定函数或 effect 句柄，返回精确最短路径及其事实。

LLM 可以先读队列和首屏，再按 effect、comparison 或 continuation 请求更多事实。静态层不要求一次把全项目结构塞入 prompt。

## 生产—评估隔离

生产构造器只能读取配置中 `production_inputs` 绑定的源码事实与 focus-free 队列。已知漏洞 focus、GT 路径和 12 个合法对照仅由独立 evaluator 在生产结果生成后读取。

评估中的 `trace_to_target` 可以传入已知 focus，用来回答“通用接口能否表达这条路径”；该参数不得写入生产队列，也不得用于生产排序。

## 预注册验收门槛

硬门如下：

1. 117/117 项目构造成功；
2. 修复后所有规范入口 100% 出现在完整尾部；
3. 每个候选都有 caller principal，全部源码引用逐字节有效；
4. 117 个已知案例均可由通用图恢复至少一条入口到 focus 的路径，全部恢复出的 oracle roots 都仍在队列；
5. 标记为跨边界的案例全部可恢复其已知路径；
6. 12/12 合法对照入口仍在队列且可生成事实交付；
7. 26 个 development 项目在反转 shard 输入顺序后语义输出一致；
8. 生产输出不得出现安全期望、漏洞结论或非 buggy 源码；
9. 模型调用为 0。

另外报告以下描述性指标，不设结果导向门槛：队列和按需 handoff 体积、首屏函数数、continuation 情况、敏感效果对象化率、跨文件/跨合约路径数、unresolved 数量，以及继承自固定事实库的 typed-obligation 可寻址上界。

## 结论边界

117 案都参与过历史研究。本实验只能验收当前 registry 上的工程交付，不证明新项目泛化，也不证明 LLM 能据此正确恢复 expected authorization。后者属于后续语义层实验。
