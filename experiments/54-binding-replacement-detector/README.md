# 实验 54：Atomic Binding Replacement Detector

本实验接续实验 53，但不修改其冻结结果。范围只包含一个授权关系中的主体绑定替换：同一 consumer/slot 在不同实现路径中接收到可分离的地址表达式，并控制同一类后续行为。

实现分成三种**载体恢复算法**，它们不是三类漏洞：

1. `call_formal_contrast`：同一 callee 形参槽在不同调用路径上的实参不同；
2. `authority_reference_contrast`：入口实际使用的 authority reference 与同一合约声明的另一授权依据不同；
3. `keyed_state_subject_contrast`：约束状态的 key 与同一路径实际受影响主体不同。

三种算法都输出同一个 `authorization-binding-replacement-claim-v1`，且每条 Claim 只允许一个 observed binding、一个 competing binding 和一个 consumer slot。Detector 不判定哪一方是正确政策，只提出可由后续语义层验证的替换关系。

## 样本边界

- BR-0：Lens M-08、TraitForge M17；
- BR-1：增加 TraitForge H6、Malt M-05、Olas H-02；
- Ethena M-01 属于 coverage omission，不进入本轮分母，但仍保留在 GT 数据集；
- 所有样本均为已知开发样本，不能声称为盲测或泛化结果。

## 执行顺序

```text
实验 53 冻结 IR / principal slots
  -> build_relation_index.py
  -> detect_replacements.py
  -> evaluate_candidates.py
  -> 静态门通过后才允许构建模型任务
```

本实验不使用 Top-K；结构去重后任一项目超过 512 条候选即失败。

## 当前结果

零模型静态阶段已完成：BR-0 原子 tuple 恢复 2/2，BR-1 累计恢复 5/5；五项目共产生 184 条候选，单项目最大 70 条，无 overflow。该结果只证明 GT 对应的原子替换关系进入候选集合，不等于漏洞已被语义层确认，也没有测量 precision。详见 [REPORT.md](REPORT.md)。
