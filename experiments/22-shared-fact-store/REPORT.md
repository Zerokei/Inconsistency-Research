# 实验 22 报告：项目级共享事实库与按需授权路径扩图

## 结论

实验 22 已完成。生产侧 117/117 个项目事实库、1,143/1,143 个冻结 Top-10 候选视图均成功生成；entry caller、源码/图引用闭合和结构校验全部为 100%，development 双跑 514/514 个产物逐字节一致。生产过程没有读取 GT、finding 报告、fixed、分类或已知 focus，没有调用模型，也没有恢复 expected authorization 或输出漏洞判断。

本实验不能被表述为“完整验收通过”：

1. 预先冻结的主评分为 819/943（86.85%），低于 95%；
2. 当前 registry 中没有真正未暴露的新项目，90% holdout 门槛不可测；
3. 全 1,143 候选的载荷中位数为完整项目事实的 11.74%，通过 15% 门槛，但 82 案旧验证切片单独为 16.54%，显示该门槛对样本构成敏感。

同时，冻结评分本身存在已确认的口径污染：它把旧 lane 的 `unresolved: truncation` 人工标记当作源码事实，并把未实际命中的兄弟入口所对应的义务计入第二层。保留原主评分不改后，事后按“调用图上能到达已知 focus 的外部入口 + 当前 Top-k 实际命中的正确 root + 源码事实”重算，首屏覆盖为 699/720（97.08%），跨边界为 524/545（96.15%）。这支持共享事实库和按需查询的工程有效性，但属于 post-hoc sensitivity，不能替代预注册主结果。

## 固定输入与隔离

- 数据：`datasets/manifest.json` registry 203，117 个 `classified` 案例；
- 候选：实验 20 `authorization-lanes-v3` 顺序不变；
- 分区：26 development、82 已暴露 `context_neutral_validation`、9 context-conditioned supplement；
- fresh project holdout：0；
- 冻结记录：[`config/regression-freeze-v1.json`](config/regression-freeze-v1.json)；
- 生产输入：登记 buggy Solidity、`target_scope`、neutral plan、编译器和冻结候选身份；
- evaluator 才读取 GT anchors 与 known focus。

冻结发生在 82 案运行之前。后续没有修改 v1 的 config、Schema、store extractor、query、runner 或冻结 evaluator。

development 的首次 `development-views-v1` 运行保留为失败记录：将 `payload/store ratio` 这一派生值写回被计量的视图本身，造成自指的字节计量，26 案中仅 13 案完成。该问题不涉及路径选择；在验证集运行及协议冻结前，v2 将派生比率移出视图正文，并以独立 run-index 计量。后续结果只使用 v2，失败产物没有覆盖或删除。

## 实现

### 项目级共享事实库

每个项目只编译和分析一次，保存完整函数索引、逐函数事实分片、变量桶、reverse-call 索引及 state reader/writer 关系。事实库不包含 candidate focus，也不执行 candidate capsule 投影。

117 个事实库共 301,691,298 bytes。26 个 development 和 82 个旧验证项目分别与实验 20 的 focus-free 静态索引对账；117/117 项目计数一致，全部保存分片的 SHA-256 与 byte count 均通过。

### 按需扩图

查询从候选 `function_ref` 开始，以成本优先队列展开 modifier/internal/library、caller-context 边界、resolved external/dispatch 和状态 reader/writer 邻居；guard、effect、call、parameter、state variable 构成数据流闭包种子。单页最多 32 个函数，不设固定 BFS 深度。预算耗尽时保存可验证 continuation state，不把首屏冒充封闭世界。

## 预注册结果

| 指标 | development | 82 案冻结主评分 | 门槛 | 结果 |
|---|---:|---:|---:|---|
| Top-10 已命中 typed obligations | 293/300，97.67% | 819/943，86.85% | ≥95% | 主评分失败 |
| 跨边界 obligations | 282/288，97.92% | 634/695，91.22% | ≥90% | 通过 |
| entry caller | 257/257 | 796/796 | 100% | 通过 |
| 引用闭合/结构 | 257/257 | 796/796 | 100% | 通过 |
| development 双跑 | 514/514 artifacts | — | 100% | 通过 |
| 每候选载荷中位比 | 11.78% | 16.54% | ≤15% | 全体通过、验证切片未通过 |

9 个 context-conditioned 案例单列：90/90 视图结构通过；只有 2/9 案的正确入口进入 Top-10，这两案的 23/23 obligations 均恢复。它们不进入主结论。

## 冻结 evaluator 的问题

冻结主评分的 124 个 missing obligations 经事后审计分为：

- 55 项：旧实验 19 bounded lane 注入的 `unresolved: truncation`；这不是源码事实，更完整的新表示不应保留旧表示的截断标记；
- 69 项：对应函数没有进入视图；进一步检查发现其中混合了真正的首屏/路径优先级缺口和实验 20 未命中的正确入口。

旧 evaluator 对 internal focus 的处理是将 capsule 中所有 `entrypoint_refs` 都当作正确入口。lane capsule 会纳入政策邻居和兄弟入口，因此 RabbitHole 等案例中，`uri()`、`initialize()`、`setRoyaltyFee()` 被误当成能够代表 `mint()` / `mintBatch()` 路径的正确候选。随后 evaluator 又将未进入 Top-10 的 mint 路径义务计入第二层，混淆了候选排序和路径事实恢复。

修正敏感性口径采用两条一般规则：

1. internal focus 只关联 resolved call graph 上能够到达它的外部入口；
2. 每个 Top-k 只从该 Top-k 实际命中的 oracle roots 生成第二层义务，并排除旧 lane 的 truncation 产物。

结果如下：

| 表示 | 正确 root 条件化源码事实 | 跨边界 |
|---|---:|---:|
| 实验 21 adaptive | 695/720，96.53% | 520/545，95.41% |
| 实验 22 首屏 | 699/720，97.08% | 524/545，96.15% |

实验 22 在相同分母上比实验 21 多恢复 4 项事实。首屏剩余 21 项全部集中于 Maia H-24 的一个第 8 名入口；不是已选函数内部丢失 guard/effect/data，而是宽深调用图中的目标函数尚未进入前 32 个帧。

该修正是在看到验证结果后完成，因此只作为评估口径审计和下一实验的预注册依据，不回写 v1 主评分。

## Continuation 结果

所有未闭合候选统一追加页面，规则保持冻结：

| 累计页面 | 正确 root 条件化覆盖 | 跨边界覆盖 |
|---|---:|---:|
| 首屏 | 699/720，97.08% | 524/545，96.15% |
| 三页 | 706/720，98.06% | 531/545，97.43% |
| 四页 | 713/720，99.03% | 538/545，98.72% |

第四页后只剩 Maia H-24 同一路径末端 7 项。该候选累计展开 128 个函数、输出 845,692 bytes，完整项目事实库为 7,288,935 bytes。结论不是“多翻几页即可忽略效率”，而是：continuation 能逐步恢复深链，但当前成本排序在同成本宽分支上缺乏足够辨别力。

## 数据量

| 产物 | 总 bytes |
|---|---:|
| 实验 22 共享事实库 | 301,691,298 |
| 实验 22 首屏视图 | 248,334,967 |
| 实验 22 合计 | 550,026,265 |
| 实验 20 聚合 facts | 245,454,911 |
| 实验 20 candidate capsules | 820,656,908 |
| 实验 20 合计 | 1,066,111,819 |
| 实验 21 adaptive views | 113,390,591 |

实验 22 首屏视图是实验 20 candidate capsules 的 30.26%；共享库加首屏视图为实验 20 facts + capsules 的 51.59%。代价是首屏视图总量为实验 21 adaptive 的 2.19 倍。全体 1,143 候选的载荷中位比是 11.74%，但 p95 为 59.25%；实际读取的事实库字节中位比为 41.68%，说明逐函数分片解决了 capsule 封闭世界问题，但变量桶和宽路径仍有明显 I/O 优化空间。

## 最终裁决

实验状态为 `complete_with_failed_frozen_primary_and_unavailable_holdout`：

- 共享事实库、按需查询、结构完整性和确定性实现完成；
- 预注册跨边界、结构、稳定性及全体载荷中位数门槛通过；
- 冻结主覆盖门槛未通过，并发现 evaluator 将 layer-1 与 layer-2 混算；
- 事后修正口径下首屏覆盖超过 95%，且优于实验 21 四项事实，但不能据此追认预注册验收；
- 没有 fresh holdout，不能声称新项目泛化。

## 下一步建议

下一实验不应继续增加固定函数预算。更自然的 v2 顺序是：

1. 先冻结经本实验发现的 evaluator 修正：call-connected oracle roots、按实际 recovered root 条件化义务、排除上游 truncation 产物；
2. 保留共享事实库，改进查询优先级，使 caller-context 变化、敏感 effect 的反向 slice、实际参数传播和未闭合边界优先于大批同成本接口/工具函数；
3. continuation 输出改为增量 page，而不是重复累计整份视图；
4. 将变量与 state relation 做更细粒度索引，降低 41.68% 的中位读取比例；
5. 获得新的登记项目后再冻结真正 holdout；在此之前只报告工程回归，不报告泛化率。

机器可读验收结果见 [`evaluation/acceptance-v1.json`](evaluation/acceptance-v1.json)。
