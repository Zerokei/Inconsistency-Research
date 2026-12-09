# 两组前五的全部函数对与一次共同源码复核

名次为各源码包内名次，破折号表示该组未选入。前三列保留完整函数签名以区分重载。模型结论沿用原回复，定向登记复核见报告。

## 20 AISPACE

| 入口一 | 入口二 | 论文重建 | 对齐版 | 源码复核 |
|---|---|---:|---:|---|
| `AISPACE/renounceOwnership()` | `AISPACE/transferOwnership(address)` | 1 | 1 | 现有规则相容。两者都要求当前 owner 操作，但决定不同：renounceOwnership 放弃所有权并允许将 owner 设为零地址，transferOwnership 则移交给非零地址。该差异对应放弃与移交两种合法操作，不应互相迁移限制。 |
| `AISPACE/transfer(address,uint256)` | `AISPACE/transferFrom(address,address,uint256)` | 2 | 2 | 提出迁移。transferFrom 的 allowance 只授权从 from 转出代币；但其进入普通转账分支时，以 PendingBrun[from] 为金额调用 burn()，而 burn() 销毁的是调用者（spender）的代币。应使该待销毁金额作用于 from，避免授权转账额外扣减 spender 资产或因其余额不足而误拒；transfer 中调用者与 from 相同，掩盖了这一主体错位。 |
| `AISPACE/pause()` | `AISPACE/unpause()` | 3 | 3 | 现有规则相容。两者都由 owner 操作；pause 仅在未暂停时生效，unpause 仅在已暂停时生效，是相反状态阶段的管理操作，现有授权相容。 |
| `AISPACE/renounceOwnership()` | `AISPACE/setMarketAddress(address)` | 4 | 5 | 无可比授权。renounceOwnership 放弃合约控制权，setMarketAddress 配置市场合约地址；二者修改的对象及决定不同，仅共享 onlyOwner 不构成可比的授权关系。 |
| `AISPACE/setMarketAddress(address)` | `AISPACE/transferOwnership(address)` | 5 | — | 无可比授权。setMarketAddress 修改市场合约地址，transferOwnership 改变合约控制权；虽然两者都要求 owner，操作对象和决定不同，源码没有足以迁移非零地址限制的授权关系。 |
| `AISPACE/burn(uint256)` | `AISPACE/burnFrom(address,uint256)` | — | 4 | 现有规则相容。burn 只销毁调用者自己的代币，不需第三方授权；burnFrom 销毁指定账户代币前检查调用者对该账户的 allowance。双方授权分别对应自有资产操作与合法委托操作，现有保护相容。 |

## 21 AurumNodePool

| 入口一 | 入口二 | 论文重建 | 对齐版 | 源码复核 |
|---|---|---:|---:|---|
| `AurumNodePool/renounceOwnership()` | `AurumNodePool/transferOwnership(address)` | 1 | 1 | 现有规则相容。两者均要求当前 owner 操作并改变所有权状态；transferOwnership 要求新 owner 非零，而 renounceOwnership 明确将 owner 置零，分别对应转交与放弃权限，规则相容。 |
| `AurumNodePool/setTeamFees(uint256)` | `AurumNodePool/setTeamWallet(address)` | 2 | 3 | 现有规则相容。两者均由当前 owner 修改 createNode 使用的团队费用配置，且均为 onlyOwner；setTeamFees 决定转给团队的金额比例，setTeamWallet 决定收款地址，针对不同配置对象的授权政策一致。 |
| `AurumNodePool/setMaxNodes(uint256)` | `AurumNodePool/setTeamWallet(address)` | 3 | 5 | 现有规则相容。两者都由当前 owner 修改 AurumNodePool 的创建配置，且均为 onlyOwner；setMaxNodes 约束创建数量，setTeamWallet 设置创建时收取费用的收款方，针对同一创建流程的不同配置决定，授权条件相容。 |
| `AurumNodePool/setMaxNodes(uint256)` | `AurumNodePool/setTeamFees(uint256)` | 4 | — | 现有规则相容。两者都由当前 owner 修改影响 createNode 的配置，且均为 onlyOwner；一个设定单个用户的节点上限，另一个设定创建费用比例，是不同配置决定而非相互矛盾的授权规则。 |
| `AurumNodePool/renounceOwnership()` | `AurumNodePool/setMaxNodes(uint256)` | 5 | — | 现有规则相容。两者均由当前 owner 操作，但 renounceOwnership 将 owner 置零并终止其后续管理权限，setMaxNodes 则修改节点上限；放弃权限导致之后无法再改上限是角色状态变化，不构成授权缺口。 |
| `AurumNodePool/claimAllNodesReward()` | `AurumNodePool/claimNodeReward(uint256)` | — | 2 | 现有规则相容。两者都只处理 msg.sender 自己的节点并向其支付奖励；单节点入口还要求按 creationTime 在该用户节点中找到目标，全量入口则遍历该用户节点，授权范围一致。 |
| `AurumNodePool/claimAllNodesReward()` | `AurumNodePool/createNode(uint256)` | — | 4 | 现有规则相容。两者都是公开的用户操作并以 msg.sender 作为节点账户：createNode 为调用者创建节点，claimAllNodesReward 只遍历调用者自己的节点并向其付款。创建时的付款和数量限制与领取既有节点奖励属于不同阶段，不要求相同条件。 |

## 82 Ethena

| 入口一 | 入口二 | 论文重建 | 对齐版 | 源码复核 |
|---|---|---:|---:|---|
| `StakedUSDe/grantRole(bytes32,address)` | `StakedUSDe/revokeRole(bytes32,address)` | 1 | 1 | 现有规则相容。两者均要求 DEFAULT_ADMIN_ROLE，且均禁止对 DEFAULT_ADMIN_ROLE 执行变更；区别仅为授予或撤销指定角色，现有授权条件相容。 |
| `StakedUSDe/addToBlacklist(address,bool)` | `StakedUSDe/removeFromBlacklist(address,bool)` | 2 | 5 | 现有规则相容。两者均要求调用者具有 BLACKLIST_MANAGER_ROLE、且 target 不是 owner，并按相同参数选择目标限制角色；一者授予、一者撤销该角色，是相容的增设与解除操作。 |
| `StakedUSDe/deposit(uint256,address)` | `StakedUSDe/withdraw(uint256,address,address)` | 3 | — | 需额外前提。两者都是金库进出操作，但 deposit 对 caller/receiver 检查软限制，withdraw 对 caller/receiver 检查完全限制，且 withdraw 还允许由获授权的第三方代表 owner 操作。缺少限制角色应如何影响入金与退出的业务政策，不能据此迁移条件；角色、方向及委托场景均可能解释差异。 |
| `StakedUSDe/decreaseAllowance(address,uint256)` | `StakedUSDe/increaseAllowance(address,uint256)` | 4 | 2 | 现有规则相容。两者都由调用者修改其对 spender 的 allowance，并经 `_approve` 校验 owner 和 spender 非零；增减方向各有对应的数值检查，未见授权主体不一致。 |
| `StakedUSDe/redeem(uint256,address,address)` | `StakedUSDe/withdraw(uint256,address,address)` | 5 | 3 | 现有规则相容。两者都进入同一 `_withdraw`，对 caller 和 receiver 执行完全限制检查，并由同一逻辑处理 owner 与 caller 不同情况下的 allowance；redeem 与 withdraw 的份额/资产计价差别不改变授权条件。 |
| `StakedUSDe/deposit(uint256,address)` | `StakedUSDe/mint(uint256,address)` | — | 4 | 现有规则相容。两者都将调用者和 receiver 交由同一 `_deposit` 检查软限制，并通过铸造转账钩子拒绝受完全限制的 receiver；差别在资产/份额计价和预览，不构成授权差异。 |

## 85 Gondi

| 入口一 | 入口二 | 论文重建 | 对齐版 | 源码复核 |
|---|---|---:|---:|---|
| `Pool/loanLiquidation(uint256,uint256,uint256,uint256,uint256,uint256,uint256)` | `Pool/loanRepayment(uint256,uint256,uint256,uint256,uint256,uint256)` | 1 | 1 | 现有规则相容。两个入口都以 onlyAcceptedCallers 限制调用者，并将终止信息交给同一贷款终止处理逻辑；清算与正常还款的收款额及费用计算不同，属于业务路径差异，不构成权限缺口。 |
| `WithdrawalQueue/safeTransferFrom(address,address,uint256,bytes)` | `WithdrawalQueue/safeTransferFrom(address,address,uint256)` | 2 | 2 | 现有规则相容。两个安全转账入口都先调用相同的 transferFrom，适用相同的所有者或授权人检查；区别仅在接收方回调携带的数据为空还是由调用者提供。 |
| `WithdrawalQueue/safeTransferFrom(address,address,uint256,bytes)` | `WithdrawalQueue/transferFrom(address,address,uint256)` | 3 | 3 | 现有规则相容。安全转账入口通过 transferFrom 执行与普通转账相同的所有者或授权人检查，随后额外要求合约接收方接受回调；这是接收方兼容性要求，不是授权差异。 |
| `WithdrawalQueue/safeTransferFrom(address,address,uint256)` | `WithdrawalQueue/transferFrom(address,address,uint256)` | 4 | 4 | 现有规则相容。无数据的安全转账入口与普通转账共用相同的所有者或授权人检查，仅额外要求合约接收方接受回调；现有权限相容。 |
| `MultiSourceLoan/emitLoan(LoanExecutionData)` | `MultiSourceLoan/refinanceFromLoanExecutionData(uint256,Loan,LoanExecutionData)` | 5 | 5 | 提出迁移。A 创建的新贷款以 executionData 中的 borrower 为借款人，但校验却以旧贷款的 _loan.borrower 为主体；应像 B 一样按新贷款借款人执行本人调用或签名校验，或在政策只允许原借款人时明确要求两者相同。新借款人的签名仍可支持合法代办调用。 |

## 89 INIT Capital

| 入口一 | 入口二 | 论文重建 | 对齐版 | 源码复核 |
|---|---|---:|---:|---|
| `MarginTradingHook/addStopLossOrder(uint,uint,address,uint,uint)` | `MarginTradingHook/addTakeProfitOrder(uint,uint,address,uint,uint)` | 1 | 1 | 现有规则相容。两个入口都调用 `_createOrder`，以调用人的仓位映射、仓位抵押额度及该仓位的 base/quote 资产为约束；区别仅是创建的订单类型为止损或止盈，未见授权政策冲突。 |
| `MarginTradingHook/increasePos(uint,address,uint,uint,bytes,uint)` | `MarginTradingHook/openPos(uint16,address,address,uint,address,uint,address,bytes,uint)` | 2 | — | 现有规则相容。`openPos` 创建新仓位并将其登记到调用人的本地仓位映射，之后通过与 `increasePos` 共用的内部流程增加仓位；`increasePos` 则只操作调用人已有映射的仓位，二者的不同阶段和权限条件相容。 |
| `MarginTradingHook/addTakeProfitOrder(uint,uint,address,uint,uint)` | `MarginTradingHook/updateOrder(uint,uint,uint,address,uint,uint)` | 3 | 2 | 提出迁移。`updateOrder` 应验证订单所属仓位与调用人的仓位映射一致，并像止盈订单创建时一样限制 `_tokenOut` 为该仓位的 base 或 quote 资产；两项检查分别保护同一订单的仓位控制权及其输出资产选择。 |
| `MarginTradingHook/addStopLossOrder(uint,uint,address,uint,uint)` | `MarginTradingHook/updateOrder(uint,uint,uint,address,uint,uint)` | 4 | 3 | 提出迁移。`updateOrder` 应验证订单所属仓位与调用人的仓位映射一致，并像止损订单创建时一样限制 `_tokenOut` 为该仓位的 base 或 quote 资产；两项检查分别保护同一订单的仓位控制权及其输出资产选择。 |
| `MarginTradingHook/addCollateral(uint,uint)` | `MarginTradingHook/increasePos(uint,address,uint,uint,bytes,uint)` | 5 | 5 | 现有规则相容。两个入口都要求调用人存在对应的仓位映射。`addCollateral` 是向仓位补充抵押，`increasePos` 则借款并执行交换、增加仓位，后者另做健康度检查；操作差异足以解释检查不同，现有调用人限制相容。 |
| `MarginTradingHook/cancelOrder(uint,uint)` | `MarginTradingHook/updateOrder(uint,uint,uint,address,uint,uint)` | — | 4 | 提出迁移。`updateOrder` 应像 `cancelOrder` 一样要求订单所属的 `initPosId` 等于调用人所选仓位映射出的 `initPosId`；两者都修改指定活动订单，且该条件保护同一仓位对订单的控制权。 |

## 92 Lens M-03

| 入口一 | 入口二 | 论文重建 | 对齐版 | 源码复核 |
|---|---|---:|---:|---|
| `FollowNFT/safeTransferFrom(address,address,uint256,bytes)` | `FollowNFT/safeTransferFrom(address,address,uint256)` | 1 | 1 | 现有规则相容。无数据的安全转移直接委托给带数据版本并传入空数据，因此两者使用相同的所有者或授权者检查、转移逻辑和接收者检查，现有保护等同。 |
| `FollowNFT/wrap(uint256,address)` | `FollowNFT/wrap(uint256)` | 2 | 2 | 现有规则相容。两个入口都调用同一内部包装逻辑，并要求调用者是关注者资料的所有者；带接收者的版本拒绝零地址，而无接收者版本有意以零地址哨兵选择资料所有者作为接收者，二者政策相容。 |
| `FollowNFT/safeTransferFrom(address,address,uint256,bytes)` | `FollowNFT/transferFrom(address,address,uint256)` | 3 | 3 | 现有规则相容。带数据的安全转移与普通转移均以代币所有者或获授权者为调用条件；前者还按安全转移语义检查合约接收者，不能据此要求普通转移也执行该检查。 |
| `FollowNFT/safeTransferFrom(address,address,uint256)` | `FollowNFT/transferFrom(address,address,uint256)` | 4 | 4 | 现有规则相容。两个入口都要求调用者是代币所有者或获授权者，并转移同一 FollowNFT；安全转移额外检查合约接收者，普通转移不执行该回调，属于入口操作语义不同而非授权缺口。 |
| `FollowNFT/burn(uint256)` | `FollowNFT/unwrap(uint256)` | 5 | 5 | 现有规则相容。两者都要求代币所有者或获授权者，但决定不同：burn 会清除现存关注关系后销毁代币，unwrap 则仅允许有关注关系的代币并调用基类销毁逻辑；状态条件与后续处理各自对应不同生命周期操作，未显示授权政策冲突。 |

## 94 Lens M-08

| 入口一 | 入口二 | 论文重建 | 对齐版 | 源码复核 |
|---|---|---:|---:|---|
| `LensHandles/safeTransferFrom(address,address,uint256,bytes)` | `LensHandles/safeTransferFrom(address,address,uint256)` | 1 | 1 | 现有规则相容。无 data 的重载直接调用带 data 的重载，因此二者沿用相同的调用者授权和转移限制；接收合约检查只是安全转移语义的一部分，并非授权差异。 |
| `LensHandles/safeTransferFrom(address,address,uint256,bytes)` | `LensHandles/transferFrom(address,address,uint256)` | 2 | 2 | 现有规则相容。两者都以所有者或获批者身份授权，并通过同一转移逻辑触发 Token Guardian 限制；safe 版本额外检查合约接收者，未显示授权政策冲突。 |
| `LensHandles/safeTransferFrom(address,address,uint256)` | `LensHandles/transferFrom(address,address,uint256)` | 3 | 3 | 现有规则相容。两者都要求调用者是所有者或获批者，并经由同一转移逻辑触发 Token Guardian 限制；safe 版本另检查合约接收者，属于额外的安全转移条件。 |
| `LensHandles/DANGER__disableTokenGuardian()` | `LensHandles/enableTokenGuardian()` | 4 | 4 | 现有规则相容。两个入口都限于 EOA，分别为同一钱包设置延迟禁用状态和清除该状态，是互补的状态转换，没有可指出的授权缺口或误拒。 |
| `LensHandles/migrateHandle(address,string)` | `LensHandles/mintHandle(address,string)` | 5 | 5 | 需额外前提。两者都会铸造指定名称的 handle，但迁移由 Hub 执行且允许名称中含连字符，常规铸造由所有者或白名单创建者执行且不允许连字符；缺少业务规则，无法判定这些阶段和角色差异是否应统一。 |

## 97 Maia

| 入口一 | 入口二 | 论文重建 | 对齐版 | 源码复核 |
|---|---|---:|---:|---|
| `BranchPort/addStrategyToken(address,uint256)` | `BranchPort/toggleStrategyToken(address)` | 1 | 5 | 需额外前提。两者都由 coreBranchRouter 操作策略 token 标志，但 addStrategyToken 还设置储备比例并加入数组，toggleStrategyToken 只翻转标志；现有代码未说明切换是否仅限已登记 token，且比例默认值为 0，不违反 add 中的上限条件。 |
| `BranchPort/addPortStrategy(address,address,uint256)` | `BranchPort/togglePortStrategy(address,address)` | 2 | 1 | 提出迁移。togglePortStrategy 在将 isPortStrategy 置为 true 时应要求对应 token 已是策略 token；该条件保护相同 token 上的策略资格，且可仅在启用时检查，以保留禁用操作。双方仍由 coreBranchRouter 调用。 |
| `BranchPort/addPortStrategy(address,address,uint256)` | `BranchPort/updatePortStrategy(address,address,uint256)` | 3 | 2 | 需额外前提。addPortStrategy 仅在新增策略时检查 token 已登记，updatePortStrategy 只改写每日管理限额，不改变策略启用状态；是否应禁止为未登记 token 或未登记策略预设限额，源码未给出业务约束。 |
| `BranchPort/togglePortStrategy(address,address)` | `BranchPort/updatePortStrategy(address,address,uint256)` | 4 | — | 现有规则相容。两者由同一 coreBranchRouter 操作同一策略与 token 组合，但分别切换启用标志和设置每日限额；现有源码没有表明其中一项需要另一项的额外授权条件。 |
| `BranchPort/addBridgeAgentFactory(address)` | `BranchPort/toggleBridgeAgentFactory(address)` | 5 | — | 需额外前提。两者均由 coreBranchRouter 操作工厂授权标志；add 还将地址加入数组，而 toggle 可直接翻转任意地址的标志。源码未说明 toggle 是否必须限于已登记数组成员，因而无法确定这是授权缺口还是允许的状态操作。 |
| `BranchPort/bridgeOut(address,address,address,uint256,uint256)` | `BranchPort/bridgeOutMultiple(address,address[],address[],uint256[],uint256[])` | — | 3 | 现有规则相容。单笔和批量桥出都要求调用者是已识别的 bridge agent，并对同一 depositor 执行 underlying 转入及 hToken 转入后销毁；源码未显示两种调用形式存在不同授权条件。 |
| `BranchPort/bridgeIn(address,address,uint256)` | `BranchPort/bridgeInMultiple(address,address[],uint256[])` | — | 4 | 现有规则相容。单笔和批量桥入都要求调用者是已识别的 bridge agent，且都为指定收款人铸造 hToken；批量形式仅循环处理地址和金额数组，未见授权条件差异。 |

## 129 TraitForge

| 入口一 | 入口二 | 论文重建 | 对齐版 | 源码复核 |
|---|---|---:|---:|---|
| `TraitForgeNft/safeTransferFrom(address,address,uint256,bytes)` | `TraitForgeNft/safeTransferFrom(address,address,uint256)` | 1 | 1 | 现有规则相容。无 data 参数的安全转账入口直接调用带 data 的重载；两者均执行相同的 owner/获批者检查及 ERC721 接收者检查，没有授权差异。 |
| `TraitForgeNft/safeTransferFrom(address,address,uint256,bytes)` | `TraitForgeNft/transferFrom(address,address,uint256)` | 2 | 3 | 现有规则相容。两入口都允许 token owner 或获批者发起同一 NFT 转移；安全转账另检查接收合约回调，而 transferFrom 保留非安全转账语义，该差异不构成授权缺口。 |
| `TraitForgeNft/mintToken(bytes32[])` | `TraitForgeNft/mintWithBudget(bytes32[])` | 3 | 2 | 现有规则相容。两入口都由公开调用者为自己铸造 NFT，并受相同的暂停、重入及白名单条件约束；一个按单枚价格铸造，另一个按预算循环铸造，属于不同铸造方式而非授权差异。 |
| `TraitForgeNft/safeTransferFrom(address,address,uint256)` | `TraitForgeNft/transferFrom(address,address,uint256)` | 4 | — | 现有规则相容。两入口都执行相同的 owner/获批者授权并转移同一 NFT；safeTransferFrom 额外检查接收者回调，transferFrom 则不作该安全检查，这符合两种转账操作的区别。 |
| `NukeFund/setDaoAddress(addresspayable)` | `NukeFund/setDevAddress(addresspayable)` | 5 | — | 现有规则相容。两入口均由 owner 修改 NukeFund 中不同的收款地址字段，调用者和授权条件相同，源码未显示需要区分的额外业务权限。 |
| `Airdrop/addUserAmount(address,uint256)` | `Airdrop/subUserAmount(address,uint256)` | — | 4 | 现有规则相容。两入口均由 owner 在未暂停且未开始时增减同一用户的空投额度；减额入口额外检查余额足够，是该减法操作所需的状态条件。 |
| `DevFund/addDev(address,uint256)` | `DevFund/removeDev(address)` | — | 5 | 现有规则相容。两入口均由 owner 管理 DevFund 的开发者权重：添加要求权重为正且尚未登记，移除要求已登记并结算待领奖励；这些状态条件分别适用于新增和移除操作。 |

## 171 yAxis

| 入口一 | 入口二 | 论文重建 | 对齐版 | 源码复核 |
|---|---|---:|---:|---|
| `Controller/addStrategy(address,address,uint256,uint256)` | `Controller/removeStrategy(address,address,uint256)` | 1 | 1 | 需额外前提。两者都是 strategist 管理策略生命周期的操作，addStrategy 要求策略当前获准，但不能据此要求 removeStrategy 也满足该条件，因为被撤销许可的策略仍可能需要移除；源码未说明移除时应满足的 vault—strategy 关联约束，故无法判断其缺失是否构成问题。 |
| `Controller/inCaseStrategyGetStuck(address,address)` | `Controller/inCaseTokensGetStuck(address,uint256)` | 2 | — | 现有规则相容。两者都是 strategist 发起的资金救援：前者从策略取回指定 token 后转至 treasury，后者将 Controller 持有的 token 转至 treasury；调用者授权一致，操作对象不同不要求迁移额外授权条件。 |
| `Controller/addStrategy(address,address,uint256,uint256)` | `Controller/setCap(address,address,uint256,address)` | 3 | 3 | 现有规则相容。两者均由 strategist 在未暂停时操作，且都要求策略获准；addStrategy 额外检查 converter 和策略数量是新增策略的阶段性约束，不构成 setCap 应沿用的条件缺口。 |
| `Controller/setInvestEnabled(bool)` | `Controller/setMaxStrategies(uint256)` | 4 | — | 现有规则相容。两者都是未暂停时由 strategist 修改 Controller 配置，且授权条件相同；投资开关与策略数量上限是不同配置对象，不存在可据此确定的授权缺口。 |
| `Controller/addStrategy(address,address,uint256,uint256)` | `Controller/harvestStrategy(address,uint256,uint256)` | 5 | — | 现有规则相容。两者都要求未暂停且策略获准，但决定和操作人不同：strategist 添加策略，harvester 执行收割；这些角色约束与各自职责相符，不应把添加权限迁移给 harvester。 |
| `Controller/harvestStrategy(address,uint256,uint256)` | `Controller/withdrawAll(address,address)` | — | 2 | 现有规则相容。两者都针对已允许的策略，但 harvestStrategy 是由 harvest 专员执行的常规收割，withdrawAll 是由 strategist 执行并将资金退回 vault 的退出操作；将 notHalted 加到退出入口可能阻止停机期间回收资金，角色和操作阶段差异足以解释权限不同。 |
| `Controller/setCap(address,address,uint256,address)` | `Controller/setConverter(address,address)` | — | 4 | 现有规则相容。两者均由未暂停时的 strategist 执行；setCap 限定策略获准，setConverter 限定 converter 获准，分别约束不同类型的对象，不能仅因函数相似而互换 allowlist 条件。 |
| `Controller/earn(address,address,uint256)` | `Controller/withdraw(address,uint256)` | — | 5 | 现有规则相容。两者都只允许对应 vault 调用；earn 向策略投入资金且受暂停限制，withdraw 则从策略取回资金，保留暂停期间的退出能力与两者的操作方向相符。 |

