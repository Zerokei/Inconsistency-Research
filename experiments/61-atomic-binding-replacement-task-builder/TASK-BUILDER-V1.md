# Atomic Binding Replacement Task Builder v1

## 目的

Detector v1 输出的是 producer-site 粒度的有向 Candidate。同一个 consumer slot 上，同一种表达式可能由多个调用点产生，反向对照也可能各自形成 Candidate。它们适合保留静态来源，但不适合直接一条 Candidate 对应一次模型回合。

Task Builder v1 在不截断任何 Candidate 的前提下建立两层结构：

```text
1,120 Detector Candidates
          │  完整、唯一归属
          ▼
85 consumer-slot relation groups
          │  固定 observed route + competing binding class
          ▼
565 atomic Taint Tasks
```

关系组用于共享 consumer、binding producer、route、continuation 与合法解释；实际派发单位仍是一个原子 `decision_unit`，避免让 Taint 在一个回合中同时裁决几十条不同路径。

## 关系组

基础分组规则为：

- `principal_binding_contrast`：按 `project_ref + consumer_ref` 分组；
- `effect_subject_entitlement`：按精确 effect consumer ref 分组；
- `ambient_origin_effect_subject`：只有在项目、consumer signature、slot、producer pair 与 expression pair 全部一致，且只存在一个 principal 目标组时，才作为 specialized facet 合入 principal 组；否则独立成组。

每条原始 Candidate 恰好属于一个关系组。跨 lane 合并不删除 Candidate，只记录可审计的包含证明。

关系组把重复信息正规化为：

- `binding_variants`：规范化主体表达式及其全部 producer；
- `route_variants`：固定 observed producer 与 controlled continuation 的具体路径；
- `relation_classes`：无方向的两个 binding class 对照；
- `specialized_facets`：精确 effect/origin lane 提供的附加事实；
- `decision_units`：一条 observed route 与一个 competing binding class 的有向原子判断。

## Taint Task

一个 `abr-taint-task-v1` 只包含一个 `decision_unit`，并投影出：

- 当前 observed route 和 continuation；
- 当前 observed binding 的精确 producer；
- competing binding class 的全部源码 witness；
- 与当前 pair/route 精确相关的 specialized facet；
- consumer、项目 IR、relation index、合法解释和共享关系组哈希。

Taint 必须只为该 `decision_unit_id` 返回一个 assessment。不同 route 即使位于同一关系组，也不能共享一个总 verdict。

## 不变量

Task Builder v1 保证：

1. 1,120 条输入 Candidate 全部且仅被分配一次；
2. 不使用 Top-K、风险分数阈值或 GT 导航；
3. producer 位置、表达式、调用帧、continuation 与 source refs 不因去重而删除；
4. 有序 `call_trace` 保持原始顺序；
5. 缺少 continuation 精确源码引用时显式标记 `missing_direct_source_ref`，不伪造证据；
6. 模型可见 Task 不包含 GT、finding ID 或评估方向；
7. 85 个关系组只用于上下文复用，最终模型派发仍为 565 个聚焦 Task。

## 当前边界

本实验只实现确定性 Task Builder、任务接口与覆盖审计，没有调用模型。565 是待派发 Taint Task 数，不是模型已经完成的判断数，也不是漏洞数。下一步需要在冻结 Prompt 下实际运行一批任务，测量 Taint 对这种原子投影的稳定性、查询量、成本与误报。
