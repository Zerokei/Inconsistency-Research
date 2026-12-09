# 实验 24：授权影响闭包与轻量关系候选

## 结论

这轮小样本快速诊断支持继续沿“项目级事实库 → 授权影响闭包 → 延迟关系展开”的方向研究，但不支持把当前闭包直接当成全量硬过滤器。

在 5 个高负载 finding 与 4 个结构回归案例上：

- 生产侧 9/9 成功，0 模型调用；
- 10/10 个已知 focus、19/19 个调用连通根均被恢复并保留；
- 19/19 个根都能通过 Relation Stub 按需重建包含 focus 的路径；
- 0 个已知根收到 `certified_filtered` 证书；
- alias、virtual dispatch 与 constructor lifecycle 三类实验 23 基础图缺口均得到通用修复；
- v2 关系编码相对实验 23 同组 `static_portfolio`，逻辑关系项从 6,547 降至 5,711（-12.8%），候选表示从 5,339,114 B 降至 4,405,981 B（-17.5%）；
- 对 5 个高负载 finding 单列，关系项减少 13.2%，表示字节减少 20.1%；
- 但闭包仅签发 188/1,159 个规范入口的过滤证书，且 Maia、TraitForge 与四个小型结构回归项目的表示字节没有逐案下降。

因此，阶段一的图修复成立；阶段二可以作为保守裁剪层，但当前裁剪力度有限；阶段三的共享字典压缩在大型项目总体有效，却还不是对所有项目都稳定占优的最终表示。

## 范围与隔离

本实验固定 registry 203，使用实验 22 的 focus-free 项目事实库。生产实现只读取项目 catalog、catalog 绑定的 buggy 源码和通用配置，不读取 GT、报告、分类、fixed、known focus 或实验 23 评估结论。

开发集不是盲测集。Holograph M-01、Maia M-19、Vader M-01、TraitForge H6/M17 用于高负载诊断；BendDAO H-07、P404、Ethena M-01、Stader H1 用于已知结构缺口回归。结果不能外推为 117 案召回率、新项目泛化率或漏洞检测率。

生产侧不输出 `expected_authorization` 或漏洞判定。GT 仅由独立 evaluator 用于检查路径保留、错误过滤和按需展开。

## 实现

### 1. 通用基础图修复

- **Exact alias identity**：仅在 canonical name、function kind、signature 与精确源码 span SHA-256 全部相同时，建立跨 compilation unit 的实现身份映射。alias 边是证据身份边，不冒充真实 runtime call，并在路径中标记为 synthetic boundary。
- **Conservative virtual dispatch**：同一 compilation unit 内，基函数包含 `virtual`、派生同签名函数包含 `override`、继承关系成立且调用不是 `super` 时，补充保守 dispatch candidate。
- **Lifecycle entry**：implemented、target-scope、external-entry 的 constructor、fallback、receive 与普通 function 使用同一入口规则。

核心实现没有 case ID、项目名、目标函数名或固定 function ref 分支。隔离与专案字面量审计为 0 violation。

### 2. 授权影响闭包

闭包种子包括敏感效果、guard、modifier 与 lifecycle；若影响函数读取状态，则通过 state writer/reader 关系加入 writer，再做反向调用祖先闭包直至固定点。

入口分为：

- `relevant`：入口位于影响闭包；
- `uncertain`：尚不能证明相关，但路径含 unresolved 或保守 dispatch ambiguity；
- `certified_filtered`：既不在影响闭包，也没有上述不确定性，并附 `no_authorization_influence_path` 证书。

9 案共有 1,175 个原始入口实现，经 alias identity 归一为 1,159 个规范入口；905 个 relevant、66 个 uncertain、188 个 certified-filtered，保留 971 个。

### 3. Relation Stub v2

逻辑关系仍按 `(entry, effect kind, protected-object candidate)` 建立，不为了压缩改变关系或路径。v2 只做无损因子化：

- protected object、authorization profile、relation family 使用共享字典；
- 6,594 次 sink 引用归并到 994 个项目内唯一 sink；
- 5,711 个逻辑 Stub 复用 1,842 个 evidence set，平均每个 evidence set 服务 3.10 个 Stub；
- 5,711 个 Stub 复用 124 个 boundary profile，平均每个 profile 服务 46.06 个 Stub；
- 完整调用路径不预物化，只在查询某个 Stub 时恢复。

闭包入口部分为 853,104 B，关系索引部分为 3,552,787 B，合计 4,405,981 B。v1 未因子化表示为 6,215,415 B；v2 在逻辑关系数和逐案路径结果不变的情况下再减少 29.1%。

## 逐案结果

| 样本 | Exp23 入口 | 规范入口 | 保留 / 过滤 | Exp23 items | Stub | Exp23 bytes | v2 bytes | GT 路径 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| BendDAO H-07 | 12 | 15 | 13 / 2 | 70 | 91 | 53,459 | 97,505 | 通过 |
| P404 | 28 | 29 | 20 / 9 | 90 | 89 | 60,949 | 85,867 | 通过 |
| Ethena M-01 | 54 | 56 | 37 / 19 | 119 | 94 | 82,046 | 109,519 | 通过 |
| Holograph M-01 | 386 | 411 | 375 / 36 | 2,216 | 1,791 | 1,829,598 | 1,396,088 | 通过 |
| Maia M-19 | 186 | 200 | 172 / 28 | 695 | 669 | 519,166 | 599,897 | 通过 |
| Stader H1 | 4 | 5 | 5 / 0 | 18 | 12 | 11,661 | 13,384 | 通过 |
| TraitForge H6 | 118 | 127 | 97 / 30 | 416 | 419 | 292,192 | 390,802 | 通过 |
| TraitForge M17 | 118 | 127 | 97 / 30 | 416 | 419 | 292,140 | 390,222 | 通过 |
| Vader M-01 | 179 | 189 | 155 / 34 | 2,507 | 2,127 | 2,197,903 | 1,322,697 | 通过 |
| **总计** | **1,085** | **1,159** | **971 / 188** | **6,547** | **5,711** | **5,339,114** | **4,405,981** | **9/9** |

实验 24 的规范入口包含实验 23 旧入口规则遗漏的 lifecycle 与继承入口，因此“规范入口 1,159”不能直接解释为比 1,085 多出重复候选；可比较的是闭包后保留入口、逻辑关系项与表示字节。

19 条 GT 根的单次按需展开载荷合计 110,483 B，中位 5,429 B，范围 600–13,975 B。这里测量的是已知根查询成本，不是自动排序后的平均 LLM 输入成本。

## 两次开发修正

### Evaluator v1 → v2

首次 evaluator 得到 8/9，通过失败的是 Ethena。生产图实际已补出 `withdraw/redeem → StakedUSDe._withdraw` 的 virtual dispatch，但旧实验 19 的 `entrypoint_refs` 没有登记 `withdraw/redeem`；v1 evaluator 又把该旧清单当成硬边界，因而错误报告无根。

修正后的通用规则是：优先使用登记入口；若登记入口无一能在新图上到达 focus，则从所有 target-scope 外部入口按调用图恢复。v1 失败结果保留，v2 没有改生产规则，恢复 9/9。

### Relation v1 → v2

v1 已保留全部 19 个根，但 6.22 MB 表示比实验 23 同组候选多 16.4%。检查发现主要浪费来自每个 Stub 重复保存 entry principals、boundary、sink/effect evidence handle。v2 把重复信息提取为共享字典，关系 ID、闭包状态与展开结果保持不变，表示降至 4.41 MB。

## 稳定性与验证

- 正常与反转 shard 输入的 9/9 生产语义输出逐字节一致；
- 6 项回归测试通过，覆盖 alias、P404/Ethena virtual dispatch、constructor entry、v1/v2 展开等价、输入顺序稳定与过滤证书；
- 生产隔离审计通过，0 violation；
- v1 生产实现经当前代码重放仍与已保存 v1 语义输出 9/9 一致；
- 没有模型调用，没有改动数据集、GT、分类、既有实验或网页。

## 局限与下一步

1. 这是看过结果的 9 案开发诊断，没有 fresh holdout。
2. 188 个证书只证明“在当前静态事实与不确定性模型下没有授权影响路径”，不证明函数业务上无关，更不证明安全。
3. alias identity 会把字节完全一致的实现当作证据等价节点；其 synthetic 边必须继续保留不确定性标记，不能被解释为真实部署调用。
4. v2 的总体字节收益主要来自 Holograph 与 Vader；Maia、TraitForge 和小型回归项目仍有字典固定开销，说明关系数量问题尚未根治。
5. 当前实验不排序、不卡 Top-k，也未测 LLM 对 Stub 的语义判别效果。

下一轮快速迭代不应立刻跑 117 案。更有价值的是继续在这几个高负载项目上研究“entry–relation incidence 的分组/延迟枚举”：保留可查询的完整尾部，但首屏只物化关系 family、入口授权 profile 与少量差异边。只有在关系数量和逐案字节都更稳定下降、且 19/19 根不回退后，才值得冻结规则并扩大样本。
