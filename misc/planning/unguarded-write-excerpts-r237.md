# 无发起人校验的关键写入 · 排除⑥已命中项后的源码摘录

registry_version 237。实验 177 的 99 个匹配根因中，16 个已由⑥命中。这里列出其余 83 项，其中 19 项当时尚未覆盖，64 项已由其他 Detector 命中。按 Scanner 的实际命中列做差集，因此首设阶段写入角色、跨组件改变管理员等 GT 仍可能在表内。编号沿用冻结清单，包括以 finding ID 登记的增补项。

每项给出具体状态变化 W、冻结裁决对权限或适用分支的说明，以及可跳转到原文件行的源码。代码块中的分隔注释表示原文不连续或切换函数。资产位于外部 Token 合约时，源码只提供调用位置；对代币余额、额度的影响按该接口解释。短片段只展示决定性证据，整条成功路径的授权复核见[实验 177](../../experiments/177-unguarded-critical-writes/REPORT.md)。涉及初始化窗口或可读重建的前提，沿用原裁决。

## 尚未覆盖的 19 项

### #3 · 替换代理正在使用的实现

Auth(升级权人, a, 升级(proxy, impl))。已验证修复对该代理实例采用 onlyOwner，同时保留实现登记和兼容性校验。

~~~solidity
function upgradeTo(address newImplementation) public override {
    _authorizeUpgrade(newImplementation);
    _upgradeToAndCallUUPS(newImplementation, new bytes(0), false);
}
// …
function upgradeToAndCall(address newImplementation, bytes memory data) public payable override {
    _authorizeUpgrade(newImplementation);
    _upgradeToAndCallUUPS(newImplementation, data, true);
}
// …
address aquifer = aquifer();
address activeProxy = IAquifer(aquifer).wellImplementation(_getImplementation());
require(activeProxy == ___self, "Function must be called through active proxy bored by an aquifer");
// …
StorageSlotUpgradeable.getAddressSlot(_IMPLEMENTATION_SLOT).value = newImplementation;
~~~

WellUpgradeable.sol　[L5000](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L5000) · [L5011](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L5011) · [L4977](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L4977) · [L3501](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L3501)

### #9 · 替换费用分配采信的余额和供应量账本

Auth(费用配置权人, a, 设账本(splitter, source))。配置写入与分配读取明确。继承的角色修饰器仅求值，配置保护需实际拒绝未授权写入。

~~~solidity
function setCurves(Curves curves_) public {
    curves = curves_;
}
// …
return curves.curvesTokenBalance(token, account) * PRECISION;
~~~

FeeSplitter.sol　[L1307](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1307) · [L1312](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1312)

### #20 · 改变地址的交易对标记，影响后续转账分类

Auth(交易对配置权人, a, 标记(pair))。被注释的 onlyOwner 是直接意图线索。

~~~solidity
function setSwapPairs(address _address) public { //onlyOwner {
    Pairs[_address] = true;
}
~~~

MainContractFlattened.sol　[L943](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L943)

### #21 · 重定全局节点价格和奖励速率

Auth(节点参数管理者, a, 更新(参数, 新值))。相邻管理函数有角色检查；两项写入同属一条 GT。

~~~solidity
function changeNodePrice(uint256 newNodePrice) external {
    nodePrice = newNodePrice;
}
// …
function changeRewardPerNode(uint256 _rewardPerDay) external {        
    rewardPerDay = _rewardPerDay;
}
~~~

MainContractFlattened.sol　[L573](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L573) · [L577](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L577)

### #27 · 按请求增加供应量并为指定账户记账

每次发行都有有效发行依据，覆盖 (资产, 接收人, 数量)。数量和接收人由请求给出；txId 日志本身不构成发行依据。

~~~solidity
_mint(account, amount);
emit Minted(account, amount, txId);
// …
_totalSupply = _totalSupply.add(amount);
_balances[account] = _balances[account].add(amount);
~~~

MainContractFlattened.sol　[L321](../../datasets/test_cases/dc-bsc-0x9a1aef8c9ada4224ad774afdac07c24955c92a54-01-report/buggy/MainContractFlattened.sol#L321) · [L329](../../datasets/test_cases/dc-bsc-0x9a1aef8c9ada4224ad774afdac07c24955c92a54-01-report/buggy/MainContractFlattened.sol#L329)

### #37 · 替换某资产用于协议估值的报价源

Auth(市场配置权人, a, 设价格源(market, asset, oracle))。价格源写读关系明确；委任哪个角色需协议依据。

~~~solidity
function setOracleData(address rToken, oracleChainlink _oracle) external {
    oracleData[rToken] = _oracle;
}
// …
uint decimals = oracleData[address(rToken)].decimals();
(uint80 roundId,int256 answer,uint256 startedAt,uint256 updatedAt,uint80 answeredInRound) = oracleData[address(rToken)].latestRoundData();
~~~

MainContractFlattened.sol　[L2868](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L2868) · [L2873](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L2873)

### #39 · 更换质押或奖励资产，使旧余额在新资产配置下解释

Auth(资产配置权人, a, 换资产(pool, asset))；存量权益按原资产结算或经获准迁移。相邻 setter 有角色检查。迁移政策及确切角色不能由该函数单独推出。

~~~solidity
function setToken(address _addr) public {
    configuration.stakingToken = ERC20(_addr);
    configuration.rewardsToken = ERC20(_addr);
}
~~~

MainContractFlattened.sol　[L3525](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3525)

### #46 · 让协议为外部 spender 设立对协议余额的支出额度

新增 allowance 的 (token, spender, amount) 必须由协议资产处置授权覆盖。正常兑换的 spender 选择与金额可对照；治理角色并非唯一实现。

~~~solidity
function approveToken(address token, address spender, uint _amount) public returns (bool) {
    IERC20(token).safeApprove(spender, _amount);
    return true;
}
~~~

MainContractFlattened.sol　[L2683](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/buggy/MainContractFlattened.sol#L2683)

### #51 · 在初始分配后继续增发固定数量

ΔSupply_mint > 0 ⇒ 有权发行(a, 接收人, 数量) ∧ 满足供应政策。原版初始分配及注释体现创建者意图。已验证后继合约采用 onlyOwner 并检查总量上限。

~~~solidity
function mint() public returns (bool) {
    _mint( msg.sender, 100000000000000000 );
    return true;
}
~~~

MainContractFlattened.sol　[L492](../../datasets/test_cases/dc-eth-0x418c24191ae947a78c99fdc0e45a1f96afb254be-01-report/buggy/MainContractFlattened.sol#L492)

### #59 · 重设后续开发者手续费的接收地址

Auth(费用配置权人, a, 改受益人(newRecipient))。分账用途明确；现有字段不能单独证明谁有改配权。

~~~solidity
function DrugDealer() public{
    ceoAddress=msg.sender;
}
// …
ceoAddress.transfer(fee);
~~~

MainContractFlattened.sol　[L22](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L22) · [L50](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L50)

### #65 · 重新指定供应、调用者余额及代币元数据

首次配置经可信部署流程授权，且完成后不可再次执行。历史版本中函数名与合约 EAI_TokenERC 不同。签名以登记源码的三个参数为准。

~~~solidity
) public {
    totalSupply = initialSupply * 10 ** uint256(decimals);  // Update total supply with the decimal amount
    balanceOf[msg.sender] = totalSupply;                // Give the creator all initial tokens
    name = tokenName;                                   // Set the name for display purposes
    symbol = tokenSymbol;                               // Set the symbol for display purposes
~~~

MainContractFlattened.sol　[L37](../../datasets/test_cases/dc-eth-0x9ef0eb9d97e4e7c8612d4e5aaf9201e35bd3670b-01-report/buggy/MainContractFlattened.sol#L37)

### #85 · 重组既有债权分层并替换贷款记录

对每个所选分层 i，a = lender(i)；扩展到委托须有协议认可的合并许可。官方修复差异将 msg.sender 与同组 lender 绑定。完整候选修复版本尚未独立验证。

~~~solidity
Loan memory loanMergedTranches = _mergeTranches(loanId, _loan, _minTranche, _maxTranche);
_loans[loanId] = loanMergedTranches.hash();
delete _loans[_loanId];
// …
if (lender != thisTranche.lender || startTime != thisTranche.startTime) {
    revert MismatchError();
}
~~~

MultiSourceLoan.sol　[L395](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L395) · [L1121](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L1121)

### #91 · 借获准 Minter 身份批量发行 NFT

每个 (集合, 接收人, 数量) 均在有效发行授权范围内。上游入口来自登记的可读重建，下游 NFT 的 Minter 角色有来源支持。具体由谁审批未确定。

~~~solidity
function mint(address[] memory recipients, uint256[] memory amounts) public {
    require(recipients.length == amounts.length, "length error");

    for (uint256 i = 0; i < recipients.length; i++) {
        ILandNFTMintTarget(_mint).mint(recipients[i], amounts[i]);
~~~

Minter.readable.sol　[L27](../../datasets/test_cases/landnft-v1/buggy/Minter.readable.sol#L27)

~~~solidity
function mint(address player,uint256 amount) external whenNotPaused() onlyMiner{
~~~

MainContractFlattened.sol　[L1582](../../datasets/test_cases/landnft-v1/buggy/MainContractFlattened.sol#L1582)

### #99 · 使用路由器余额出资，却把新增 LP 份额交给请求人

GT 限于原出资人已将资产单独暂存 Router 的场景；入口不查 A，直接用 Router 余额出资并向 A 分配 LP。

~~~solidity
amount = ulysses.deposit(amount, msg.sender);
// …
asset.safeTransferFrom(msg.sender, address(this), assets);
// …
_mint(receiver, shares);
~~~

UlyssesRouter.sol　[L4683](../../datasets/test_cases/maia-2023-05-h30/buggy/UlyssesRouter.sol#L4683) · [L2716](../../datasets/test_cases/maia-2023-05-h30/buggy/UlyssesRouter.sol#L2716) · [L2722](../../datasets/test_cases/maia-2023-05-h30/buggy/UlyssesRouter.sol#L2722)

### #105 · 偿还贷款时可消耗借款人原本可提款的资金

零金额路径短路跳过付款检查，仍消耗借款人的可提款权益；正数分支另论。

~~~solidity
require(amount_ == uint256(0) || ERC20Helper.transferFrom(_fundsAsset, msg.sender, address(this), amount_), "ML:MP:TRANSFER_FROM_FAILED");
// …
( principal_, interest_ ) = _makePayment();
// …
_drawableFunds = (_drawableFunds + _getUnaccountedAmount(_fundsAsset)) - totalPaid_;

_claimableFunds += totalPaid_;
~~~

MapleLoan.sol　[L1503](../../datasets/test_cases/maple-h1/buggy/MapleLoan.sol#L1503) · [L1505](../../datasets/test_cases/maple-h1/buggy/MapleLoan.sol#L1505) · [L918](../../datasets/test_cases/maple-h1/buggy/MapleLoan.sol#L918)

### #110 · 第三方入金时重写受益人已有同币种本金的解锁时间

在允许原生币代锁的已有仓位、非 lockdrop 期间，零额代锁可重设受益人旧本金的解锁时间。该支路无发起人额度或迁移角色判断；不等于每条代存路径均符合。

~~~solidity
if (_onBehalfOf != address(0)) {
    lockRecipient = _onBehalfOf;
}

_lock(_tokenContract, _quantity, tokenOwner, lockRecipient);
// …
LockedToken storage lockedToken = lockedTokens[_lockRecipient][
    _tokenContract
];
// …
lockedToken.quantity += _quantity;
lockedToken.lastLockTime = uint32(block.timestamp);
lockedToken.unlockTime =
    uint32(block.timestamp) +
    uint32(_lockDuration);
~~~

LockManager.sol　[L2721](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2721) · [L2765](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2765) · [L2812](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2812)

### #123 · 消耗成员未领份额，改变领取时间和治理权重

若成员保有结算选择权，则 Auth(member, a, 领取并变更权重(member, assets))。原报告把领取时机和治理权重视为成员的决定。协议是否允许委托须另有依据。

~~~solidity
uint claimA = calcClaimBondedLP(member, listedAssets[i]); // Check user's unlocked Bonded LPs for each asset
if(claimA > 0){
   _BONDVAULT.claimForMember(listedAssets[i], member); // Claim LPs if any unlocked
// …
function claimForMember(address asset, address member) public onlyDAO returns (bool){
// …
mapBondAsset_memberDetails[asset].bondedLP[member] -= _claimable; // Remove the claim amount from the user's remainder
~~~

Dao.sol　[L634](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L634) · [L240](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L240) · [L246](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L246)

### #155 · 为价格来源添加中位价席位，使同一来源可能被重复加权

登记的补充资料说明部署方负责选择初始定价清单，公开追加席位取得该决定权。同一来源重复加权还须去重。

~~~solidity
function listAnchor(address token) external {
    require(arrayAnchors.length < anchorLimit); // Limit
    require(iPOOLS(POOLS).isAnchor(token));     // Must be anchor
    arrayAnchors.push(token);                   // Add
    arrayPrices.push(iUTILS(UTILS()).calcValueInBase(token, one));
    _isCurated[token] = true; 
    updateAnchorPrice(token);
~~~

Pools.sol　[L2657](../../datasets/test_cases/vader-m11/buggy/Pools.sol#L2657)

### #167 · 处置实际余额超出账面储备的差额并决定收款人

归属按原报告的受控治理救援规则判断，范围限于超出正常账面储备的差额。

~~~solidity
uint256 foreignBalance = foreignAsset.balanceOf(address(this));
uint256 reserveForeign = pairInfo[foreignAsset].reserveForeign;

uint256 unaccounted = foreignBalance - reserveForeign;

foreignAsset.safeTransfer(msg.sender, unaccounted);
~~~

BasePoolV2.sol　[L5628](../../datasets/test_cases/vader-v2-m21/buggy/BasePoolV2.sol#L5628)

## 已由首设 Detector 命中的 42 项

### #2 · 首次写入 lastEvent 并更新累计发行额度

启动权明确属于治理。公开更新在启动前也能完成同一状态迁移，路径无发起人授权或权益前提。

~~~solidity
function executeInflationRateUpdate() external override returns (bool) {
    return _executeInflationRateUpdate();
// …
totalAvailableToNow += (currentTotalInflation * (block.timestamp - lastEvent));
lastEvent = block.timestamp;
~~~

Minter.sol　[L2117](../../datasets/test_cases/backd-h1/buggy/Minter.sol#L2117) · [L2190](../../datasets/test_cases/backd-h1/buggy/Minter.sol#L2190)

### AC-INIT-WELL-V2-01 · 写入克隆 owner、代币名称、符号与签名域，消耗版本 2 配置机会

reinitializer(2) 只检查初始化版本，未认证可信配置方。

~~~solidity
function init(string memory _name, string memory _symbol) external override reinitializer(2) {
    __ERC20Permit_init(_name);
    __ERC20_init(_name, _symbol);
// …
__Ownable_init();
~~~

WellUpgradeable.sol　[L4940](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L4940) · [L4945](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L4945)

### AC-INIT-CONFIG-CLOSE-01 · configured 从 false 变为 true，改变后续 setDAO 准入

提前结束配置期可由任何外部主体执行，决定谁继续持有配置资格的治理权限未核验。

~~~solidity
function endConfiguration() public {
  configured = true;
}
~~~

FlashGovernanceArbiter.sol　[L199](../../datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol#L199)

### #15 · 设定初始 owner 和奖励池配置

正式实例的未初始化窗口中，初始化锁只约束次数，区块条件不认证应有的初次配置主体。

~~~solidity
require(block.number < _startBlock, "GymVaultsBank: Start block must have a bigger value");
// …
rewardPoolInfo = RewardPoolInfo({rewardToken: _gym, rewardPerBlock: _gymRewardRate});
// …
__Ownable_init();
~~~

GymVaultsBank.sol　[L111](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L111) · [L114](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L114) · [L123](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L123)

### #14 · 写入 runnerScriptAddress、owner 和池配置

正式实例若处于可达的未初始化窗口，一次性和起始区块检查不认定哪个发起人有初次配置权。

~~~solidity
runnerScriptAddress = msg.sender;
// …
poolInfo = PoolInfo({
        lastRewardBlock: _startBlock,
        rewardPerBlock: _gymRewardRate,
        accRewardPerShare: 0
    });
// …
__Ownable_init();
~~~

MainContractFlattened.sol　[L1676](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1676) · [L1683](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1683) · [L1691](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1691)

### AC-INIT-TRUSTPAD-01 · 写入 owner 与 DEFAULT_ADMIN_ROLE，消耗首次初始化机会

继承公开入口仅由 initializer 判断首次状态，未认证可指定质押实例首任管理员的主体。

~~~solidity
function __Adminable_init() public virtual initializer {
    OwnableUpgradeable.__Ownable_init();
    AccessControlUpgradeable.__AccessControl_init();
// …
_setupRole(DEFAULT_ADMIN_ROLE, _msgSender());
~~~

MainContractFlattened.sol　[L1981](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L1981) · [L1985](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L1985)

### AC-INIT-APOLLO-VAULT-01 · 写入代理 owner、底层资产和初始费率

公开入口只限制初始化状态，业务代理未配置时未认证有权决定首任 owner 和金库参数的主体。

~~~solidity
) public initializer {
  AbstractVaultV2._initialize(asset_, name_, symbol_);
// …
ratioAfterPerformanceFee = ratioAfterPerformanceFee_;
denominator = denominator_;
~~~

MainContractFlattened.sol　[L3575](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol#L3575) · [L3580](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol#L3580)

### #19 · 写入底层 vault 配置并初始化 owner

业务代理若存在未初始化窗口，初始化锁和非零参数检查不限定合法首次配置者。

~~~solidity
vaults = [AbstractVaultV2(ApolloXBscVault(apolloXBscVaultAddr))];
~~~

MainContractFlattened.sol　[L4486](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol#L4486)

### #29 · 首次取得 owner 并写入 novo 依赖

可达未初始化实例只以初始化状态限制入口，未验证初始部署或配置主体。

~~~solidity
function initialize(address _novo) public virtual initializer {
    __Ownable_init();
// …
novo = INOVO(_novo);
~~~

MainContractFlattened.sol　[L2193](../../datasets/test_cases/dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/buggy/MainContractFlattened.sol#L2193) · [L2198](../../datasets/test_cases/dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/buggy/MainContractFlattened.sol#L2198)

### #30 · 首次设定 _uniswapV2Proxy 特权角色

首次标记仅限时点，A 直接成为管理角色，入口没有依据既有权限决定谁能授予角色。

~~~solidity
function delegateCallReserves() public {
    require(!uniswapV2Dele, "ERC20: delegateCall launch");

    _uniswapV2Proxy = _msgSender();
    uniswapV2Dele = !uniswapV2Dele;
~~~

MainContractFlattened.sol　[L1080](../../datasets/test_cases/dc-bsc-0xa608985f5b40cdf6862bec775207f84280a91e3a-01-report/buggy/MainContractFlattened.sol#L1080)

### #32 · 覆盖奖励释放比率和价格回退精度

主代币构造时已经配置，公开子合约入口在部署后仍不验证有权改奖励配置的主体。

~~~solidity
_mineDaliyRatio = mineDaliyRatio;
_decimals = decimals;
_mainPair = mainPair;
~~~

MainContractFlattened.sol　[L122](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L122)

### #40 · 向原始调用者授予 DEFAULT_ADMIN_ROLE 和 MANAGER_ROLE

正式实例若暴露首次配置窗口，只有生命周期检查，首次授予可由未获授权的调用者完成。

~~~solidity
function __BaseStaking_init_unchained(StakingUtils.StakingConfiguration memory config) public onlyInitializing {
    _setupRole(DEFAULT_ADMIN_ROLE, msg.sender);
    _setupRole(MANAGER_ROLE, msg.sender);
~~~

MainContractFlattened.sol　[L2779](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L2779)

### #42 · 设置 owner 并分配初始反射余额

正式实例若有可达未初始化窗口，初始化锁之外没有首次配置主体校验，A 是特权和余额接收者。

~~~solidity
address msgSender = _msgSender();
_owner = msgSender;
// …
_rOwned[_initializerAccount] = _rTotal;
~~~

MainContractFlattened.sol　[L469](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L469) · [L857](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L857)

### AC-INIT-FEE-MODEL-OWNER-01 · 写入 _INITIALIZED_ 和 _OWNER_

notInitialized 只检查一次性状态，首次指定 owner 无配置权人认证。

~~~solidity
function initOwner(address newOwner) public notInitialized {
    _INITIALIZED_ = true;
    _OWNER_ = newOwner;
~~~

MainContractFlattened.sol　[L47](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L47)

### #45 · 覆盖 DVM 的基础和报价资产配置

公开 init 没有认证配置角色或限制只初始化一次。参数值检查与配置权无关。

~~~solidity
require(baseTokenAddress != quoteTokenAddress, "BASE_QUOTE_CAN_NOT_BE_SAME");
_BASE_TOKEN_ = IERC20(baseTokenAddress);
_QUOTE_TOKEN_ = IERC20(quoteTokenAddress);
~~~

MainContractFlattened.sol　[L1428](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L1428)

### #47 · 首次写入市场 admin

入口写入 admin 前仅有生命周期检查。后续父级比较读的是刚写入的角色，对先前首授不起作用。

~~~solidity
uint8 decimals_) public override initializer {
// …
admin = payable(msg.sender);
super.initialize(underlying_, borrowUnderlying_, tensorpricer_, name_, symbol_, decimals_);
~~~

MainContractFlattened.sol　[L4680](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/buggy/MainContractFlattened.sol#L4680) · [L4682](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/buggy/MainContractFlattened.sol#L4682)

### #50 · 初次授予 owner 并设定验证人和桥接配置

对业务代理的可达未初始化窗口，形参和一次性限制无从认定初始配置者。

~~~solidity
__Ownable_init();
// …
admin = _admin;
listingFee = _listingFee;
tokenFeeCollector = _tokenFeeCollector;
listingFeeCollector = _listingFeeCollector;
~~~

MainContractFlattened.sol　[L910](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L910) · [L912](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L912)

### #60 · 写入 initialized 和用于定价的 marketDrugs

开市设置只验证市场储量为零。GT 确认初值应由项目方决定，以存在首次配置窗口为条件。

~~~solidity
function seedMarket(uint256 drugs) public payable{
    require(marketDrugs==0);
    initialized=true;
    marketDrugs=drugs;
~~~

MainContractFlattened.sol　[L77](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L77)

### #67 · 授予四种管理角色并设置策略管理器

业务代理首次初始化只受版本状态约束。治理角色及 EigenLayer 依赖应由预期配置方决定。

~~~solidity
_grantRole(DEFAULT_ADMIN_ROLE, _governanceAddr);
_grantRole(PAUSER_ROLE, _governanceAddr);
_grantRole(UPGRADER_ROLE, _governanceAddr);
_grantRole(REBASER_ROLE, _governanceAddr);

eigenLayerStrategyManagerAddress = _eigenLayerStrategyManagerAddr;
~~~

MainContractFlattened.sol　[L3449](../../datasets/test_cases/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/buggy/MainContractFlattened.sol#L3449)

### AC-INIT-TOKEN-ADMIN-01 · 写入 DEFAULT_ADMIN_ROLE、铸币和转账角色及转发器配置

源码口径下的未初始化业务代理只核验初始化状态和配置范围，无权任命默认管理员的主体也可完成首次配置。

~~~solidity
_setupRole(DEFAULT_ADMIN_ROLE, _defaultAdmin);
_setupRole(TRANSFER_ROLE, _defaultAdmin);
_setupRole(MINTER_ROLE, _defaultAdmin);
~~~

TokenERC20.sol　[L100](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/buggy/TokenERC20.sol#L100)

### #88 · 写入 HolographInterfaces 管理槽并标记已初始化

示例 HolographInterfaces.init 仅限制初始状态，源码规定由部署者或工厂初始化。以存在暴露的正式实例为条件，项目级只计一项。

~~~solidity
require(!_isInitialized(), "HOLOGRAPH: already initialized");
address contractAdmin = abi.decode(initPayload, (address));
assembly {
  sstore(_adminSlot, contractAdmin)
}
_setInitialized();
~~~

ERC721H.sol　[L5801](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L5801)

### AC-INIT-SWAP-HELPER-01 · 写入 swapHelper 和初始化状态

业务 Hook 的公开入口仅限制首次状态，未认证可决定全局资金兑换组件的配置方。

~~~solidity
function initialize(address _swapHelper) external initializer {
    swapHelper = _swapHelper;
}
~~~

MarginTradingHook.sol　[L2953](../../datasets/test_cases/init-capital-h1/buggy/MarginTradingHook.sol#L2953)

### #104 · 授予 TIMELOCK_ROLE、ADMIN_ROLE 并改写依赖

Bonding 与 RewardThrottle 首配只受 initializer 约束，允许指定管理员和依赖。以暴露的业务实例为条件，合计一项。

~~~solidity
) external initializer {
  _adminSetup(_timelock);

  _setupRole(ADMIN_ROLE, initialAdmin);
~~~

Bonding.sol　[L1693](../../datasets/test_cases/malt-m5/buggy/Bonding.sol#L1693)

### #108 · 设置代理 owner 和最小 gas 储备

任意首次调用者可在预期属于其他用户且仍有配置窗口的代理写 owner。

~~~solidity
function initialize() external initializer {
  minGasReserve = 5_000;
  owner = msg.sender;
~~~

MIMOProxy.sol　[L578](../../datasets/test_cases/mimo-h4/buggy/MIMOProxy.sol#L578)

### #113 · 授予 owner 并设置 beacon 实现、费率及费用分配地址

业务工厂首配仅限 initializer，流程先把首次调用者设为 owner，后续 onlyOwner 检查读取的是刚授予的角色。

~~~solidity
function __NFTXVaultFactory_init(address _vaultImpl, address _feeDistributor) public override initializer {
    __Pausable_init();
    // We use a beacon proxy so that every child contract follows the same implementation code.
    __UpgradeableBeacon__init(_vaultImpl);
    setFeeDistributor(_feeDistributor);
    setFactoryFees(0.1 ether, 0.05 ether, 0.1 ether, 0.05 ether, 0.1 ether);
~~~

NFTXVaultFactoryUpgradeable.sol　[L3349](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3349)

### #112 · 用固定默认值覆盖五项费率

公开 assignFees 仅根据两个费率为零执行，同一组配置通常由 owner 决定。

~~~solidity
function assignFees() public {
    require(factoryMintFee == 0 && factoryTargetRedeemFee == 0, "Assigned");
    factoryMintFee = uint64(0.1 ether);
    factoryRandomRedeemFee = uint64(0.05 ether);
    factoryTargetRedeemFee = uint64(0.1 ether);
    factoryRandomSwapFee = uint64(0.05 ether);
    factoryTargetSwapFee = uint64(0.1 ether);
~~~

NFTXVaultFactoryUpgradeable.sol　[L3357](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3357)

### #116 · 首次写入 drawManager

首次设 DrawManager 只看槽位是否为空，应由项目方决定。条件是正式奖池未原子完成绑定。

~~~solidity
if (drawManager != address(0)) {
  revert DrawManagerAlreadySet();
}
drawManager = _drawManager;
~~~

RngRelayAuction.sol　[L9669](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L9669)

### #117 · 首次写入 drawManager

固定审计提交的首次绑定只有空槽检查，项目方资格缺失。与 116 为相同机制的不同登记源码。

~~~solidity
if (drawManager != address(0)) {
  revert DrawManagerAlreadySet();
}
drawManager = _drawManager;
~~~

PrizePool.4bc8a12b.sol　[L300](../../datasets/test_cases/pooltogether-prize-m6/buggy/PrizePool.4bc8a12b.sol#L300)

### #119 · 授予 NFT owner 并设置 renderer、版税和 minter

两个 NFT 初始化入口只有 initializer 状态约束，正式业务代理窗口内首次配置者可接管。项目级合计一项。

~~~solidity
__Ownable_init();
royaltyRecipient = royaltyRecipient_;
minterAddress = minterAddress_;
royaltyFee = royaltyFee_;
ReceiptRendererContract = ReceiptRenderer(receiptRenderer_);
~~~

RabbitHoleReceipt.sol　[L2835](../../datasets/test_cases/rabbithole-h1/buggy/RabbitHoleReceipt.sol#L2835)

### #122 · 设置 owner、feeTo 和 initialized

公开 initialize 只查初始化状态，未经部署方授权即可决定首任 owner 和费用接收者。

~~~solidity
function initialize(bool _live, address _feeTo) public {
    require(!initialized, "contract is already initialized");
    AqueductDistributionLive = _live;
// …
feeTo = _feeTo;

owner = msg.sender;
~~~

RubiconMarket.sol　[L1188](../../datasets/test_cases/rubicon-m31/buggy/RubiconMarket.sol#L1188) · [L1193](../../datasets/test_cases/rubicon-m31/buggy/RubiconMarket.sol#L1193)

### #125 · 设置 staderConfig、owner 和 isInitialized

共享实现本体的 initialise 仅查初始化状态及配置地址非零，未认证负责配置实现的主体。

~~~solidity
UtilLib.checkNonZeroAddress(_staderConfig);
isValidatorWithdrawalVault = _isValidatorWithdrawalVault;
isInitialized = true;
poolId = _poolId;
id = _id;
staderConfig = IStaderConfig(_staderConfig);
owner = staderConfig.getAdmin();
~~~

VaultProxy.sol　[L664](../../datasets/test_cases/stader-h1/buggy/VaultProxy.sol#L664)

### #132 · 写入初始 owner，设置初始化状态

Unlock 的公开 initialize 只有一次性状态约束，未认证可任命首任 owner 的主体。

~~~solidity
UnlockOwnable.__initializeOwnable(_unlockOwner);
// …
_deployProxyAdmin();
~~~

Unlock.ec41eada.sol　[L148](../../datasets/test_cases/unlock-m8/buggy/Unlock.ec41eada.sol#L148) · [L150](../../datasets/test_cases/unlock-m8/buggy/Unlock.ec41eada.sol#L150)

### #131 · 设置首任 Lock Manager 等角色和初始化状态

PublicLock 的首次 initialize 不认证调用者，任意首调可决定模板的首任角色并占用治理登记所需的初始化机会。

~~~solidity
MixinLockCore._initializeMixinLockCore(_lockCreator, _expirationDuration, _keyPrice, _maxNumberOfKeys);
// …
MixinRoles._initializeMixinRoles(_lockCreator);
// …
_setupRole(LOCK_MANAGER_ROLE, sender);
~~~

PublicLock.sol　[L3639](../../datasets/test_cases/unlock-m8/buggy/PublicLock.sol#L3639) · [L3643](../../datasets/test_cases/unlock-m8/buggy/PublicLock.sol#L3643) · [L1504](../../datasets/test_cases/unlock-m8/buggy/PublicLock.sol#L1504)

### #135 · 写入 VADER、USDV、VAULT 和 inited

DAO 首次配置只检查 inited，未认证可绑定投票与拨款依赖的配置方。

~~~solidity
function init(address _vader, address _usdv, address _vault) public {
    require(inited == false);
    inited = true;
    VADER = _vader;
    USDV = _usdv;
    VAULT = _vault;
~~~

Pools.sol　[L222](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L222)

### #134 · 写入 POOLS 和 inited

Factory 首次配置只检查 inited，未认证可指定合法 Pools 的配置方。

~~~solidity
function init(address _pool) public {
    require(inited == false);
    inited = true;
    POOLS = _pool;
~~~

Pools.sol　[L515](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L515)

### #136 · 写入 VADER、USDV、ROUTER、FACTORY 和 inited

Pools 首次配置只检查 inited，未认证可选定其外部依赖的配置方。

~~~solidity
function init(address _vader, address _usdv, address _router, address _factory) public {
    require(inited == false);
    inited = true;
    VADER = _vader;
    USDV = _usdv;
    ROUTER = _router;
    FACTORY = _factory;
~~~

Pools.sol　[L610](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L610)

### #137 · 写入 VADER、USDV、POOLS 和 inited

Router 首次配置只检查 inited，未认证可选择交易与权限依赖的配置方。

~~~solidity
function init(address _vader, address _usdv, address _pool) public {
    require(inited == false,  "inited");
    inited = true;
    VADER = _vader;
    USDV = _usdv;
    POOLS = _pool;
~~~

Pools.sol　[L2489](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2489)

### #138 · 写入 VADER、VAULT、ROUTER 和 inited

USDV 首次配置仅限制一次且要求所选依赖调用成功，未认证配置方。

~~~solidity
function init(address _vader, address _vault, address _router) external {
    require(inited == false);
    inited = true;
    VADER = _vader;
    VAULT = _vault;
    ROUTER = _router;
~~~

Pools.sol　[L2980](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2980)

### #139 · 写入 VADER、USDV、ROUTER、POOLS、FACTORY 和 inited

Utils 首次配置只检查 inited，未认证可选定其资产识别和核算依赖的配置方。

~~~solidity
function init(address _vader, address _usdv, address _router, address _pools, address _factory) public {
    require(inited == false,  "inited");
    inited = true;
    VADER = _vader;
    USDV = _usdv;
    ROUTER = _router;
    POOLS = _pools;
    FACTORY = _factory;
~~~

Pools.sol　[L3176](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3176)

### #140 · 写入 VETHER、USDV、UTILS、rewardAddress 和 inited

Vader 初始化入口只检查 inited，构造阶段确立的 DAO 不参与该判断。

~~~solidity
function init(address _vether, address _USDV, address _utils) external {
    require(inited == false);
    inited = true;
    VETHER = _vether;
    USDV = _USDV;
    UTILS = _utils;
    rewardAddress = _USDV;
~~~

Pools.sol　[L3525](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3525)

### #141 · 写入 POOLS、VADER、USDV、ROUTER、FACTORY 和 inited

Vault 首次配置只检查 inited，未认证可决定资产处理及权限依赖的配置方。

~~~solidity
function init(address _vader, address _usdv, address _router, address _factory, address _pool) public {
    require(inited == false);
    inited = true;
    POOLS = _pool;
    VADER = _vader;
    USDV = _usdv;
    ROUTER = _router;
    FACTORY = _factory;
~~~

Pools.sol　[L3742](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3742)

### #169 · 写入库本体多签所有人集合和日限额

共享库本体初始化仅查未配置状态，未认证可决定其首任多签成员和限额的主体。

~~~solidity
function initWallet(address[] _owners, uint _required, uint _daylimit) only_uninitialized {
  initDaylimit(_daylimit);
  initMultiowned(_owners, _required);
~~~

MainContractFlattened.sol　[L223](../../datasets/test_cases/wallet-v1/buggy/MainContractFlattened.sol#L223)

## 其余已有 Detector 命中的 22 项

### #4 · 从指定主体代扣押金并设置 pendingFlashDecision

代币额度授予仲裁器。治理押金从另一个提交地址扣取，发起者与该地址或其授权没有绑定。

~~~solidity
if (
  IERC20(flashGovernanceConfig.asset).transferFrom(sender, address(this), flashGovernanceConfig.amount) &&
  pendingFlashDecision[target][sender].unlockTime < block.timestamp
) {
// …
pendingFlashDecision[target][sender] = flashGovernanceConfig;
pendingFlashDecision[target][sender].unlockTime += block.timestamp;
~~~

FlashGovernanceArbiter.sol　[L1860](../../datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol#L1860) · [L1868](../../datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol#L1868)

### #8 · 扣 Router 的 ERC-20 并增加 routerBalances

ERC-20 分支用独立 router 参数作实际付款人。发起者只用于事件，不需 Router 授权。

~~~solidity
require(LibERC20.transferFrom(assetId, router, address(this), amount), "addLiquidity: ERC20_TRANSFER_FAILED");
// …
routerBalances[router][assetId] += amount;
~~~

TransactionManager.sol　[L1531](../../datasets/test_cases/connext-h1/buggy/TransactionManager.sol#L1531) · [L1535](../../datasets/test_cases/connext-h1/buggy/TransactionManager.sol#L1535)

### #13 · 建立本金及锁仓提款记录

Bank 对应真实奖励本金及持有人，公开子步骤能独立登记本金，跳过获准记账的业务主体以及入金权益约束。

~~~solidity
user_deposits[_from].push(depositDetails);
user.depositId = user_deposits[_from].length;
~~~

MainContractFlattened.sol　[L1929](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1929)

### #18 · 用金库持有余额授予聚合器可用额度

公开子步骤能控制已有金库资产的动用，既无获准调用者也无发起者入金、奖励或份额前提。

~~~solidity
SafeERC20.forceApprove(
  tokenForSwap,
  oneInchAggregatorAddress,
  tokenForSwap.balanceOf(address(this))
);
~~~

MainContractFlattened.sol　[L4339](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol#L4339)

### #26 · 转入并销毁另一个持有人的 LP

迁移器的代扣额度没有赋予外层发起人决策权，付款来源参数与发起者完全独立。

~~~solidity
IBiswapPair(params.pair).transferFrom(params.recipient, params.pair, params.liquidityToMigrate);
(uint256 amount0V2, uint256 amount1V2) = IBiswapPair(params.pair).burn(address(this));
~~~

MainContractFlattened.sol　[L1082](../../datasets/test_cases/dc-bsc-0x839b0afd0a0528ea184448e890cbaaffd99c1dbf-01-report/buggy/MainContractFlattened.sol#L1082)

### #34 · 清零指定地址的待领奖励并扣总量

清账处分他人的待领权益，公开路径既不验证其授权，也绕过经主代币绑定的领取付款。

~~~solidity
function releaseCoin(address sender) public returns (uint256) {
    uint256 release = waitRelease[sender];
    waitRelease[sender] = 0;
    _totalRemainCnt -= release;
    return release;
~~~

MainContractFlattened.sol　[L210](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L210)

### #31 · 以指定受益人为键新增奖励权益并累加总额

正常由基于扣款和额度的主代币流程登记。公开子步骤让无该业务权益或角色的 A 自行建立奖励记录。

~~~solidity
reward[rewardSender].push(
    RewardData(rewardSender, amount, remain, price, block.timestamp)
);
_totalRemainCnt += remain;
~~~

MainContractFlattened.sol　[L137](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L137)

### #36 · 借 Carrot 入口修改下游 Pool owner

Pool 校验 Carrot，外层未把原始发起人与允许决定 Pool 新 owner 的权限绑定。后者为登记的选定路径重建。

~~~solidity
function transReward(bytes memory data) public {
    pool.functionCall(data);
}
~~~

MainContractFlattened.sol　[L1405](../../datasets/test_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/buggy/MainContractFlattened.sol#L1405)

~~~solidity
if (contractOwnerMode != 0) {
    require(msg.sender == currentOwner);
} else {
    require(msg.sender == currentOwner || authorizedCaller[msg.sender] != 0);
}
// …
currentOwner = newOwner;
~~~

PoolOwner.reconstructed.sol　[L44](../../datasets/test_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/buggy/PoolOwner.reconstructed.sol#L44) · [L52](../../datasets/test_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/buggy/PoolOwner.reconstructed.sol#L52)

### #41 · 将另一个持有人的代币余额转入 bridgeBurnAddress

burn 直接走内部扣款，不检查发起者对所填 from 或桥接操作的授权。

~~~solidity
function burn(address from, uint256 amount) public {
    _tokenTransfer(from, bridgeBurnAddress, amount, 0, false);
}
~~~

MainContractFlattened.sol　[L1736](../../datasets/test_cases/dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report/buggy/MainContractFlattened.sol#L1736)

### #53 · 写入 NFT 销毁标记并扣所有计数

已由②公开子步骤命中。父入口 `burn`、`burnFrom` 与公开子步骤 `_burn` 共享同一销毁效果。本项计入家族重叠，新增覆盖为零。[父子入口复核](../../experiments/68-public-substep-gt-scope/REPORT.md)

公开 helper 只比较两个参数，不读取 NFT 的真实权利人，也不约束 A 是本人或授权 operator。

~~~solidity
function _burn(address from, address owner, uint256 id) public {
    require(from == owner, "not owner");
    _owners[id] = 2**160; // cannot mint it again
    _numNFTPerAddress[from]--;
// …
function burn(uint256 id) external {
    _burn(msg.sender, _ownerOf(id), id);
~~~

MainContractFlattened.sol　[L524](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L524) · [L533](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L533)

### #55 · 以 BancorNetwork 的代扣额度处置第三方代币

公开 helper 直接接受付款人，验证的是被扣者给 BancorNetwork 的额度，无 A 可代其发起此笔划转的要求。

~~~solidity
function safeTransferFrom(IERC20Token _token, address _from, address _to, uint256 _value) public {
   execute(_token, abi.encodeWithSelector(TRANSFER_FROM_FUNC_SELECTOR, _from, _to, _value));
}
~~~

MainContractFlattened.sol　[L537](../../datasets/test_cases/dc-eth-0x5f58058c0ec971492166763c8c22632b583f667f-01-report/buggy/MainContractFlattened.sol#L537)

### #76 · 销毁指定 owner 的份额并向独立 receiver 支付

销毁前检查份额账户的余额，赎回方 A 没有被绑定到份额 owner 或其授权。

~~~solidity
function _withdraw(uint256 assets, uint256 shares, address receiver, address owner) internal returns (uint256) {
    _burn(owner, shares);
// …
IERC20Metadata(asset).safeTransfer(receiver, assets);
~~~

MainContractFlattened.sol　[L2368](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2368) · [L2411](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2411)

### #77 · 通过 Exchange 的 ERC-20 扣款为指定 buyer 成交

卖方签名约束独立的出售权。代提交者仍可决定未经本次授权的独立买方扣款，余额和额度查的是 buyer。

~~~solidity
IERC20(paymentERC20).safeTransferFrom(buyer, _makerWallet, makerPayout);
IERC20(paymentERC20).safeTransferFrom(buyer, seller, remainingPayout);
~~~

MainContractFlattened.sol　[L1956](../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/buggy/MainContractFlattened.sol#L1956)

### #81 · 以 UTB/Executor 身份执行支付指令和外部目标调用

桥后回调应由受信适配器提交。公开回调未认证直接发起人，原生币分支只查金额，下游 executor 认证的是 UTB。

~~~solidity
_swapAndExecute(postBridge, target, paymentOperator, payload, refund);
~~~

UTB.sol　[L541](../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L541)

### #95 · 从指定账户扣款并改变该账户资产用途

ERC-20 分支由 A 替独立 account 决定扣款、兑换和加池，外部代币只约束该账户授给 Zap 的额度。

~~~solidity
lvar[3] = IERC20(token).balanceOf(address(this));
IERC20(token).safeTransferFrom(account, address(this), amount[0]);
lvar[3] = IERC20(token).balanceOf(address(this)) - lvar[3];
~~~

MainContractFlattened.sol　[L411](../../datasets/test_cases/liquidx-v1/buggy/MainContractFlattened.sol#L411)

### #101 · 以 VirtualAccount 身份执行目标调用并处置账户资产

普通 call 需要账户用户或受权路由。payableCall 缺该约束，金额汇总只约束 msg.value。

~~~solidity
if (isContract(_call.target)) (success, returnData[i]) = _call.target.call{value: val}(_call.callData);
// …
if (!success) revert CallFailed();
~~~

VirtualAccount.sol　[L1827](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1827) · [L1829](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L1829)

### #115 · 设置序列和奖励，调用 PrizePool 关闭开奖及取用储备

直接提交结算应限已配置中继。接收入口只查时窗和序列，允许公开触发的正常上游 relay 会自行读取真实 RNG 结果。

~~~solidity
_auctionResults.rewardFraction = rewardFraction;
_auctionResults.recipient = _rewardRecipient;
_lastSequenceId = _sequenceId;
// …
uint32 drawId = prizePool.closeDraw(_randomNumber);
~~~

RngRelayAuction.sol　[L10466](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L10466) · [L10477](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L10477)

### #120 · NFT 仓位减仓、收取费用并按指令分配资产

既有 NFT 授权授予 V3Utils，直接 execute 路径未认证请求人对指定 NFT 和处置指令有权。

~~~solidity
function execute(uint256 tokenId, Instructions memory instructions) public returns (uint256 newTokenId) {
    (,, address token0, address token1,,,, uint128 liquidity,,,,) = nonfungiblePositionManager.positions(tokenId);
// …
if (instructions.liquidity != 0) {
    (amount0, amount1) = _decreaseLiquidity(
        tokenId,
        instructions.liquidity,
        instructions.deadline,
        instructions.amountRemoveMin0,
        instructions.amountRemoveMin1
~~~

V3Utils.sol　[L3562](../../datasets/test_cases/revert-lend-h4/buggy/V3Utils.sol#L3562) · [L3567](../../datasets/test_cases/revert-lend-h4/buggy/V3Utils.sol#L3567)

### #133 · 将 mapTokenMember_Units 的指定成员份额转入调用者账本

lockUnits 从参数指定成员扣份额并将调用者作为接收人，无成员许可或 Router 身份检查。

~~~solidity
function lockUnits(uint units, address token, address member) external {
    mapTokenMember_Units[token][member] -= units;
    mapTokenMember_Units[token][msg.sender] += units;       // Assign to protocol
}
~~~

Pools.sol　[L746](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L746)

### #166 · 从指定账户扣投入资产并向指定账户铸造 Synth 或 LP

铸造入口从参数账户扣款，代币额度授权的是池合约，入口未核验原请求人取得对出资和受益人的决定权。

~~~solidity
nativeAsset.safeTransferFrom(from, address(this), nativeDeposit);
// …
synth.mint(to, amountSynth);
// …
nativeAsset.safeTransferFrom(from, address(this), nativeDeposit);
foreignAsset.safeTransferFrom(from, address(this), foreignDeposit);
// …
lp.mint(to, liquidity);
~~~

VaderPoolV2.sol　[L5976](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L5976) · [L6004](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L6004) · [L6140](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L6140) · [L6170](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L6170)

### #173 · 跨组件扣减 LP 持有者余额并给指定接收人记账

LP 代币额度只约束 PoolRouter 身份，通用路由分支未验证原 batch 请求人是否有权处置指定持有人的资产。

~~~solidity
if (operation == PoolDataTypes.Operation.ROUTE) {
    (address base, address fyToken, bytes memory poolcall) = abi.decode(data[i], (address, address, bytes));
    if (cache.base != base || cache.fyToken != fyToken) cache = PoolAddresses(base, fyToken, findPool(base, fyToken));
    _route(cache, poolcall);
// …
function _transfer(address src, address dst, uint wad) internal virtual returns (bool) {
    require(_balanceOf[src] >= wad, "ERC20: Insufficient balance");
    unchecked { _balanceOf[src] = _balanceOf[src] - wad; }
    _balanceOf[dst] = _balanceOf[dst] + wad;
~~~

JoinFactory.sol　[L5978](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L5978) · [L1207](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L1207)

### #172 · 部署到该工厂和资产对应的 CREATE2 地址并授予 ROOT

旧工厂的外部调用未认证治理接入方，即可占用该资产在同一工厂的规范 Join 地址并指派 ROOT，阻断受 auth 保护的接入。

~~~solidity
function createJoin(address asset) external override returns (address) {
  _nextAsset = asset;
  Join join = new Join{salt: keccak256(abi.encodePacked(asset))}();
  _nextAsset = address(0);
// …
join.grantRole(join.ROOT(), msg.sender);
join.renounceRole(join.ROOT(), address(this));
~~~

JoinFactory.sol　[L2125](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2125) · [L2130](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2130)
