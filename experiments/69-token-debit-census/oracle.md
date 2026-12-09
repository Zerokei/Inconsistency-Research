# 代币扣款候选的历史 GT 复核

## 复核口径

范围固定为 registry 203、实验 68 的 120 个在研机制。只把“既有同质化代币账本中，扣减账户可独立于发起者，且源码未验证该持有人对本次扣减的 allowance 或等价授权”的机制记为 `direct_missing_holder_authorization`。`transferFrom` 有 allowance、但上层可以滥用该额度，另记为 `allowance_use_binding`。金库份额、池内记账、NFT、铸造、清算或授权拒绝不自动等同于 ERC20 账户扣款。

六个历史候选的源码和摘要支持直接扣款归类。142 与 143 使用同一 Vader `transferTo(tx.origin, ...)` 设计，计为两个 token ledger 实例、一个实现设计。其余机制按实验 62 的对象与效果摘要逐项排除；涉及代币余额的已知邻近机制再对照登记 finding 和相关 Solidity 源码。058 BTC2X/B2X 改写 `owner` 状态，不是余额扣减，排除。

`reference.json` 对120个机制都保留了原摘要、身份和源码引用。分类分布为：直接代扣6，已有 allowance 但上层使用/主体绑定问题9，其他非代扣机制105。其他项逐条保留冻结摘要及源码引用，不用“Pool”“Vault”“balance”等词面判断资产归属。边界最相关的 034、057、068、123、133 另有逐项说明。

## 直接扣减他人 ERC20 余额而缺持有人授权

| GT | 入口及实际扣减 | 授权对照 | 结论 |
|---|---|---|---|
| 041 SafeMoon | `Safemoon.burn(from, amount)` 将指定 `from` 传给 `_tokenTransfer`，最终在 `_transferStandard` 减少 `_rOwned[from]`。`burn` 没有 allowance 检查。 | `Safemoon.transferFrom` 对同一付款账户执行 `_allowances[sender][_msgSender()]` 扣减。另有受 migration 地址约束的迁移入口，属于不同业务入口。 | 直接候选 |
| 016 ShadowFi | `burn(account, amount)` 调 `_transferFrom(account, DEAD, amount)`，减少指定账户余额。 | `transferFrom` 对第三方余额检查 allowance；`burn` 未做此检查。另有固定从调用者扣款的回购路径。 | 直接候选 |
| 028 NOVO | `transferFrom(sender, recipient, amount)` 对参数指定的 sender 扣款。 | allowance 扣减代码整段被注释，实际路径仍执行余额与锁仓检查。本人 `transfer` 固定从 `msg.sender` 扣款。 | 直接候选 |
| 076 Reaper Farm | `redeem(shares, receiver, owner)` 进入 `_withdraw`，`_burn(owner, shares)` 减少指定 owner 的份额余额。 | 同一份额合约的 `transferFrom` 有 `_spendAllowance`；`redeemAll` 固定 owner 为调用者。该项是 ERC4626 份额，不是底层资产 ERC20 的第三方扣款。 | 直接候选，单列 share ledger |
| 142 USDV | `transferTo` 选择 `tx.origin` 作为扣款账户。 | `transferFrom` 对 `sender` 扣减当前 `msg.sender` 的 allowance。合约中间调用使 `tx.origin` 与代币看到的直接调用者不同。 | 直接候选，tx.origin 设计 |
| 143 VADER | VADER 实现的 `transferTo` 同样按 `tx.origin` 扣款，并经过其转账与费用逻辑。 | 同一 token 的 `transferFrom` 扣减 `allowance[sender][msg.sender]`。 | 直接候选，与 142 共用设计 |

源码锚点与 SHA-256 见 `reference.json`。

## 合法或不同类别的对照

| 对照 | 入口和源码依据 | 用途 |
|---|---|---|
| ERC20 `transferFrom` | 标准说明，非本人扣款须有持有人授权机制。[EIP-20 §transferFrom](https://eips.ethereum.org/EIPS/eip-20#transferfrom) | 检查代币层 spender/owner allowance。 |
| SafeMoon 受限迁移 | `Safemoon.migrate(account,amount)` 要求 `msg.sender == migration`，之后执行 `_migrate(account,amount)`，见 `MainContractFlattened.sol` L1649、L1655。 | 展示由配置项目角色支撑的账户迁移，不是普通代扣的 holder allowance。 |
| Reaper 本人赎回 | `ReaperVaultV2.redeemAll()` 以调用者作为 owner，见 `MainContractFlattened.sol` L2447；公开 `redeem(shares,receiver,owner)` 则接收独立 owner，最终余额写入在 L1388。 | 本人赎回与指定他人份额的对照。 |
| Ethena 代赎实现 | `_withdraw` 在 `caller != owner` 时先 `_spendAllowance(owner, caller, shares)`，之后 `_burn(owner, shares)`。[StakedUSDe.sol L3063](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3063) | 有效代赎按将被销毁的 share 数量扣 allowance。 |
| Quixotic 已签买单 | `fillBuyOrder` 校验买方对订单字段的签名；卖单则校验卖方签名。source `MainContractFlattened.sol` L1677–1695、L2010–2032。 | allowance 不是唯一授权证据，持有人签名可授权具体付款指令。此项为已登记 GT，但适合作等价授权逻辑对照，不作为干净负例。 |
| Rikkei 清算 | `liquidateBorrowFresh` 调 Comptroller 校验清算资格；`seizeInternal` 计算并写入借款人与清算人的份额余额，源 `MainContractFlattened.sol` L2146、L2240、L2261、L2275。 | 说明协议条件可构成不同于 allowance 的扣减依据。该合约本身是登记 GT，不能当 clean negative，仅作规则边界样本。 |
| 058 BTC2X/B2X | 受限 `transferOwnership` 与公开 `owned` 都改写同一个 `owner`，见 `MainContractFlattened.sol` L35、L44。[逐案对照](../../misc/planning/f1-review-after-fixed-patterns.md#L35) | 排除。其受保护对象是权限状态，不是可扣减余额。 |
| 055 Bancor、077 Quixotic、008 Connext、004 Behodler、095 LiquidXv2Zap、026 Biswap、166 Vader V2、023 Chainge、173 Yield | 这些登记机制的相关路径已有 spender allowance，争议在于外层谁能指示 spender 使用授权、付款人/受益人是否绑定。详细摘要见[代币扣款与委托授权 GT 对照](../../misc/planning/token-authorization-case-comparison.md#协议已有代币额度谁有权指挥协议使用)。 | 归 `allowance_use_binding`，不计入“代币层缺 allowance”的正例。 |

## 现有摘要中排除项的检查方式

实验 68 的每一条 mechanism row 均映射到实验 62 的 canonical identity 与 `object_anchor`、`transition`、`rationale`，并保留对应 finding、已登记源码哈希和 source refs。六项直接候选逐个核对了入口、实际账本写入及 allowance 对照源码。其余摘要按登记保护对象和转换归为其他，不将词面相似当作资产类别，也不把摘要级排除当作函数路径安全证明。

最重要的扩展边界是 133。若“token”严格指 ERC20 余额/份额，直接候选是六项。若把任何可赎回权益都纳入，包括 Vader 的 `mapTokenMember_Units[token][member]`，结论至少扩展到协议自有份额的一类候选；授权依据要检查 `lockUnits` 的调用角色和路由语义，不能套用 ERC20 allowance。034、123 也表明可兑现奖励/治理权益可以遭第三方核销或改变，但它们不是直接余额扣款，需单独定义权益消耗模式。

计数单位采用机制，而非 finding 数。实验 68 的 120 个机制中，直接候选为 6 个机制编号：016、028、041、076、142、143；142/143 的实现共享同一 `tx.origin` 设计。该判断是对冻结历史摘要和已登记源码的人工复核，不代表静态扫描召回率，也没有对其他项目源码发起新目标搜索。
