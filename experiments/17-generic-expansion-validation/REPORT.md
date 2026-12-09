# 实验 17：通用扩张规则的全余集验证报告

## 结论

实验 16 的 v2 扩张在**规则实现层面是通用扩张**：冻结代码中没有案例 ID、合约/函数专名、分类、finding、报告或 Oracle 分支；91 个新增案例使用完全相同的关系类型和 limits；将 3 个不同年代/来源案例的 `case_id` 替换为匿名值后，去除 provenance 字段的事实输出逐字节相同。

但更多 GT 验证同时否定了“当前扩张已经普遍充分”这一更强结论：固定 registry 的其余 91 个纳入案例全部运行后，87 个成功提取；人工排除 5 个错误或冗余的缺失上下文 span 后，只有 78/91 个案例达到证据完整，9 个已成功提取的案例仍缺 12 个 witness 必需锚点，另有 4 个案例因环境/编译上下文失败未进入事实评估。

因此准确结论是：

> **v2 没有专案特例，但统一 top-k 排序和预算仍会漏掉新 GT 所需证据。通用性审计通过，普遍证据充分性验收不通过。**

本实验没有修改扩张规则来追逐这 91 条结果；这些失败只能作为未来 v3 的开发集，不能回写 v2 后继续把同一集合称作未见验证。

## 样本与冻结

当前 manifest SHA-256 为 `4a254ccd…bb2a`，共有 117 个纳入 `test_cases`：

- 实验 16 已使用 26 个；
- 本实验使用剩余全部 91 个，不做结果导向抽样；
- 45 个 Code4rena、46 个 DeFiHackLabsCVEs；
- 每案均有登记 buggy Solidity、唯一 `source_checked` finding 和冻结编译上下文；
- 运行前逐字节验证 325 个登记源码证据 span 的文件 SHA、行号与 quote；
- 实验 16 扩张器 SHA-256 固定为 `cc3d9635…fba7`，物化器固定为 `0011f4ce…5e9`。

Oracle 只用于导航和事后评估，不进入扩张器。focus 仍属于 evaluation navigation，因此本实验验证的是“已知待审计函数后的子图充分性”，不是自动候选发现率。

## 为什么可以称为通用规则

规则级审计包含九项检查，全部通过：

1. v1 基础提取器、v2 扩张器及物化器哈希均与冻结值一致；
2. 新验证集严格等于 117 条纳入案例减去实验 16 的 26 条；
3. 91 个计划只有一套 limit profile；
4. 扩张器不读取 `datasets/`、evaluation reference、ground truth、分类或 finding；
5. 扩张器源码没有任何 117 个 case ID 字面量；
6. 扩张器源码没有 Oracle 中合约名或函数名的专案字面量；
7. 扩张依据仅为 caller/callee、共享状态、同合约、同源邻近、共同 modifier、独立编译根摘要及新增 callee 闭包；
8. 编译兼容层只按 solc-js API 能力分支；
9. Basin、Holograph 和旧版 0.4.24 案例的匿名 `case_id` 重跑均保持归一化事实逐字节一致。

这能排除“识别到某个项目名后补某条边”的实现，但有限样本无法数学保证对所有未来项目泛化。

## 导航元数据漂移

第一次 91 条运行得到 82 success / 9 failed，其中 5 条失败来自 evaluation location 漂移，而不是扩张失败。例如 RewardVault 的元数据把 `initialize()` 标到另一个文件的 `}` 和接口声明处。

第一次运行保持不变。随后新增通用、版本化的位置适配：

1. 优先精确 `source path + line`；
2. 失败后按编译得到的 `contract + function identity`；
3. 再退到同一具名 contract 的最近函数；
4. 不含任何 case 分支。

统一重跑后 87 success / 4 failed。87 个成功案例中，78 个使用精确位置，9 个使用通用 identity/nearest fallback。这个修复只处理 focus 身份，不改变 v2 扩张排序或预算。

## 结果

### 提取结果

| 指标 | 结果 |
|---|---:|
| 新增 GT case | 91 |
| 成功提取 | 87/91（95.60%） |
| 环境/编译失败 | 4/91 |
| 精确位置导航 | 78 |
| 通用 identity fallback | 9 |

四个失败为：

- 2 个：npm 的 `solc@0.8.1` 实际自报 0.8.0，严格版本校验拒绝；
- 1 个：PoolTogether 冻结上下文缺少 PRB Math import；
- 1 个：旧 0.4.10 编译输出与当前 standard-JSON 前端不兼容。

失败均保留在 91 的分母中，没有改用邻近编译器冒充成功。

### 源码证据覆盖

| 口径 | 锚点 | 完整案例 |
|---|---:|---:|
| 原始 source-span 口径 | 291/325（89.54%） | 74/91（81.32%） |
| 对 17 个缺口人工复核后 | 291/320（90.94%） | 78/91（85.71%） |
| 仅成功提取案例、复核后 | 291/303（96.04%） | 78/87（89.66%） |

五个被剔除的缺失 span 是：

- 一个仅含 SPDX、pragma 和 contract header 的冗余前置上下文；
- Ethena 将 `_spendAllowance` 错标为 IERC4626 接口头和事件；
- Lybra 将 GovernanceTimelock `checkRole` 错标为 IEUSD transfer 接口；
- Wildcat 的一行 contract 声明和 errors/events interface，与已保留的完整 controller surface 重复。

这里只重新裁决了 17 个未覆盖 span。其余已覆盖 `source_checked` span 均完成字节核验，但本实验没有逐条重新审查其语义角色；因此不能把 291 个命中理解为 291 个语义 Oracle 都重新认证无误。

## 真正的扩张缺口

9 个已成功提取案例仍缺 12 个必要锚点：

| Case | 缺失内容 |
|---|---|
| BendDAO H-07 | 中标人 `lastBidder` 的状态绑定 |
| ERC2771/Multicall case | `burn()` 对 `_msgSender()` 的使用 |
| Fantom helper case | 标准 `transferFrom` allowance 边界 |
| Holograph M-01 | `onlyOwner`、尾部 sender 解码、代理追加 `caller()` 三段 |
| Lens M-04 | Hub 正常 `unfollow` 的 owner/delegated-executor 约束 |
| Spartan M-03 | `countVotes()` 的投票权状态效果 |
| Tapioca H-19 | LayerZero 来源校验与目标链 `_creditTo` 效果 |
| TraitForge M-08 | ETH 分配目标分支 |
| Vader H-14 | direct liquidity removal 的 `msg.sender → member` 绑定 |

12 个锚点中 12 个已经存在于全局函数索引，但未得到详细展开；9 个案例全部显式触发了 policy-neighbor、secondary-root、function、effect、data-edge 或 variable 的统一上限。因而这批失败主要是**通用排序与预算截断失败**，不是缺少某个项目专用的识别条件。

## 规模

| 指标 | v2 新增验证中位数 | 最大值 |
|---|---:|---:|
| facts bytes | 717,138 | 1,998,000 |
| capsule bytes | 680,961 | 1,505,212 |

即使当前中位 capsule 已接近 0.68 MB，仍有 9 个案例因统一预算未展开必要函数。继续简单提高全局上限会进一步放大输入，却不能保证最相关证据优先进入。因此下一版不应靠“再加若干邻近条件”修补。

## 对下一版的约束

本实验给出的 v3 开发方向是：

1. 把这 9 个失败案例明确降格为 development，不再冒充 validation；
2. 用关系分量和未解析调用按需扩张，替代全局 top-k policy neighbor；
3. 对 caller identity、authorization guard、asset/state effect 和合法近邻分别保留独立预算，避免大量 data edge 挤掉授权边界；
4. 先做 witness-preserving 压缩，再允许下游按稳定 ID 请求细节；
5. 另取未参与 v3 规则形成的新 GT 做真正验证；
6. 自动 focus 选择必须另测，不能由本实验的导航成功率代替。

在新验证集出现前，不能声称 v3 泛化，也不能把本实验的 78/91 当作 Detector recall。

## 产物

- `evaluation/generality-audit-v1.json`：规则级通用性审计；
- `evaluation/case-id-invariance-v1.json`：匿名 case ID 变形测试；
- `evaluation/navigation-resolution-v2.json`：精确位置与通用 fallback 记录；
- `evaluation/coverage-v1.json`：325 个 span 的逐锚点覆盖；
- `evaluation/gap-adjudication-v1.json`：17 个缺口的人工复核；
- `evaluation/case-matrix-v1.json`：91 案例终态矩阵；
- `evaluation/summary-v1.json`：机器可读汇总。

本实验模型调用为 0，未修改数据集、GT、分类、实验 16 或网页。
