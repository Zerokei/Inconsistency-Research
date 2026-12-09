# 实验 235 · 先找 A 再找 B 的全库回放

**3,734 个可修改状态入口中，第一步保留 801 个 A，第二步为 14 个 A 找到 B，形成 17 个有向函数对。** 与旧版相比，新增 0 对、消失 0 对、方向反转 0 对。17 对的入口位置和完整权限证据逐项一致。本轮模型请求为 0，终审沿用实验 228。[逐对比对及各源码包计数](results/comparison.json) · [实验清单](manifest.json)

## 第一步留下多少 A

| 范围 | 入口 | 首轮 A | 找到 B 的 A | 有向对 |
|---|---:|---:|---:|---:|
| 四个开发案例 | 102 | 38 | 8 | 11 |
| 其余 109 份不同输入 | 3,632 | 763 | 6 | 6 |
| 合计，按 113 份不同输入 | 3,734 | **801** | **14** | **17** |
| 同一结果按 117 个案例展开 | 4,040 | 862 | 14 | 17 |

第一步逐入口识别按键写入，或经受限跨合约调用作用于持有人记录且尚未识别到相应调用者绑定的效果。789 个 A 只满足本地条件，11 个只满足跨合约条件，1 个两者兼具。801 个 A 分布在 95 份输入、213 个叶子合约实例中。按源码 SHA、声明行和函数签名进一步合并，同一函数被多个运行时继承或被多个输入收录时只计一次，共 684 处声明。[第一步完整清单](results/seeds.json.gz)

查找 B 后共有 9 份输入、10 个叶子合约实例产生候选。801 个 A 中的 787 个没有形成符合定义的参照对。四案以外的 763 个 A 只有 6 个找到参照，每个各有一个 B。全库最终有 13 对来自本地分支、4 对来自跨合约分支。[第二步完整输出](results/pairs.json.gz)

## 对照旧队列的 17 个方向

A 是待审入口，B 是提供检查的参照入口。下表按实验 205 的冻结编号列出 B 的具体检查。每一行均通过有向签名、两端源码文件与行号、规范化证据多重集三项比对。跨合约证据还包括接收合约引用、账本、主体与有序键、调用路径和写入位置。比较保留重复证据的次数，忽略证据的展示顺序。完整参数与各对新旧证据哈希见[逐对机器核对](results/comparison.json)。

| 旧编号 | 合约 | A | B | B 提供的检查 |
|---:|---|---|---|---|
| 1 | LiquidityPool | deposit | withdraw | withApproval(owner) 要求 msg.sender == owner，对应 A 的 receiver |
| 2 | LiquidityPool | mint | redeem | withApproval(owner) 要求 msg.sender == owner，对应 A 的 receiver |
| 3 | LiquidityPool | deposit | redeem | withApproval(owner) 要求 msg.sender == owner，对应 A 的 receiver |
| 4 | LiquidityPool | mint | withdraw | withApproval(owner) 要求 msg.sender == owner，对应 A 的 receiver |
| 5 | NOVO | excludeFromReward | includeInReward | _isExcluded[account] 为真 |
| 6 | ROIToken | excludeFromReward | includeInReward | _isExcluded[account] 为真 |
| 7 | MarginTradingHook | updateOrder | cancelOrder | order.initPosId == initPosIds[msg.sender][_posId] |
| 8 | BranchPort | manage | replenishReserves | isStrategyToken[_token] 为真 |
| 9 | MultiRewardsDepot | addAsset | removeAsset | _isRewardsContract[rewardsContract] 为真 |
| 10 | UniswapV3Gauge | addBribeFlywheel | removeBribeFlywheel | isActive[bribeFlywheel] 为真 |
| 11 | RootPort | setCoreRootRouter | initializeCore | isBridgeAgent[_coreRootBridgeAgent] 为真 |
| 12 | WildcatMarketController | resetReserveRatio | setAnnualInterestBips | _controlledMarkets.contains(market) 为真 |
| 13 | Controller | removeStrategy | addStrategy | manager.allowedStrategies(_strategy) 为真 |
| 14 | Controller | removeStrategy | reorderStrategies | manager.allowedVaults(_vault) 为真 |
| 15 | Controller | addStrategy | reorderStrategies | manager.allowedVaults(_vault) 为真 |
| 16 | Controller | setCap | reorderStrategies | manager.allowedVaults(_vault) 为真 |
| 17 | Controller | setConverter | reorderStrategies | manager.allowedVaults(_vault) 为真 |

## 数据范围、终审与复核

检测输入取自实验 203 冻结的 registry_version 247。与 2026-11-26 的 registry_version 249 逐案核对，117 个 test_cases 的源码路径、SHA-256、目标范围、来源和标志均相同。相同输入只运行一次。两个阶段均在本地执行，每份中性输入仅含源码和原编译/目标范围信息。全部 A 落盘后才启动 B 检索，完整有向队列生成后再与 203 的 113 份回执和 205 的旧队列评分。继承 203 的分析范围和前端解析能力。[筛选协议](protocol.md) · [原始分母及解析限制](../203-guarded-write-pair-volume/REPORT.md)

首次运行在 BAFCToken 的旧 Solidity 输入中断，原包装器依赖错误堆栈字符串识别隐式类型，未能识别编译器的错误输出。按 203 的重试条件更正包装器后重新执行完整两阶段。BAFCToken 与 Wallet 在两个阶段均使用历史推断类型兼容分支，均产生零对。113 份输入最终全部完成。

只读复算了实验 228 的 17 份历史回执，7 个报警中 4 TP、3 FP，对应 Centrifuge #7、INIT #89、Maia #97、yAxis #171 四个目标根因。这里的等价性指该数据集的静态结果。该回放没有测量 Taint 重复运行时的稳定性或全库未知漏洞召回率。[原终审与裁决](../228-pair-reportability/REPORT.md)

在仓库根目录运行以下只读检查。第一条校验本实验冻结文件的哈希，第二条从两阶段产物重新计算逐对差异并与已存比对结果核对，第三条从 228 既有回执复算历史成绩。

```sh
(cd experiments/235-a-first-pair-corpus && shasum -a 256 -c SHA256SUMS)
uv run --offline python experiments/235-a-first-pair-corpus/compare.py
uv run --offline python experiments/228-pair-reportability/review.py verify
```

需要从源码重建时，给 run.py 传入空目录，再用 compare.py 对重建目录运行 --write。加 --check-registry datasets/manifest.json 可另核对当前数据清单的源码范围。
