# 实验 21 协议：候选路径事实恢复与按需补图

## 研究问题

实验 20 已回答“优先看哪些公开入口”。实验 21 只回答下一层问题：

> 当一个候选入口进入当前预算后，静态系统能否用显著小于完整 lane capsule 的数据，稳定恢复谁发起调用、路径跨过哪些函数或合约、参数如何绑定、哪些 guard 生效、对哪些状态或外部对象产生了什么效果，以及哪些关系仍需要部署或运行时证据？

本实验不恢复 expected authorization，不比较预期与实际授权，不输出漏洞方向、严重性或修复建议。正确入口未进入 Top-k 的情况继续归为实验 20 的候选排序缺口，不能伪装为第二层事实恢复失败。

## 冻结输入

- 实验 20 的 `authorization-lanes-v3` 候选顺序保持不变；
- 只使用实验 20 已保存的 Top-10 candidate lane capsules，不重新编译、不重新排名；
- 生产侧不读取 GT、报告、finding、分类、已知 focus 或事实期望；
- 评估侧才读取已知 focus、源码事实检查和源码锚点。

总体沿用实验 20 的来源审计：26 个 development、82 个 `context_neutral_validation`、9 个 `context_conditioned`。主验证结论只来自 82 案；9 案继续单列。

## 三档证据视图

### direct

只保留候选入口自身：caller principal、参数、modifier 使用、直接 guard、直接 effect、直接 call、相关变量和向后数据流闭包。

### authorization

在 direct 上展开 modifier、internal 和 library callee，最大两跳。目标是恢复实际授权检查、内部状态效果与参数传递，而不追逐所有外部实现。

### boundary

在 authorization 上继续展开能够从源码解析的 external、delegate、low-level、send/transfer/create 边和 dispatch candidates，最大四跳、32 个函数。无法静态确定的部署绑定、低级调用目标、assembly、动态分派和预算截断必须进入 `unresolved` 或 `evidence_gaps`，不得猜测。

每一档都输出：

- 精确入口及 `msg.sender` caller principal；
- principal candidates，只标记可观察到的角色，不擅自决定 effective subject、affected subject 或 beneficiary；
- state/effect protected-object candidates；
- 有序静态调用帧、caller context 和 argument bindings；
- guard、effect、data edge、lifecycle fact；
- unresolved 与源码引用。

调用帧是静态 may-reach 图，不冒充唯一运行时 trace。

## 与 GT 无关的自适应选择

自适应控制器选择满足结构契约的最小档位：

- 没有 modifier、可解析内部 callee 或 callee-only effect 时停在 direct；
- 需要 modifier/内部实现时进入 authorization；
- 授权闭包出现可解析或 caller 身份变化的外部边界、dispatch candidate 或动态 destination 时进入 boundary。

自适应理由随产物保存。未解析事实不会强迫系统无限扩图，而是形成证据上限。

## 开发、冻结与验证

开发只使用 26 个 development 案例。另复用实验 15 的 13 案、98 项源码事实检查，但只作为 evaluator 输入：其中候选未进入实验 20 Top-10 的检查单列为 ranking gap。

冻结前结果：

| 视图 | ranking gap | fact missing | passed | 候选已进入预算后的事实覆盖 |
|---|---:|---:|---:|---:|
| direct | 22 | 19 | 53 | 73.6% |
| authorization | 22 | 6 | 66 | 91.7% |
| boundary | 22 | 3 | 69 | 95.8% |
| adaptive | 22 | 3 | 69 | 95.8% |

在读取 82 案验证结果前冻结配置、Schema、提取器、runner、开发运行与 evaluator。验证后不修改 v1；如果必须新增字段、改变枚举语义或增加扩图规则，v1 判为失败并另开 v2。

## 主验证指标

1. 完整性：所有进入预算的候选都产生入口、entry caller、精确源码引用和闭合引用；
2. typed anchor obligations：从 GT 对应正确候选入口向前可达、且与 GT 源码锚点相交的 function/guard/effect/call/data/lifecycle/unresolved/variable 类型，是否在匹配候选视图中保留；不在该入口调用闭包内、仅用于兄弟政策或合法近邻说明的锚点不属于第二层义务；
3. 跨边界：跨文件、跨合约或 caller-context 变化的 obligations 独立统计；
4. 渐进预算：Top-1、Top-5、Top-10 下候选命中、事实完整和累计字节；
5. 数据压缩：direct、authorization、boundary、adaptive 相对源 lane capsule 的字节比例；
6. 稳定性：development 第二次运行逐文件字节一致；
7. 信息隔离：生产产物不得出现 expected authorization、violation、direction、severity 或 vulnerability 字段。

预先声明的验收门槛：

- 117 案生产运行成功，1,143 个候选的三档视图均生成；
- entrypoint 与 entry caller 结构完整率 100%；
- development 自适应事实覆盖至少 90%；
- 82 案主验证中，Top-10 已命中的案例，其 typed obligations 覆盖至少 90%；
- 跨边界子集 typed obligations 覆盖至少 85%；
- adaptive 视图相对完整 lane capsule 的每候选字节比中位数不超过 25%；
- development 双跑逐文件一致率 100%。

冻结前，开发集 Top-10 已命中案例的 typed obligations 结果为：direct 63.7%、authorization 88.3%、boundary 99.7%、adaptive 96.7%；adaptive 的跨边界覆盖为 96.5%。两次开发运行的 771/771 个视图逐字节一致，结构、引用闭合与信息隔离检查为 771/771 通过。

## 解释边界

typed obligation 覆盖表示相应源码事实已经进入结构化视图，不表示系统理解项目政策或认定漏洞。GT 外候选不是 FP；未进入 Top-k 的正确入口也不能由本层自动补回。AI annotation 若后续加入，只能在稳定事实节点上标注角色或摘要，不能创造或修改 guard、effect、call edge 与源码证据。

