# ⑥-B 业务配置地址的 Decider 分组预筛

以 registry_version 237、实验 185 的 142 个静态入口为分母。59 个入口有首个 modifier 在执行函数体前强制现有 owner 身份的静态证据。8 个 onlyInitializing 子步骤按源码版本和生产实例归入两个 initialize。28 个仍有门槛的入口与 47 个尚未证明有门槛的入口，各接受一次相同题目的 Decider 预筛。实验 185 的主合约、继承体、引用上下文及原行号完整保留。

## 分组实测

75 份请求均取得固定版本的 Perplexity Decider 有效回执。远端返回 44 个 compliant 和 31 个 concern，out_of_scope、insufficient、失败均为 0。输入 737,720 tokens，输出 75 tokens，服务报告费用为 0。[逐入口路由、置信度与 GT 对照](results.json) · [原始回执](receipts/)

| 静态分组 | 入口 | Decider 排除 | 排除率 | 保留 | 参考 GT 保留／总数 | 误删 |
|---|---:|---:|---:|---:|---:|---:|
| 有其他权限门槛 | 28 | 27 | 96.4% | 1 | 0／0 | 0 |
| 尚未证明有门槛 | 47 | 17 | 36.2% | 30 | 21／22 | 1 |
| 合计 | 75 | 44 | 58.7% | 31 | 21／22 | 1 |

有门槛组仅保留 InvestmentManager.file。两组的 22 个参考根因全部通过静态分流，经过 Decider 后保留 95.5%。从 142 个静态入口到剩余 31 个，少 111 个独立审查入口，其中 8 个是归并。没有对其余入口进行独立真假裁决，无法据此估算最终 Precision。

### #113 的误删发生在 Decider

NFTXVaultFactoryUpgradeable.__NFTXVaultFactory_init 的输入已带有同一初始化流程中的 owner 赋值（1824 行）、下游 onlyOwner setter 的调用与配置写入（3353、3447、3450 行）以及配置后的外调（3382 行）。该权限在本次初始化中取得，无法证明首次调用者预先获授权。回执选择 compliant，选项概率 0.6202，服务 confidence 0.4936。回执只含选择和分数，无法确定模型内部理由。185 静态恢复六项中的 #19、#40、#50、#67、#136 均保留，另 16 个历史参照也全部保留。[问题入口](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3349) · [Decider 回执](receipts/b7973650152eb82a909d4b46a0753235aee89b5abd64d50eba1608742b7dfabf.json)

## 初始化归并与复核口径

ApolloXBscVault.initialize 直接调用 AbstractVaultV2._initialize。HPAY 的 initialize 直接调用 __BaseStaking_init 和 __TaxedStaking_init_unchained，前者再调用 __BaseStaking_init_unchained。另外四个 wrapper 与外层入口共享初始化生命周期，只作为同实例补充上下文。不能从归并推断外层执行了这些 wrapper。[归并清单](cohort.json)

每个入口的所有相关关系都能排除才应选 compliant 或 out_of_scope。concern 与 insufficient 均保留。服务未回或无效回执单列待定。按所选类别路由，不设置信心阈值。参考集为 183 已裁决且仍在 185 队列的 16 项，以及 184、185 静态恢复的 4 + 2 项。22 个根因均按原问题外层入口计分。Decider 保留数仅表示可送后续审查。终审批次为零。

[冻结清单](manifest.json) · [中性问题](questions.json) · [逐入口队列](cohort.json) · [本地独立计分](score.py)

只读核验入口为仓库根目录执行 `uv run --offline python experiments/186-business-config-decider/run.py` 和 `uv run --offline python experiments/186-business-config-decider/score.py`。前者核对输入哈希和已答回执，后者仅在本地与评估材料连接。prepare.py、owner.cjs 和 score.py --save 为重建操作。
