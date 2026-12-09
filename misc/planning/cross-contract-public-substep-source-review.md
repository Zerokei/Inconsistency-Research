# 20 个目标机制的跨合约调用源码

registry 235，实验 115。每项选取一条正常业务分支。A.f 是包含外部调用语句的实际函数，B.g 是接收端有函数体的实现。上游业务入口、modifier、内部函数和配置条件另列。行号对应本仓库归档源码。

| 机制 | 项目 / GT | A.f 实现 | 外调处 | B.g 实现 |
|---|---|---|---|---|
| [4](#edge-4) | Behodler · H-01 | [Governable._governanceApproved](../../datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol#L220) | [L224](../../datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol#L224) | [FlashGovernanceArbiter.assertGovernanceApproved](../../datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol#L1855) |
| [13](#edge-13) | GYM Network · V-1 | [GymVaultsBank.claimAndDepositSinglePool](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L686) | [L703](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L703) | [GymSinglePool.depositFromOtherContract](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1786) |
| [31](#edge-31) | GFA / Reward · V-1 | [BEP20Token._toPawn](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L972) | [L984](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L984) | [Reward.setReward](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L127) |
| [32](#edge-32) | GFA / Reward · AC-CONFIG-REWARD-01 | [BEP20Token.constructor](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L490) | [L527](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L527) | [Reward.init](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L117) |
| [33](#edge-33) | GFA / Reward · AC-REWARD-GENERATION-01 | [BEP20Token._mineCoin](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L584) | [L590](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L590) | [Reward.generateReward](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L151) |
| [34](#edge-34) | GFA / Reward · AC-REWARD-RELEASE-01 | [BEP20Token._transfer](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L824) | [L873](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L873) | [Reward.releaseCoin](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L210) |
| [45](#edge-45) | DODO VendingMachine · V-1 | [DVMFactory.createDODOVendingMachine](../../experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/acquisition/dc/snapshots/dodo/94ba7fbd21adddcc7ecdcea467dd8efd961098ec/contracts/Factory/DVMFactory.sol#L73) | [L83](../../experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/acquisition/dc/snapshots/dodo/94ba7fbd21adddcc7ecdcea467dd8efd961098ec/contracts/Factory/DVMFactory.sol#L83) | [DVM.init](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L1418) |
| [75](#edge-75) | 88mph / NFT · V-1 | [NFTFactory.createClone](../../experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/acquisition/dc/snapshots/88mph/buggy/source/contracts/NFTFactory.sol#L16) | [L23](../../experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/acquisition/dc/snapshots/88mph/buggy/source/contracts/NFTFactory.sol#L23) | [NFT.init](../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/buggy/MainContractFlattened.sol#L1041) |
| [80](#edge-80) | Decent Bridge · M-02 | [DecentBridgeAdapter.bridge](../../datasets/test_cases/decent-bridge-m2/buggy/src/bridge_adapters/DecentBridgeAdapter.sol#L81) | [L117](../../datasets/test_cases/decent-bridge-m2/buggy/src/bridge_adapters/DecentBridgeAdapter.sol#L117) | [DecentEthRouter.bridgeWithPayload](../../datasets/test_cases/decent-bridge-m2/buggy/DecentEthRouter.sol#L532) |
| [81](#edge-81) | Decent · UTB · M-03 | [DecentBridgeAdapter.receiveFromBridge](../../datasets/test_cases/decent-bridge-m2/buggy/src/bridge_adapters/DecentBridgeAdapter.sol#L127) | [L147](../../datasets/test_cases/decent-bridge-m2/buggy/src/bridge_adapters/DecentBridgeAdapter.sol#L147) | [UTB.receiveFromBridge](../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L534) |
| [83](#edge-83) | Gondi · H-03 | [AuctionLoanLiquidator.settleAuction](../dataset-workbench/source-supplement-runs/20261029-remaining-gondi-m10/files/src/lib/AuctionLoanLiquidator.sol#L261) | [L288](../dataset-workbench/source-supplement-runs/20261029-remaining-gondi-m10/files/src/lib/AuctionLoanLiquidator.sol#L288) | [LiquidationDistributor.distribute](../../datasets/test_cases/gondi-h3/buggy/LiquidationDistributor.sol#L1776) |
| [84](#edge-84) | Gondi · M-10 | [MultiSourceLoan._validateOfferExecution](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L746) | [L760](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L760) | [Pool.validateOffer](../../datasets/test_cases/gondi-m10/buggy/Pool.sol#L4842) |
| [86](#edge-86) | Gro · H-03 | [BaseVaultAdaptor.strategyHarvest](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L5663) | [L5669](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L5669) | [Controller.distributeStrategyGainLoss](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L1686) |
| [115](#edge-115) | PoolTogether Draw Auction · H-02 | [RngAuctionRelayerDirect.relay](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngAuctionRelayerDirect.f1c6d14a.sol#L34) | [L39](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngAuctionRelayerDirect.f1c6d14a.sol#L39) | [RngRelayAuction.rngComplete](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L10454) |
| [133](#edge-133) | Vader · H-14 | [Router._handleTransferIn](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2798) | [L2802](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2802) | [Pools.lockUnits](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L746) |
| [142](#edge-142) | Vader · AC-USDV-ORIGIN-01 | [Router.moveTokenToPools](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2859) | [L2863](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2863) | [USDV.transferTo](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3022) |
| [143](#edge-143) | Vader · AC-VADER-ORIGIN-01 | [Router.moveTokenToPools](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2859) | [L2863](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2863) | [Vader.transferTo](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3567) |
| [vader-h14/H-11](#edge-vader-h14-h-11) | Vader · H-11 | [Router.swapWithSynthsWithLimit](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2545) | [L2570](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2570) | [Pools.swap](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L668) |
| [vader-h14/H-13](#edge-vader-h14-h-13) | Vader · H-13 | [Router.swapWithSynthsWithLimit](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2545) | [L2572](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2572) | [Pools.mintSynth](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L710) |
| [172](#edge-172) | Yield · M-07 | [Wand.addAsset](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L3559) | [L3566](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L3566) | [JoinFactory.createJoin](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2125) |

[20 项约束与效果](cross-contract-public-substep-v1.md) · [逐项裁决与来源](../../experiments/115-cross-contract-public-substep-scope/review.json)

<a id="edge-4"></a>

## 4 · Behodler · H-01

Limbo.disableProtocol 经继承的 governanceApproved modifier 进入 Governable 的内部函数。

相关实现见 [Limbo.disableProtocol](../../experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/acquisition/shared/behodler/6114b93033cb3e5629528bba1f5b88ee920a5844/contracts/Limbo.sol#L344)、[Governable.governanceApproved](../../datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol#L227)。

**A.f**　[Governable._governanceApproved · L220–225](../../datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol#L220)

```solidity
  function _governanceApproved(bool emergency) internal {
    bool successfulProposal = LimboDAOLike(DAO).successfulProposal(msg.sender);
    if (successfulProposal) {
      flashGoverner.setEnforcement(false);
    } else if (configured) flashGoverner.assertGovernanceApproved(msg.sender, address(this), emergency);
  }
```

**B.g**　[FlashGovernanceArbiter.assertGovernanceApproved · L1855–1876](../../datasets/test_cases/behodler-h1/buggy/FlashGovernanceArbiter.sol#L1855)

```solidity
  function assertGovernanceApproved(
    address sender,
    address target,
    bool emergency
  ) public {
    if (
      IERC20(flashGovernanceConfig.asset).transferFrom(sender, address(this), flashGovernanceConfig.amount) &&
      pendingFlashDecision[target][sender].unlockTime < block.timestamp
    ) {
      require(
        emergency || (block.timestamp - security.lastFlashGovernanceAct > security.epochSize),
        "Limbo: flash governance disabled for rest of epoch"
      );
      pendingFlashDecision[target][sender] = flashGovernanceConfig;
      pendingFlashDecision[target][sender].unlockTime += block.timestamp;

      security.lastFlashGovernanceAct = block.timestamp;
      emit flashDecision(sender, flashGovernanceConfig.asset, flashGovernanceConfig.amount, target);
    } else {
      revert("LIMBO: governance decision rejected.");
    }
  }
```


<a id="edge-13"></a>

## 13 · GYM Network · V-1

Bank 的公开业务入口自身发出外调。

**A.f**　[GymVaultsBank.claimAndDepositSinglePool · L686–711](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L686)

```solidity
    function claimAndDepositSinglePool(
        uint256 _pid,
        bool _isUnlocked,
        uint8 _periodId
    ) external {
        PoolInfo storage pool = poolInfo[_pid];
        UserInfo storage user = userInfo[_pid][msg.sender];
        updatePool(_pid);
        uint256 pending = (user.shares * pool.accRewardPerShare) / (1e18) - (user.rewardDebt);
        if (pending > 0) {
            uint256 distributeRewardTokenAmt = pending * RELATIONSHIP_REWARD / 100;
            IERC20(rewardPoolInfo.rewardToken).safeTransfer(relationship, distributeRewardTokenAmt);
            _distributeRewards(distributeRewardTokenAmt, rewardPoolInfo.rewardToken);

            IERC20(rewardPoolInfo.rewardToken).approve(singlePoolAddress, (pending - distributeRewardTokenAmt));
            IERC20(rewardPoolInfo.rewardToken).safeTransfer(singlePoolAddress, (pending - distributeRewardTokenAmt));

            IGymSinglePool(singlePoolAddress).depositFromOtherContract(
                (pending - distributeRewardTokenAmt),
                _periodId,
                _isUnlocked,
                msg.sender
            );
        }
        user.rewardDebt = (user.shares * (pool.accRewardPerShare)) / (1e18);
    }
```

**B.g**　[GymSinglePool.depositFromOtherContract · L1786–1794](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/MainContractFlattened.sol#L1786)

```solidity
    function depositFromOtherContract(
        uint256 _depositAmount,
        uint8 _periodId,
        bool isUnlocked,
        address _from
    ) external  {
        require(isPoolActive,'Contract is not running yet');
        _autoDeposit(_depositAmount,_periodId,isUnlocked,_from);
    }
```


<a id="edge-31"></a>

## 31 · GFA / Reward · V-1

BEP20Token.transfer 经 _transfer 的对应分支进入 _toPawn。

相关实现见 [BEP20Token.transfer](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L732)、[BEP20Token._transfer](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L824)。

**A.f**　[BEP20Token._toPawn · L972–987](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L972)

```solidity
  function _toPawn(uint256 amount) internal {
      uint256 mineCoinCnt = amount * _pawnMineMul / 100;
      dailyExchangePawnVolume = dailyExchangePawnVolume.sub(amount, "exchange not enough");
      uint256 price = _getPrice();
      address sender = msg.sender;
      uint256 burnCoin = amount.mul(PawnBurnRatio).div(100);
      if (_isBurn()) {
        _basicTransfer(sender, address(0xdead), burnCoin);
      } else {
        _basicTransfer(sender, BURN_ADDRESS, burnCoin);
      }
      _basicTransfer(sender, RECOMMEND_ADDRESS, amount - burnCoin);
      reward.setReward(sender, amount, mineCoinCnt, price);

      emit Pawn(sender, amount, dailyExchangePawnVolume);
  }
```

**B.g**　[Reward.setReward · L127–141](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L127)

```solidity
    function setReward(
        address rewardSender,
        uint256 amount,
        uint256 remain,
        uint256 price
    ) public {
        if (reward[rewardSender].length == 0) {
            rewardKeys.push(rewardSender);
        }

        reward[rewardSender].push(
            RewardData(rewardSender, amount, remain, price, block.timestamp)
        );
        _totalRemainCnt += remain;
    }
```


<a id="edge-32"></a>

## 32 · GFA / Reward · AC-CONFIG-REWARD-01

调用发生在主币构造期间。reward 是上一行 new Reward() 创建的实例。

**A.f**　[BEP20Token.constructor · L490–531](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L490)

```solidity
    constructor(
          string[] memory symbolParam, 
          address[] memory adr
            ) {

        _name = symbolParam[0];
        _symbol = symbolParam[1];
        _decimals = 18;
        _totalSupply = 9980000000000000000000000;
        contractAddress = address(this);

        USDT_TOKEN = adr[0];
        TARGET_ADDRESS = adr[1];
        FEE_ADDRESS = adr[2];
        RECOMMEND_ADDRESS = adr[3];
        BURN_ADDRESS = adr[4];

        dailyExchangeVolume = 0;
        dailyExchangePawnVolume = 0;

        uint256 minePool = 8000000000000000000000000;
        uint256 constractPool = _totalSupply - minePool;

        _tokenDistributor = new TokenDistributor(USDT_TOKEN);

        _balances[msg.sender] = constractPool;
        _balances[address(_tokenDistributor)] = minePool;

        _swapRouter = ISwapRouter(ROUTER_ADDRESS);
        IERC20(USDT_TOKEN).approve(address(_swapRouter), MAX);
        _allowances[address(this)][address(_swapRouter)] = MAX;

        ISwapFactory swapFactory = ISwapFactory(_swapRouter.factory());
        _mainPair = swapFactory.createPair(address(this), USDT_TOKEN);
        _swapPairList[_mainPair] = true;

        reward = new Reward();
        reward.init(mineDaliyRatio, _decimals, _mainPair);

        emit Transfer(address(0), msg.sender, constractPool);
        emit Transfer(address(0), address(_tokenDistributor), minePool);
    }
```

**B.g**　[Reward.init · L117–125](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L117)

```solidity
    function init(
        uint256 mineDaliyRatio,
        uint256 decimals,
        address mainPair
    ) public {
        _mineDaliyRatio = mineDaliyRatio;
        _decimals = decimals;
        _mainPair = mainPair;
    }
```


<a id="edge-33"></a>

## 33 · GFA / Reward · AC-REWARD-GENERATION-01

BEP20Token.transfer 经 _transfer、_tokenOperation 进入 _mineCoin；_getPrice 提供实参。

相关实现见 [BEP20Token.transfer](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L732)、[BEP20Token._transfer](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L824)、[BEP20Token._tokenOperation](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L884)、[BEP20Token._getPrice](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L593)。

**A.f**　[BEP20Token._mineCoin · L584–591](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L584)

```solidity
    function _mineCoin() internal {
      if (_balances[address(_tokenDistributor)] <= 0) {
        return;
      }
      
      lastMineTime = block.timestamp;
      reward.generateReward(_getPrice());
    }
```

**B.g**　[Reward.generateReward · L151–208](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L151)

```solidity
    function generateReward(uint256 coinPrice) public {
        coinPrice = coinPrice == 0 ? 1 * 10**_decimals : coinPrice;
        for (uint256 i = 0; i < rewardKeys.length; i++) {
            for (uint256 j = 0; j < reward[rewardKeys[i]].length; j++) {
                if (reward[rewardKeys[i]][j].remain == 0) {
                    continue;
                }

                uint256 pawnPrice = reward[rewardKeys[i]][j].price;
                uint256 targetRelease = reward[rewardKeys[i]][j].amount.mul(
                    _mineDaliyRatio
                ) / 100;
                uint256 fixMineCoin = targetRelease.mul(_fixMineCoinRatio).div(
                    100
                );
                uint256 sameCoinValue = (
                    ((targetRelease - fixMineCoin) * pawnPrice).div(coinPrice)
                );

                uint256 release = sameCoinValue + fixMineCoin;
                if (reward[rewardKeys[i]][j].remain < release) {
                    release = reward[rewardKeys[i]][j].remain;
                }

                if (waitRelease[rewardKeys[i]] != 0) {
                    waitRelease[rewardKeys[i]] += release;
                } else {
                    waitRelease[rewardKeys[i]] = release;
                }

                if (historyTotal[rewardKeys[i]] != 0) {
                    historyTotal[rewardKeys[i]] += release;
                } else {
                    historyTotal[rewardKeys[i]] = release;
                }
                reward[rewardKeys[i]][j].remain =
                    reward[rewardKeys[i]][j].remain -
                    release;
                history[rewardKeys[i]].push(
                    RewardHistory(
                        release,
                        sameCoinValue,
                        fixMineCoin,
                        coinPrice,
                        block.timestamp
                    )
                );
                _totalMineCnt += release;
                emit CoinReward(
                    rewardKeys[i],
                    release,
                    coinPrice,
                    sameCoinValue,
                    fixMineCoin
                );
            }
        }
    }
```


<a id="edge-34"></a>

## 34 · GFA / Reward · AC-REWARD-RELEASE-01

transfer 进入 _transfer。应连读外调返回后的付款语句。

相关实现见 [BEP20Token.transfer](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L732)。

**A.f**　[BEP20Token._transfer · L824–882](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/BEP20Token.sol#L824)

```solidity
  function _transfer(address sender, address recipient, uint256 amount) internal {
    require(sender != address(0), "BEP20: transfer from the zero address");
    require(recipient != address(0), "BEP20: transfer to the zero address");
    bool isBlack = _blackList[sender] || _blackList[recipient];
    require(!isBlack, "black");
    _balances[sender].sub(amount, "BEP20: transfer amount exceeds balance");


    if (!hasStart) {
      _basicTransfer(sender, recipient, amount);
      return;
    }

    if(_swapPairList[sender] || _swapPairList[recipient]) {
        uint256 fee;
        if (_swapPairList[recipient]) {
          if (block.timestamp >= lastLpBurnTime + lpBurnFrequency) {
            autoBurnLiquidityPairTokens();
          }
          fee = sale_fee;
        } else {
          fee = buy_fee;
        }

        if (_swapPairList[sender]) {
          uint256 pawnVolumnAmount = amount.mul(PawnVolumeRate).div(100);
          if(block.timestamp >= lastExchangeTime + resetExchangeVolumnFrequency) {
            lastExchangeTime = block.timestamp;
            dailyExchangeVolume = pawnVolumnAmount;
            dailyExchangePawnVolume = pawnVolumnAmount;
          } else {
            dailyExchangeVolume = dailyExchangeVolume + pawnVolumnAmount;
            dailyExchangePawnVolume = dailyExchangePawnVolume + pawnVolumnAmount;
          }
        }

        uint256 feeAmount = amount.mul(fee).div(100);

        _tokenOperation();
        _basicTransfer(sender, recipient, amount.sub(feeAmount));
        _basicTransfer(sender, FEE_ADDRESS, feeAmount);
    } else if (recipient == contractAddress) {
      if (amount == releaseAmount) {
        uint256 waitRelease = reward.getWaitReleaseCoin(sender);
        uint256 poolBalance =  _balances[address(_tokenDistributor)];
        if (poolBalance < waitRelease) {
            waitRelease = poolBalance;
        }

        reward.releaseCoin(sender);
        _basicTransfer(address(_tokenDistributor), sender, waitRelease);
        _basicTransfer(sender, recipient, amount);
      } else {
        _toPawn(amount);
      } 
    } else {
      _basicTransfer(sender, recipient, amount);
    }
  }
```

**B.g**　[Reward.releaseCoin · L210–215](../../datasets/test_cases/dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/buggy/MainContractFlattened.sol#L210)

```solidity
    function releaseCoin(address sender) public returns (uint256) {
        uint256 release = waitRelease[sender];
        waitRelease[sender] = 0;
        _totalRemainCnt -= release;
        return release;
    }
```


<a id="edge-45"></a>

## 45 · DODO VendingMachine · V-1

工厂对本次新建的克隆发出 init 调用，随后登记。

**A.f**　[DVMFactory.createDODOVendingMachine · L73–97](../../experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/acquisition/dc/snapshots/dodo/94ba7fbd21adddcc7ecdcea467dd8efd961098ec/contracts/Factory/DVMFactory.sol#L73)

```solidity
    function createDODOVendingMachine(
        address baseToken,
        address quoteToken,
        uint256 lpFeeRate,
        uint256 i,
        uint256 k,
        bool isOpenTWAP
    ) external returns (address newVendingMachine) {
        newVendingMachine = ICloneFactory(_CLONE_FACTORY_).clone(_DVM_TEMPLATE_);
        {
            IDVM(newVendingMachine).init(
                _DEFAULT_MAINTAINER_,
                baseToken,
                quoteToken,
                lpFeeRate,
                _DEFAULT_MT_FEE_RATE_MODEL_,
                i,
                k,
                isOpenTWAP
            );
        }
        _REGISTRY_[baseToken][quoteToken].push(newVendingMachine);
        _USER_REGISTRY_[tx.origin].push(newVendingMachine);
        emit NewDVM(baseToken, quoteToken, tx.origin, newVendingMachine);
    }
```

**B.g**　[DVM.init · L1418–1468](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/buggy/MainContractFlattened.sol#L1418)

```solidity
    function init(
        address maintainer,
        address baseTokenAddress,
        address quoteTokenAddress,
        uint256 lpFeeRate,
        address mtFeeRateModel,
        uint256 i,
        uint256 k,
        bool isOpenTWAP
    ) external {
        require(baseTokenAddress != quoteTokenAddress, "BASE_QUOTE_CAN_NOT_BE_SAME");
        _BASE_TOKEN_ = IERC20(baseTokenAddress);
        _QUOTE_TOKEN_ = IERC20(quoteTokenAddress);

        require(i > 0 && i <= 10**36);
        _I_ = i;

        require(k <= 10**18);
        _K_ = k;

        _LP_FEE_RATE_ = lpFeeRate;
        _MT_FEE_RATE_MODEL_ = IFeeRateModel(mtFeeRateModel);
        _MAINTAINER_ = maintainer;

        _IS_OPEN_TWAP_ = isOpenTWAP;
        if(isOpenTWAP) _BLOCK_TIMESTAMP_LAST_ = uint32(block.timestamp % 2**32);

        string memory connect = "_";
        string memory suffix = "DLP";

        name = string(abi.encodePacked(suffix, connect, addressToShortString(address(this))));
        symbol = "DLP";
        decimals = _BASE_TOKEN_.decimals();

        // ============================== Permit ====================================
        uint256 chainId;
        assembly {
            chainId := chainid()
        }
        DOMAIN_SEPARATOR = keccak256(
            abi.encode(
                // keccak256('EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)'),
                0x8b73c3c69bb8fe3d512ecc4cf759cc79239f7b179b0ffacaa9a75d522b39400f,
                keccak256(bytes(name)),
                keccak256(bytes("1")),
                chainId,
                address(this)
            )
        );
        // ==========================================================================
    }
```


<a id="edge-75"></a>

## 75 · 88mph / NFT · V-1

按登记版本的工厂与克隆实现配对，历史受害实例的创建日志尚未复核。

**A.f**　[NFTFactory.createClone · L16–31](../../experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/acquisition/dc/snapshots/88mph/buggy/source/contracts/NFTFactory.sol#L16)

```solidity
    function createClone(
        string calldata _tokenName,
        string calldata _tokenSymbol
    ) external returns (NFT) {
        NFT clone = NFT(createClone(template));

        // initialize
        clone.init(
            msg.sender,
            _tokenName,
            _tokenSymbol
        );

        emit CreateClone(address(clone));
        return clone;
    }
```

**B.g**　[NFT.init · L1041–1059](../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/buggy/MainContractFlattened.sol#L1041)

```solidity
    function init(
        address newOwner,
        string calldata tokenName,
        string calldata tokenSymbol
    ) external {
        _transferOwnership(newOwner);
        _tokenName = tokenName;
        _tokenSymbol = tokenSymbol;

        // register the supported interfaces to conform to ERC721 via ERC165
        _registerInterface(_INTERFACE_ID_ERC721_METADATA);

        // Derived contracts need only register support for their own interfaces,
        // we register support for ERC165 itself here
        _registerInterface(_INTERFACE_ID_ERC165);

        // register the supported interfaces to conform to ERC721 via ERC165
        _registerInterface(_INTERFACE_ID_ERC721);
    }
```


<a id="edge-80"></a>

## 80 · Decent Bridge · M-02

UTB.bridgeAndExecute 经 callBridge 先调用适配器，适配器再调用路由器。收费逻辑位于 UTB。

相关实现见 [UTB.bridgeAndExecute](../../datasets/test_cases/decent-bridge-m2/buggy/src/UTB.sol#L259)、[UTB.retrieveAndCollectFees](../../datasets/test_cases/decent-bridge-m2/buggy/src/UTB.sol#L228)、[UTB.callBridge](../../datasets/test_cases/decent-bridge-m2/buggy/src/UTB.sol#L282)。

**A.f**　[DecentBridgeAdapter.bridge · L81–125](../../datasets/test_cases/decent-bridge-m2/buggy/src/bridge_adapters/DecentBridgeAdapter.sol#L81)

```solidity
    function bridge(
        uint256 amt2Bridge,
        SwapInstructions memory postBridge,
        uint256 dstChainId,
        address target,
        address paymentOperator,
        bytes memory payload,
        bytes calldata additionalArgs,
        address payable refund
    ) public payable onlyUtb returns (bytes memory bridgePayload) {
        require(
            destinationBridgeAdapter[dstChainId] != address(0),
            string.concat("dst chain address not set ")
        );

        uint64 dstGas = abi.decode(additionalArgs, (uint64));

        bridgePayload = abi.encodeCall(
            this.receiveFromBridge,
            (postBridge, target, paymentOperator, payload, refund)
        );

        SwapParams memory swapParams = abi.decode(
            postBridge.swapPayload,
            (SwapParams)
        );

        if (!gasIsEth) {
            IERC20(bridgeToken).transferFrom(
                msg.sender,
                address(this),
                amt2Bridge
            );
            IERC20(bridgeToken).approve(address(router), amt2Bridge);
        }

        router.bridgeWithPayload{value: msg.value}(
            lzIdLookup[dstChainId],
            destinationBridgeAdapter[dstChainId],
            swapParams.amountIn,
            false,
            dstGas,
            bridgePayload
        );
    }
```

**B.g**　[DecentEthRouter.bridgeWithPayload · L532–550](../../datasets/test_cases/decent-bridge-m2/buggy/DecentEthRouter.sol#L532)

```solidity
    function bridgeWithPayload(
        uint16 _dstChainId,
        address _toAddress,
        uint _amount,
        bool deliverEth,
        uint64 _dstGasForCall,
        bytes memory additionalPayload
    ) public payable {
        return
            _bridgeWithPayload(
                MT_ETH_TRANSFER_WITH_PAYLOAD,
                _dstChainId,
                _toAddress,
                _amount,
                _dstGasForCall,
                additionalPayload,
                deliverEth
            );
    }
```


<a id="edge-81"></a>

## 81 · Decent · UTB · M-03

两端函数同名。A 端来自同审计版本的适配器，B 端是 UTB。

相关实现见 [BaseAdapter.onlyExecutor](../../datasets/test_cases/decent-bridge-m2/buggy/src/bridge_adapters/BaseAdapter.sol#L11)。

**A.f**　[DecentBridgeAdapter.receiveFromBridge · L127–154](../../datasets/test_cases/decent-bridge-m2/buggy/src/bridge_adapters/DecentBridgeAdapter.sol#L127)

```solidity
    function receiveFromBridge(
        SwapInstructions memory postBridge,
        address target,
        address paymentOperator,
        bytes memory payload,
        address payable refund
    ) public onlyExecutor {
        SwapParams memory swapParams = abi.decode(
            postBridge.swapPayload,
            (SwapParams)
        );

        IERC20(swapParams.tokenIn).transferFrom(
            msg.sender,
            address(this),
            swapParams.amountIn
        );

        IERC20(swapParams.tokenIn).approve(utb, swapParams.amountIn);

        IUTB(utb).receiveFromBridge(
            postBridge,
            target,
            paymentOperator,
            payload,
            refund
        );
    }
```

**B.g**　[UTB.receiveFromBridge · L534–542](../../datasets/test_cases/decent-utb-m3/buggy/UTB.sol#L534)

```solidity
    function receiveFromBridge(
        SwapInstructions memory postBridge,
        address target,
        address paymentOperator,
        bytes memory payload,
        address payable refund
    ) public {
        _swapAndExecute(postBridge, target, paymentOperator, payload, refund);
    }
```


<a id="edge-83"></a>

## 83 · Gondi · H-03

A 端取自同版本补充源码，B 端取自登记案例。

**A.f**　[AuctionLoanLiquidator.settleAuction · L261–303](../dataset-workbench/source-supplement-runs/20261029-remaining-gondi-m10/files/src/lib/AuctionLoanLiquidator.sol#L261)

```solidity
    function settleAuction(Auction calldata _auction, IMultiSourceLoan.Loan calldata _loan) external nonReentrant {
        address collateralAddress = _loan.nftCollateralAddress;
        uint256 tokenId = _loan.nftCollateralTokenId;
        _checkAuction(collateralAddress, tokenId, _auction);

        if (_auction.highestBidder == address(0)) {
            revert NoBidsError();
        }

        uint256 currentTime = block.timestamp;
        uint96 expiration = _auction.startTime + _auction.duration;
        uint96 withMargin = _auction.lastBidTime + _MIN_NO_ACTION_MARGIN;
        if ((withMargin > currentTime) || (currentTime < expiration)) {
            uint96 max = withMargin > expiration ? withMargin : expiration;
            revert AuctionNotOverError(max);
        }

        ERC721(collateralAddress).transferFrom(address(this), _auction.highestBidder, tokenId);

        uint256 highestBid = _auction.highestBid;
        uint256 triggerFee = highestBid.mulDivDown(_auction.triggerFee, _BPS);
        uint256 proceeds = highestBid - 2 * triggerFee;
        ERC20 asset = ERC20(_auction.asset);

        asset.safeTransfer(_auction.originator, triggerFee);
        asset.safeTransfer(msg.sender, triggerFee);
        asset.approve(address(_liquidationDistributor), proceeds);
        _liquidationDistributor.distribute(proceeds, _loan);
        IMultiSourceLoan(_auction.loanAddress).loanLiquidated(_auction.loanId, _loan);
        emit AuctionSettled(
            _auction.loanAddress,
            _auction.loanId,
            collateralAddress,
            tokenId,
            _auction.asset,
            proceeds,
            msg.sender,
            triggerFee
        );

        /// @dev Save gas + allow for future auctions for the same NFT
        delete _auctions[collateralAddress][tokenId];
    }
```

**B.g**　[LiquidationDistributor.distribute · L1776–1817](../../datasets/test_cases/gondi-h3/buggy/LiquidationDistributor.sol#L1776)

```solidity
    function distribute(uint256 _proceeds, IMultiSourceLoan.Loan calldata _loan) external {
        uint256[] memory owedPerTranche = new uint256[](_loan.tranche.length);
        uint256 totalPrincipalAndPaidInterestOwed = _loan.principalAmount;
        uint256 totalPendingInterestOwed = 0;
        for (uint256 i = 0; i < _loan.tranche.length;) {
            IMultiSourceLoan.Tranche calldata thisTranche = _loan.tranche[i];
            uint256 pendingInterest =
                thisTranche.principalAmount.getInterest(thisTranche.aprBps, block.timestamp - thisTranche.startTime);
            totalPrincipalAndPaidInterestOwed += thisTranche.accruedInterest;
            totalPendingInterestOwed += pendingInterest;
            owedPerTranche[i] += thisTranche.principalAmount + thisTranche.accruedInterest + pendingInterest;
            unchecked {
                ++i;
            }
        }

        if (_proceeds > totalPrincipalAndPaidInterestOwed + totalPendingInterestOwed) {
            for (uint256 i = 0; i < _loan.tranche.length;) {
                IMultiSourceLoan.Tranche calldata thisTranche = _loan.tranche[i];
                _handleTrancheExcess(
                    _loan.principalAddress,
                    thisTranche,
                    msg.sender,
                    _proceeds,
                    totalPrincipalAndPaidInterestOwed + totalPendingInterestOwed
                );
                unchecked {
                    ++i;
                }
            }
        } else {
            for (uint256 i = 0; i < _loan.tranche.length && _proceeds > 0;) {
                IMultiSourceLoan.Tranche calldata thisTranche = _loan.tranche[i];
                _proceeds = _handleTrancheInsufficient(
                    _loan.principalAddress, thisTranche, msg.sender, _proceeds, owedPerTranche[i]
                );
                unchecked {
                    ++i;
                }
            }
        }
    }
```


<a id="edge-84"></a>

## 84 · Gondi · M-10

emitLoan 经 _processOffersFromExecutionData 进入 _validateOfferExecution。接口 ILoanManager 在目标分支对应 Pool。权限结论以已登记清算角色有调用能力为条件。

相关实现见 [MultiSourceLoan.emitLoan](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L124)、[MultiSourceLoan._processOffersFromExecutionData](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L981)、[LoanManager.onlyAcceptedCallers](../../datasets/test_cases/gondi-m10/buggy/Pool.sol#L4222)。

**A.f**　[MultiSourceLoan._validateOfferExecution · L746–788](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L746)

```solidity
    function _validateOfferExecution(
        OfferExecution calldata _offerExecution,
        uint256 _tokenId,
        address _lender,
        address _offerer,
        bytes calldata _lenderOfferSignature,
        uint256 _feeFraction,
        uint256 _totalAmount
    ) private {
        LoanOffer calldata offer = _offerExecution.offer;
        address lender = offer.lender;
        uint256 offerId = offer.offerId;

        if (lender.code.length > 0) {
            ILoanManager(lender).validateOffer(abi.encode(_offerExecution), _feeFraction);
        } else {
            _checkSignature(lender, offer.hash(), _lenderOfferSignature);
        }

        if (block.timestamp > offer.expirationTime) {
            revert ExpiredOfferError(offer.expirationTime);
        }

        if (isOfferCancelled[_lender][offerId] || (offerId <= minOfferId[_lender])) {
            revert CancelledOrExecutedOfferError(_lender, offerId);
        }

        if (_offerExecution.amount + _totalAmount > offer.principalAmount) {
            revert InvalidAmountError(_offerExecution.amount + _totalAmount, offer.principalAmount);
        }

        if (offer.duration == 0) {
            revert ZeroDurationError();
        }
        if (offer.aprBps == 0) {
            revert ZeroInterestError();
        }
        if ((offer.capacity > 0) && (_used[_offerer][offer.offerId] + _offerExecution.amount > offer.capacity)) {
            revert MaxCapacityExceededError();
        }

        _checkValidators(_offerExecution.offer, _tokenId);
    }
```

**B.g**　[Pool.validateOffer · L4842–4866](../../datasets/test_cases/gondi-m10/buggy/Pool.sol#L4842)

```solidity
    function validateOffer(bytes calldata _offer, uint256 _protocolFee) external override onlyAcceptedCallers {
        if (!isActive) {
            revert PoolStatusError();
        }
        uint256 currentBalance = asset.balanceOf(address(this)) - getAvailableToWithdraw;
        uint256 baseRateBalance = IBaseInterestAllocator(getBaseInterestAllocator).getAssetsAllocated();
        uint256 undeployedAssets = currentBalance + baseRateBalance;
        (uint256 principalAmount, uint256 apr) = IPoolOfferHandler(getUnderwriter).validateOffer(
            IBaseInterestAllocator(getBaseInterestAllocator).getBaseAprWithUpdate(), _offer
        );

        /// @dev Since the balance of the pool includes capital that is waiting to be claimed by the queues,
        ///      we need to check if the pool has enough capital to fund the loan.
        ///      If that's not the case, and the principal is larger than the currentBalance, the we need to reallocate
        ///      part of it.
        if (principalAmount > undeployedAssets) {
            revert InsufficientAssetsError();
        } else if (principalAmount > currentBalance) {
            IBaseInterestAllocator(getBaseInterestAllocator).reallocate(
                currentBalance, principalAmount - currentBalance, true
            );
        }
        /// @dev If the txn doesn't revert, we can assume the loan was executed.
        _outstandingValues = _getNewLoanAccounting(principalAmount, _netApr(apr, _protocolFee));
    }
```


<a id="edge-86"></a>

## 86 · Gro · H-03

发出调用的函数声明在 BaseVaultAdaptor。Controller 另会继续调用 PnL，此处 B 是 Controller。

**A.f**　[BaseVaultAdaptor.strategyHarvest · L5663–5674](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L5663)

```solidity
    function strategyHarvest(uint256 index) external override onlyWhitelist returns (bool harvested) {
        require(index < strategiesLength, "invalid index");
        uint256 beforeAssets = vaultTotalAssets();
        _strategyHarvest(index);
        uint256 afterAssets = vaultTotalAssets();
        if (afterAssets > beforeAssets) {
            _controller().distributeStrategyGainLoss(afterAssets.sub(beforeAssets), 0);
        } else if (afterAssets < beforeAssets) {
            _controller().distributeStrategyGainLoss(0, beforeAssets.sub(afterAssets));
        }
        harvested = true;
    }
```

**B.g**　[Controller.distributeStrategyGainLoss · L1686–1713](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L1686)

```solidity
    function distributeStrategyGainLoss(uint256 gain, uint256 loss) external override {
        uint256 index = vaultIndexes[msg.sender];
        require(index > 0 || index <= N_COINS + 1, "!VaultAdaptor");
        IPnL ipnl = IPnL(pnl);
        IBuoy ibuoy = IBuoy(buoy);
        uint256 gainUsd;
        uint256 lossUsd;
        index = index - 1;
        if (index < N_COINS) {
            if (gain > 0) {
                gainUsd = ibuoy.singleStableToUsd(gain, index);
            } else if (loss > 0) {
                lossUsd = ibuoy.singleStableToUsd(loss, index);
            }
        } else {
            if (gain > 0) {
                gainUsd = ibuoy.lpToUsd(gain);
            } else if (loss > 0) {
                lossUsd = ibuoy.lpToUsd(loss);
            }
        }
        ipnl.distributeStrategyGainLoss(gainUsd, lossUsd, reward);
        // Check if curve spot price within tollerance, if so update them
        if (ibuoy.updateRatios()) {
            // If the curve ratios were successfully updated, realize system price changes
            ipnl.distributePriceChange(_totalAssets());
        }
    }
```


<a id="edge-115"></a>

## 115 · PoolTogether Draw Auction · H-02

relay 执行低层 call；继承的 encodeCalldata 指定 rngComplete.selector。接收方为 RngRelayAuction 时对应此边。

相关实现见 [RngAuctionRelayer.encodeCalldata](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngAuctionRelayer.f1c6d14a.sol#L31)。

**A.f**　[RngAuctionRelayerDirect.relay · L34–45](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngAuctionRelayerDirect.f1c6d14a.sol#L34)

```solidity
    function relay(
        IRngAuctionRelayListener _rngAuctionRelayListener,
        address _relayRewardRecipient
    ) external returns (bytes memory) {
        bytes memory data = encodeCalldata(_relayRewardRecipient);
        (bool success, bytes memory returnData) = address(_rngAuctionRelayListener).call(data);
        if (!success) {
            revert DirectRelayFailed(returnData);
        }
        emit DirectRelaySuccess(_relayRewardRecipient, returnData);
        return returnData;
    }
```

**B.g**　[RngRelayAuction.rngComplete · L10454–10499](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L10454)

```solidity
  function rngComplete(
    uint256 _randomNumber,
    uint256 _rngCompletedAt,
    address _rewardRecipient,
    uint32 _sequenceId,
    AuctionResult calldata _rngAuctionResult
  ) external returns (bytes32) {
    if (_sequenceHasCompleted(_sequenceId)) revert SequenceAlreadyCompleted();
    uint64 _auctionElapsedSeconds = uint64(block.timestamp < _rngCompletedAt ? 0 : block.timestamp - _rngCompletedAt);
    if (_auctionElapsedSeconds > (_auctionDurationSeconds-1)) revert AuctionExpired();
    // Calculate the reward fraction and set the draw auction results
    UD2x18 rewardFraction = _fractionalReward(_auctionElapsedSeconds);
    _auctionResults.rewardFraction = rewardFraction;
    _auctionResults.recipient = _rewardRecipient;
    _lastSequenceId = _sequenceId;

    AuctionResult[] memory auctionResults = new AuctionResult[](2);
    auctionResults[0] = _rngAuctionResult;
    auctionResults[1] = AuctionResult({
      rewardFraction: rewardFraction,
      recipient: _rewardRecipient
    });

    uint32 drawId = prizePool.closeDraw(_randomNumber);

    uint256 futureReserve = prizePool.reserve() + prizePool.reserveForOpenDraw();
    uint256[] memory _rewards = RewardLib.rewards(auctionResults, futureReserve);

    emit RngSequenceCompleted(
      _sequenceId,
      drawId,
      _rewardRecipient,
      _auctionElapsedSeconds,
      rewardFraction
    );

    for (uint8 i = 0; i < _rewards.length; i++) {
      uint104 _reward = uint104(_rewards[i]);
      if (_reward > 0) {
        prizePool.withdrawReserve(auctionResults[i].recipient, _reward);
        emit AuctionRewardDistributed(_sequenceId, auctionResults[i].recipient, i, _reward);
      }
    }

    return bytes32(uint(drawId));
  }
```


<a id="edge-133"></a>

## 133 · Vader · H-14

Router.borrow 经 borrowForMember 到 _handleTransferIn，由其在份额抵押分支发出调用。

相关实现见 [Router.borrow](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2722)、[Router.borrowForMember](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2726)。

**A.f**　[Router._handleTransferIn · L2798–2805](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2798)

```solidity
    function _handleTransferIn(address _member, address _collateralAsset, uint _amount) internal returns(uint _inputAmount){
        if(isBase(_collateralAsset) || iPOOLS(POOLS).isSynth(_collateralAsset)){
            _inputAmount = _getFunds(_collateralAsset, _amount); // Get funds
        }else if(isPool(_collateralAsset)){
             iPOOLS(POOLS).lockUnits(_amount, _collateralAsset, _member); // Lock units to protocol
             _inputAmount = _amount;
        }
    }
```

**B.g**　[Pools.lockUnits · L746–749](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L746)

```solidity
    function lockUnits(uint units, address token, address member) external {
        mapTokenMember_Units[token][member] -= units;
        mapTokenMember_Units[token][msg.sender] += units;       // Assign to protocol
    }
```


<a id="edge-142"></a>

## 142 · Vader · AC-USDV-ORIGIN-01

Router.addLiquidity 经 moveTokenToPools 走 transferTo 分支，本行取 _token 为 USDV。

相关实现见 [Router.addLiquidity](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2518)。

**A.f**　[Router.moveTokenToPools · L2859–2872](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2859)

```solidity
    function moveTokenToPools(address _token, uint _amount) internal returns(uint safeAmount) {
        if(_token == VADER || _token == USDV || iPOOLS(POOLS).isSynth(_token)){
            safeAmount = _amount;
            if(tx.origin==msg.sender){
                iERC20(_token).transferTo(POOLS, _amount);
            }else{
                iERC20(_token).transferFrom(msg.sender, POOLS, _amount);
            }
        } else {
            uint _startBal = iERC20(_token).balanceOf(POOLS);
            iERC20(_token).transferFrom(msg.sender, POOLS, _amount);
            safeAmount = iERC20(_token).balanceOf(POOLS) - _startBal;
        }
    }
```

**B.g**　[USDV.transferTo · L3022–3025](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3022)

```solidity
    function transferTo(address recipient, uint amount) external virtual override returns (bool) {
        _transfer(tx.origin, recipient, amount);
        return true;
    }
```


<a id="edge-143"></a>

## 143 · Vader · AC-VADER-ORIGIN-01

与 142 共用 Router 中同一处外调，本行取 _token 为 VADER，对应另一个代币实现。

相关实现见 [Router.addLiquidity](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2518)。

**A.f**　[Router.moveTokenToPools · L2859–2872](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2859)

```solidity
    function moveTokenToPools(address _token, uint _amount) internal returns(uint safeAmount) {
        if(_token == VADER || _token == USDV || iPOOLS(POOLS).isSynth(_token)){
            safeAmount = _amount;
            if(tx.origin==msg.sender){
                iERC20(_token).transferTo(POOLS, _amount);
            }else{
                iERC20(_token).transferFrom(msg.sender, POOLS, _amount);
            }
        } else {
            uint _startBal = iERC20(_token).balanceOf(POOLS);
            iERC20(_token).transferFrom(msg.sender, POOLS, _amount);
            safeAmount = iERC20(_token).balanceOf(POOLS) - _startBal;
        }
    }
```

**B.g**　[Vader.transferTo · L3567–3570](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3567)

```solidity
    function transferTo(address recipient, uint amount) external virtual override returns (bool) {
        _transfer(tx.origin, recipient, amount);
        return true;
    }
```


<a id="edge-vader-h14-h-11"></a>

## vader-h14/H-11 · Vader · H-11

选取 Router 交易中以 base 为输入的 swap 分支。

**A.f**　[Router.swapWithSynthsWithLimit · L2545–2593](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2545)

```solidity
    function swapWithSynthsWithLimit(uint inputAmount, address inputToken, bool inSynth, address outputToken, bool outSynth, uint slipLimit) public returns (uint outputAmount) {
        address _member = msg.sender;
        if(!inSynth){
            moveTokenToPools(inputToken, inputAmount);
        } else {
            moveTokenToPools(iPOOLS(POOLS).getSynth(inputToken), inputAmount);
        }
        address _base;
        if(iPOOLS(POOLS).isAnchor(inputToken) || iPOOLS(POOLS).isAnchor(outputToken)) {
            _base = VADER;
        } else {
            _base = USDV;
        }
        if (isBase(outputToken)) {
            // Token||Synth -> BASE
            require(iUTILS(UTILS()).calcSwapSlip(inputAmount, iPOOLS(POOLS).getTokenAmount(inputToken)) <= slipLimit);
            if(!inSynth){
                outputAmount = iPOOLS(POOLS).swap(_base, inputToken, _member, true);
            } else {
                outputAmount = iPOOLS(POOLS).burnSynth(_base, inputToken, _member);
            }
        } else if (isBase(inputToken)) {
            // BASE -> Token||Synth
            require(iUTILS(UTILS()).calcSwapSlip(inputAmount, iPOOLS(POOLS).getBaseAmount(outputToken)) <= slipLimit);
            if(!outSynth){
                outputAmount = iPOOLS(POOLS).swap(_base, outputToken, _member, false);
            } else {
                outputAmount = iPOOLS(POOLS).mintSynth(_base, outputToken, _member);
            }
        } else if (!isBase(inputToken) && !isBase(outputToken)) {
            // Token||Synth -> Token||Synth
            require(iUTILS(UTILS()).calcSwapSlip(inputAmount, iPOOLS(POOLS).getTokenAmount(inputToken)) <= slipLimit);
            if(!inSynth){
                iPOOLS(POOLS).swap(_base, inputToken, POOLS, true);
            } else {
                iPOOLS(POOLS).burnSynth(_base, inputToken, POOLS);
            }
            require(iUTILS(UTILS()).calcSwapSlip(inputAmount, iPOOLS(POOLS).getBaseAmount(outputToken)) <= slipLimit);
            if(!outSynth){
                outputAmount = iPOOLS(POOLS).swap(_base, outputToken, _member, false);
            } else {
                outputAmount = iPOOLS(POOLS).mintSynth(_base, outputToken, _member);
            }
        }
        _handlePoolReward(_base, inputToken);
        _handlePoolReward(_base, outputToken);
        _handleAnchorPriceUpdate(inputToken);
        _handleAnchorPriceUpdate(outputToken); 
    }
```

**B.g**　[Pools.swap · L668–686](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L668)

```solidity
    function swap(address base, address token, address member, bool toBase) external returns (uint outputAmount) {
        if(toBase){
            uint _actualInput = getAddedAmount(token, token);
            outputAmount = iUTILS(UTILS()).calcSwapOutput(_actualInput, mapToken_tokenAmount[token], mapToken_baseAmount[token]);
            uint _swapFee = iUTILS(UTILS()).calcSwapFee(_actualInput, mapToken_tokenAmount[token], mapToken_baseAmount[token]);
            mapToken_tokenAmount[token] += _actualInput;
            mapToken_baseAmount[token] -= outputAmount;
            emit Swap(member, token, _actualInput, base, outputAmount, _swapFee);
            transferOut(base, outputAmount, member);
        } else {
            uint _actualInput = getAddedAmount(base, token);
            outputAmount = iUTILS(UTILS()).calcSwapOutput(_actualInput, mapToken_baseAmount[token], mapToken_tokenAmount[token]);
            uint _swapFee = iUTILS(UTILS()).calcSwapFee(_actualInput, mapToken_baseAmount[token], mapToken_tokenAmount[token]);
            mapToken_baseAmount[token] += _actualInput;
            mapToken_tokenAmount[token] -= outputAmount;
            emit Swap(member, base, _actualInput, token, outputAmount, _swapFee);
            transferOut(token, outputAmount, member);
        }
    }
```


<a id="edge-vader-h14-h-13"></a>

## vader-h14/H-13 · Vader · H-13

选取 Router 的 mintSynth 分支。Vault.harvest 另有通往同一入口的生产调用。

相关实现见 [Vault.harvest](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3798)。

**A.f**　[Router.swapWithSynthsWithLimit · L2545–2593](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2545)

```solidity
    function swapWithSynthsWithLimit(uint inputAmount, address inputToken, bool inSynth, address outputToken, bool outSynth, uint slipLimit) public returns (uint outputAmount) {
        address _member = msg.sender;
        if(!inSynth){
            moveTokenToPools(inputToken, inputAmount);
        } else {
            moveTokenToPools(iPOOLS(POOLS).getSynth(inputToken), inputAmount);
        }
        address _base;
        if(iPOOLS(POOLS).isAnchor(inputToken) || iPOOLS(POOLS).isAnchor(outputToken)) {
            _base = VADER;
        } else {
            _base = USDV;
        }
        if (isBase(outputToken)) {
            // Token||Synth -> BASE
            require(iUTILS(UTILS()).calcSwapSlip(inputAmount, iPOOLS(POOLS).getTokenAmount(inputToken)) <= slipLimit);
            if(!inSynth){
                outputAmount = iPOOLS(POOLS).swap(_base, inputToken, _member, true);
            } else {
                outputAmount = iPOOLS(POOLS).burnSynth(_base, inputToken, _member);
            }
        } else if (isBase(inputToken)) {
            // BASE -> Token||Synth
            require(iUTILS(UTILS()).calcSwapSlip(inputAmount, iPOOLS(POOLS).getBaseAmount(outputToken)) <= slipLimit);
            if(!outSynth){
                outputAmount = iPOOLS(POOLS).swap(_base, outputToken, _member, false);
            } else {
                outputAmount = iPOOLS(POOLS).mintSynth(_base, outputToken, _member);
            }
        } else if (!isBase(inputToken) && !isBase(outputToken)) {
            // Token||Synth -> Token||Synth
            require(iUTILS(UTILS()).calcSwapSlip(inputAmount, iPOOLS(POOLS).getTokenAmount(inputToken)) <= slipLimit);
            if(!inSynth){
                iPOOLS(POOLS).swap(_base, inputToken, POOLS, true);
            } else {
                iPOOLS(POOLS).burnSynth(_base, inputToken, POOLS);
            }
            require(iUTILS(UTILS()).calcSwapSlip(inputAmount, iPOOLS(POOLS).getBaseAmount(outputToken)) <= slipLimit);
            if(!outSynth){
                outputAmount = iPOOLS(POOLS).swap(_base, outputToken, _member, false);
            } else {
                outputAmount = iPOOLS(POOLS).mintSynth(_base, outputToken, _member);
            }
        }
        _handlePoolReward(_base, inputToken);
        _handlePoolReward(_base, outputToken);
        _handleAnchorPriceUpdate(inputToken);
        _handleAnchorPriceUpdate(outputToken); 
    }
```

**B.g**　[Pools.mintSynth · L710–720](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L710)

```solidity
    function mintSynth(address base, address token, address member) external returns (uint outputAmount) {
        require(iFACTORY(FACTORY).isSynth(getSynth(token)), "!synth");
        uint _actualInputBase = getAddedAmount(base, token);                    // Get input
        uint _synthUnits = iUTILS(UTILS()).calcSynthUnits(_actualInputBase, mapToken_baseAmount[token], mapToken_Units[token]);     // Get Units
        outputAmount = iUTILS(UTILS()).calcSwapOutput(_actualInputBase, mapToken_baseAmount[token], mapToken_tokenAmount[token]);   // Get output
        mapTokenMember_Units[token][address(this)] += _synthUnits;                  // Add units for self
        mapToken_Units[token] += _synthUnits;                                       // Add supply
        mapToken_baseAmount[token] += _actualInputBase;                             // Add BASE 
        emit AddLiquidity(member, base, _actualInputBase, token, 0, _synthUnits);   // Add Liquidity Event
        iFACTORY(FACTORY).mintSynth(getSynth(token), member, outputAmount);         // Ask factory to mint to member
    }
```


<a id="edge-172"></a>

## 172 · Yield · M-07

B 是既有的 JoinFactory。新 Join 在 B.g 中创建，登记动作在 Wand 中继续执行。

**A.f**　[Wand.addAsset · L3559–3574](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L3559)

```solidity
    function addAsset(
        bytes6 assetId,
        address asset
    ) public auth {
        // Add asset to cauldron, deploy new Join, and add it to the ladle
        require (address(asset) != address(0), "Asset required");
        cauldron.addAsset(assetId, asset);
        AccessControl join = AccessControl(joinFactory.createJoin(asset));  // We need the access control methods of Join
        bytes4[] memory sigs = new bytes4[](2);
        sigs[0] = JOIN;
        sigs[1] = EXIT;
        join.grantRoles(sigs, address(ladle));
        join.grantRole(join.ROOT(), msg.sender);
        // join.renounceRole(join.ROOT(), address(this));  // If Wand gives up ownership it can't create fyToken
        ladle.addJoin(assetId, address(join));
    }
```

**B.g**　[JoinFactory.createJoin · L2125–2136](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2125)

```solidity
  function createJoin(address asset) external override returns (address) {
    _nextAsset = asset;
    Join join = new Join{salt: keccak256(abi.encodePacked(asset))}();
    _nextAsset = address(0);

    join.grantRole(join.ROOT(), msg.sender);
    join.renounceRole(join.ROOT(), address(this));
    
    emit JoinCreated(asset, address(join));

    return address(join);
  }
```
