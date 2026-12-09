# 四个历史未覆盖案例的权限参照验证

在 registry_version 236 的四份开发快照上，相同的每合约前二预算，实验 176 的共同写入基线完整找回 1/4，本轮加入写入对象上的权限谓词后完整找回 2/4，另有 1/4 部分找回。两处新进前二的入口是 INIT 的更新和 yAxis 的删除。排名只接收中性源码及旧版源码候选，程序对每对尝试两个方向。开发者已知案例。结果衡量找回登记 A 及其正确 B，未覆盖其他项目或衡量端到端漏洞报警。[规则](protocol.md) · [输入、源码哈希与评分口径](manifest.json)

| 案例与入口 | 176 基线名次 | 196 有方向名次 | 同一授权是否适用 |
|---|---:|---:|---|
| #89 INIT · updateOrder ← cancelOrder | 3 | 1 | 两端由调用者选仓位和已有订单，分别改写条款或撤单；B 核对订单归属于该仓位。A 已查到调用者的仓位，但未将其与订单绑定。fillOrder 则从所选订单取仓位并按存储条款成交，未进入候选。[A](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3394) · [B 与成交](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L3251) |
| #97 Maia BranchPort · manage ← replenishReserves | 2 | 1 | 以 token 为键的债务在借出、归还两侧分别增加、减少。A 已检查策略调用者对该 token 的资格，B 还检查该 token 当前处于准入集合。修复版把这一项补入 A 的 modifier。[两端](../../datasets/test_cases/maia-2023-05-h1/buggy/BranchPort.sol#L1253) · [修复](../../datasets/test_cases/maia-2023-05-h1/fixed/src/ulysses-omnichain/BranchPort.sol#L415) |
| #171 yAxis · addStrategy、removeStrategy ← reorderStrategies | 23、30 | 3、2 | 三者均按传入的 vault 更改策略列表。B 同时要求 vault 已获 manager 准入；两个 A 均已有 onlyStrategist，仍缺 vault 准入。完整命中需两对。第一名是 removeStrategy ← addStrategy，其差异是 strategy 的准入，只能解释另一项资格，无法修复目标 vault 的缺失检查。[增](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L101) · [删](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L172) · [重排](../../datasets/test_cases/yaxis-m13/buggy/Controller.cf7d9448.sol#L215) |
| #7 Centrifuge · deposit、mint ← withdraw 或 redeem | 均未入榜 | 均未入榜 | B 在池入口用 withApproval(owner) 核对调用者。映射到 A 时，被消费额度属于 receiver。四个入口委托 InvestmentManager 修改权益账本，池内缺少共同写，无法由本轮筛法生成目标对。在管理器单独发现写入也无法恢复池入口的授权主体。[池中授权](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L97) · [领取入口](../../datasets/test_cases/centrifuge-m4/buggy/centrifuge-LiquidityPool.sol#L139) · [额度写入](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L885) |

四份快照有六个叶子合约，旧候选共 81 对，本轮筛出 7 对。MarginTradingHook 和 BranchPort 分别为 1 对，Controller 为 5 对，另外三个合约为 0。每合约前二实际提交 4 对，前三提交 5 对；按至少一个目标入口找回，前二从 1/4 升为 3/4。按完整机制计，前一从 0/4 升为 2/4，前三与无预算上限均为 3/4。Controller 第 4、5 名分别为 setCap、setConverter 对 reorderStrategies，均未计入原 GT。其他候选未进行独立漏洞裁决。[逐对输出](rankings/)

三个可在本地配对的案例都已有相关权限检查。将条件限成“A 整个入口完全没有鉴权”会排除这三项。对目前的语法实现，准入查询以一元布尔表达式近似，使用相同参数名或存储键作静态对齐，谓词有效性仍须复核。可识别显式前置检查和 modifier，无法一般性证明替代鉴权、任意 helper 或权限适用性。yAxis 的结果显示，存在不同权限谓词与共享多个子字段，也可能选中另一个受保护对象。

## 核验

在仓库根目录运行 `uv run --offline python experiments/196-guarded-write-pairs/verify.py`，只读核对登记快照、四份源码批次、上游程序、全榜输出哈希和各 A 的有方向名次。重建时以 `uv run --offline python experiments/176-common-write-pairs/prepare.py <新目录>` 准备匿名输入。对 S02、S10、S11、S16 分别运行 `node experiments/196-guarded-write-pairs/rank.cjs <新目录>/<S编号> experiments/176-common-write-pairs/rankings/<S编号>.json`，将标准输出与本实验同名榜单比较。
