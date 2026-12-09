# 实验61：Task Builder v1 报告

## 结论

统一 Task Builder 已实现。实验60的1,120条静态 Candidate 没有被排序、截断或删除；它们先被无损聚合为85个共享关系组，再剥离为565个适合单回合 Taint 判断的原子 Task。

不能把85个关系组直接理解为85次可靠的模型判断。最大的关系组含70个不同 decision unit；若整组交给模型，会重新引入“大任务内关系竞争”。因此最终派发口径是565个 Taint Task，每个 Task 只判断一条 observed route 与一个 competing binding class。

## 逐项目结果

| 项目/分析单元 | Detector Candidate | 共享关系组 | 最终 Taint Task |
|---|---:|---:|---:|
| Lens M-08 | 20 | 4 | 19 |
| TraitForge M17 | 70 | 13 | 51 |
| TraitForge H6 | 70 | 13 | 51 |
| Olas H-02 | 4 | 2 | 4 |
| BendDAO H-07 | 24 | 6 | 22 |
| Vault H-04 | 61 | 27 | 44 |
| Vader/USDV/VADER分析单元 | 871 | 20 | 374 |
| **总计** | **1,120** | **85** | **565** |

相对于“一条 Candidate 一次 Taint 回合”，最终任务数减少555条，压缩49.55%。85个共享关系组相对 Candidate 压缩92.41%，但它们是上下文组织单位，不是最终判决单位。

## 为什么是565而不是85

同一 consumer slot 可以包含多个外部入口、producer 和 controlled continuation。把它们放在一个共享组中可以消除重复源码与成对组合，但不同 observed route 的授权语义可能不同。

最终 decision unit 固定为：

```text
<consumer slot,
 observed producer + controlled continuation,
 observed binding class,
 competing binding class>
```

多个相同 competing expression 的 producer 只作为同一 Task 的政策 witness，不再分别触发模型回合；相反方向或不同 continuation 仍是独立 Task。

## 跨 lane 合并

4条 `ambient_origin_effect_subject` Candidate 均找到了唯一、精确包含相同 producer pair 与 expression pair 的 principal 关系：

- Pools `_removeLiquidity.member`：1条合入一个 principal 组；
- Synth/USDV/Vader `_transfer.sender`：3条合入另一个 principal 组。

这些 Candidate 仍以 specialized facet 保留精确合约目标与效果证据。`effect_subject_entitlement` 没有满足同样的 edge containment，继续作为独立关系组，不做基于名称或相似度的合并。

## 完整性

- Candidate覆盖：1,120/1,120；
- 未分配：0；
- 重复分配：0；
- 最终 Taint Task：565；
- development语义家族：8/8仍可映射；
- 登记GT记录：12/12仍可投影；
- 模型可见任务标签泄漏：0；
- 新模型调用：0。

最大原子 Task 约34 KB；最大共享组含140条来源 Candidate、6种 binding、14条 route、70个 decision unit。原子剥离避免把这70个判断放进同一模型输出。

## 证据边界

Task Builder 不补写上游缺失的效果证据。当前21个关系组中的22个 continuation 没有直接 source ref，任务中标为 `missing_direct_source_ref`；Taint 后续必须通过 IR/源码查询补证，或输出证据不足。

本轮没有运行 Luna/Taint，因此不能由任务数量推导检出率、precision 或实际成本。下一步应先从不同规模与 lane 的小样本运行原子 Task，验证 Prompt、查询能力与输出契约，再决定是否全量运行565个任务。
