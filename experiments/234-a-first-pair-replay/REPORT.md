# 从 A 的按键写入查找权限参照 B

在实验 202 的 registry_version 236 四份开发快照中，独立提取 A 时，102 个可修改状态的入口有 38 个留下。再检索 B 后，8 个不同的 A 形成 11 个有向函数对。与旧四案完整候选逐对核对，方向、入口位置、谓词和随附效果证据全部一致。沿用实验 207 对 B 的权限适用性裁决，其中 8 对对应 6 个目标 A、4 个 GT。[范围与哈希](manifest.json) · [逐案结果](results/scores.json)

| 开发案例 | 检查入口 | 单独保留的 A | 找到 B 的 A | 全部对 | 符合目标权限的对 |
|---|---:|---:|---:|---:|---:|
| Centrifuge | 39 | 8 | 2 | 4 | 4 |
| INIT | 15 | 5 | 1 | 1 | 1 |
| Maia | 34 | 16 | 1 | 1 | 1 |
| yAxis | 14 | 9 | 4 | 5 | 2 |
| 合计 | 102 | 38 | 8 | 11 | 8 |

## 两步各自提供的证据

| 案例 | A 阶段独立可见的效果 | B 为目标谓词提供的证据 |
|---|---|---|
| Centrifuge | `deposit` 和双参数 `mint` 经持久接收者更新订单额度。持有人键来自 `receiver`，未识别出调用者绑定。 | `withdraw` 和 `redeem` 的同一键位置来自 `owner`，池入口有对应调用者检查。两组入口组合出 4 个参照。跨合约效果以快照中解析到的实现为条件。 |
| INIT | `updateOrder` 按 `_orderId` 改单，另按调用者和 `_posId` 查仓位。第一步也留下了 `cancelOrder`、`fillOrder` 等入口。 | 以 `cancelOrder` 为 B 可对齐相同记录，并提取 `order.initPosId == initPosId` 的归属绑定。 |
| Maia | `manage` 按 token 修改债务。仅凭 A 的记录写入，还需检索适用于 token 的具体准入条件。 | `replenishReserves` 对同一键检查 `isStrategyToken(token)`。16 个第一步候选中只有 `manage` 作为 A 形成函数对。 |
| yAxis | `addStrategy` 和 `removeStrategy` 都按 vault 修改策略记录。 | `reorderStrategies` 对相同 vault 检查 `allowedVaults(vault)`。另 3 对也与旧版一致，其中一对比较 strategy 准入，另两对涉及 `setCap` 和 `setConverter`。 |

本地分支在 A 阶段只要求存在可定位的按键写入。B 提供可迁移的具体谓词，才有条件判断 A 是否缺少等价检查。跨合约分支在 A 阶段已能提出调用者与持有人可能缺少绑定的疑点。两种情形共用先查效果、再找参照的顺序，对单入口提供的证据强度应分别说明。本轮只比较四份开发输入的全量静态候选；没有测试前二排序、其余项目、持有人限制扩展或新 Taint 终审。

## 回放

在仓库根目录运行 `uv run --offline python experiments/234-a-first-pair-replay/run.py`。脚本校验冻结注册表和源码哈希，只提取旧实现中未导出的单入口函数，在临时目录中复用。四份 A 清单全部落盘后，独立进程从这些清单和中性源码查找 B。评分最后读取旧候选和裁决，按多重集核对方向、位置与证据，并逐字节比较本实验已存的中间文件和结果。[两阶段实现](detect.cjs) · [回放及评分](run.py) · [原适用性裁决](../207-pair-taint/judgments.json)
