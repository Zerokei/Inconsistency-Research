# 123 个 GT 的实际编译与求解结果

严格命中要求执行宿主生成创建字节码、同一授权错误的源级义务可满足。类型命中表示该宿主仅通过类型编译。列“附近风险”只统计按入口或子调用关联的原始报警。

| 根因 | 项目 | 先前表达判断 | 本轮 | 附近风险 | 可复算回执 / 未命中理由 |
|---|---|---|---|---:|---|
| 1 | Axelar | 部分 | 未命中 | 0 | Axelar 构建成功，完整回执没有只读 `RemoteAddressValidator.validateSender`。实际分析的 `InterchainTokenService.execute` 与 `executeWithToken` 也没有来源链与服务地址联合鉴权的查询。 |
| 2 | Backd | 超出 | 未命中 | 0 | 公开 `executeInflationRateUpdate` 已有字节码和入口记录，未生成任何查询。没有把 `lastEvent` 的首次改写同治理启动入口要求的零值联系起来。 |
| 3 | Basin | 超出 | 未命中 | 1 | `upgradeToAndCall` 的 C1 风险位于兼容性检查之后，报告调用者可控制委托调用的目标和数据。查询和图都没有记录写入代理实现槽这一受保护操作。直接 `upgradeTo` 无查询。 |
| 4 | Behodler | 直接 | 字节码命中 | 1 | `assertGovernanceApproved` 的 E2 记录把调用者填入的 `sender` 识别为 `transferFrom` 的付款人，仲裁器收取押金，本次指令未受付款人授权绑定。源码中的押金锁定也按同一个 `sender` 登记。 [E2 · ea1f0de3504587611ea93ff1](runs/formal-c4-behodler/01-solve.json.gz) FlashGovernanceArbiter.assertGovernanceApproved，contracts/DAO/FlashGovernanceArbiter.sol 第 66 行。 |
| AC-INIT-CONFIG-CLOSE-01 | Behodler | 超出 | 未命中 | 0 | 多个 Governable 生产宿主的 endConfiguration 已枚举，无义务连接 configured 的公开写入和随后配置资格收回。 |
| 5 | Behodler | 超出 | 未命中 | 0 | `parameterize` 入口已求解，未生成查询。没有比较未投票阶段的提案参数写入与提案编辑者权限。 |
| 6 | BendDAO | 直接 | 未命中 | 2 | 两条 E2 风险分别指向从池中退付剩余出价，以及清算人向池中补差。没有对托管拍卖款所购抵押 NFT 的实际接收者与同一贷款的 `lastBidder` 做绑定判断。 |
| 7 | Centrifuge | 直接 | 未命中 | 0 | `deposit` 和领取型 `mint` 的图分别停在 `processDeposit`、`processMint`，调用目标实现未绑定。两个回执均无查询，未跟到按 `receiver` 消费已结算领取额度的账本写入。 |
| 8 | Connext | 直接 | 字节码命中 | 2 | E2 报告 ERC-20 `transferFrom` 的付款人是外部给定的 `router`，池入金目的为协议自身。风险对应未绑定 router 的本次入池指令。同入口的 router 余额增记报警没有用于匹配。 [E2 · 51b0d7f6eb6df255d766327b](runs/formal-c4-connext/01-solve.json.gz) TransactionManager.addLiquidity，contracts/lib/LibERC20.sol 第 19 行。 |
| 9 | Curves | 部分 | 未命中 | 0 | `setCurves` 编译并形成入口，但无查询。没有保护该配置写入，也没有把写入的实例与后续费用权益所用的持仓凭证相连。 |
| 10 | Curves | 超出 | 未命中 | 0 | 实际回执纳入 `Security`、`Curves` 和 `FeeSplitter` 的受影响管理入口，均未产生查询。没有对 `onlyOwner` 或 `onlyManager` 中不起控制作用的身份比较与其后的受保护管理写入作判断。 |
| 11 | TSURUWrapper | 直接 | 字节码命中 | 2 | E3 记录从 `onERC1155Received` 到 ERC-20 余额增记，受益人来自调用者填写的 `from`。进入增记的分支未获实际 ERC-1155 来源认证，回执指向登记的包装币增记。 [E3 · 1d7edb37b023ed62a38ab942](runs/deployment-87239eb2f384c9a8/01-solve.json.gz) TSURUWrapper.onERC1155Received，TSURUWrapper.sol 第 1652 行。 |
| 12 | LeetSwapV2Pair | 直接 | 未命中 | 0 | 图已记录由交易对向固定 `fees` 地址转出调用者指定的代币，但没有生成查询。该投影略过了付款人是执行合约且收款方固定的路径，未检查独立计费指令的权限。 |
| 13 | GYM Network | 直接 | 未命中 | 0 | 两份构建都跟进 `GymSinglePool._autoDeposit` 的本金等 `userInfo` 写入，求解只产生协议给自身额度的 C2 `no_risk`。无资金交付时仍能为外部给定的 `_from` 建立仓位的受保护增记没有被询问。 |
| 16 | ShadowFi | 直接 | 字节码命中 | 8 | `burn` 的 E1 回执在 `_transferFrom` 的扣减点把外部给定的 `account` 作为 `_balances` 的被扣主体。该路径无需本人或 allowance，符合通过销毁入口处分别人的既有余额这一根因。 [E1 · f4288b96035f428ec4bf98a2](runs/deployment-ff6aff6949efa506/01-solve.json.gz) ShadowFi.burn，ShadowFi.sol 第 684 行。 |
| 17 | TrustPad | 部分 | 未命中 | 2 | C2 已报未认证 caller 自报锁定起点，E3 另报写入该起点。两条查询均未把旧本金计算的 `rewardDebt` 与随后新增本金及按继承起点计提的奖励联系起来。 |
| 18 | ALP / StableCoinVault | 直接 | 字节码命中 | 7 | 独立公开 `_swap` 的 C1 回执记录固定聚合器由金库调用，实际数据来自任意调用者的 `aggregatorData`。无需经过存入、赎回或结算入口即可到达该指令，匹配登记的金库调用权限缺口。 [C1 · 6d13a0bea3760df753130b6d](runs/deployment-b64a4e91d5b71bf1/01-solve.json.gz) StableCoinVault._swap，b01/contracts/BasePortfolioV2.sol 第 540 行。 |
| 20 | AISPACE | 超出 | 未命中 | 0 | `setSwapPairs` 有字节码但没有任何查询。回执未检验谁能写入供后续转账采用的 `Pairs` 分类配置。 |
| 21 | AurumNodePool | 超出 | 未命中 | 0 | `changeNodePrice` 和 `changeRewardPerNode` 都形成了入口，但无查询。未核对外部调用者改写全局购价或奖励比例的权限。 |
| 22 | OpenLeverage · RewardVaultDelegator / RewardVault | 超出 | 未命中 | 0 | 已编译的 `RewardVault.initialize` 没有查询。回执未建模代理已完成构造初始化后，同一代理 `admin` 仍可被外部入口覆盖的状态关系。 |
| 23 | MinterProxyV2 · Chainge Finance | 直接 | 字节码命中 | 7 | 重跑后 ERC-20 兑换路径可满足。C1 回执把外部提供的 `target` 与 `callData` 绑定到代理身份发出的实际下游调用。收取调用者入金和检查兑换产出均未为这笔下游操作提供授权。 [C1 · a5e6c2ccc1e0024b4d22576a](runs/deployment-d272d460725f31cd/01-solve.json.gz) MinterProxyV2.swap，contracts/MinterProxyV2.sol 第 220 行。 |
| 24 | MinterProxyV2 · Chainge Finance | 部分 | 未命中 | 7 | 重跑后的 C2 回执报告代理将外部指定的 `target` 设为代币授权对象。查询没有检验额度超出本次入金的范围，也没有跟踪成功返回后额度继续覆盖留存资产的时间关系，仍缺少登记根因的两个条件。 |
| 25 | BabySwap · BabySmartRouter | 直接 | 未命中 | 7 | 九个入口均有实际回执，图已看到自选工厂、其交易对及上报调用，但风险只涉及流向某交易对的 WETH、发给指定收款人的 ETH 或退款。没有报计奖端采信的成交实例与实际交易对未绑定。 |
| 26 | V3Migrator · Biswap | 直接 | 字节码命中 | 5 | E2 回执跟到迁移开头的 LP `transferFrom`，付款人由外部输入 `params.recipient` 决定，与实际调用者可以不同。该记录指向实际迁移扣取，不依赖后续退款或新仓位收款报警。 [E2 · f4a7b5840d050ef1a9c1f9be](runs/deployment-cd858ee73dbf6e44/01-solve.json.gz) V3Migrator.migrate，contracts/periphery/V3Migrator.sol 第 51 行。 |
| 27 | cERC20 · Melo | 直接 | 字节码命中 | 1 | 公开 `mint` 的 E3 回执把调用者给定 `account` 绑定到 `_balances` 的增记，路径没有发行者认证或入金证明。 [E3 · 24d1a4f5d1eddc37c2e99b98](runs/deployment-047c2ee51394f0d9/01-solve.json.gz) cERC20.mint，cERC20.sol 第 327 行。 |
| 28 | NOVO | 直接 | 字节码命中 | 47 | 实际 NOVO 字节码的 E1 回执把 `transferFrom` 第一个参数绑定到 `_transferStandard` 中 `_rOwned` 的扣减主体，并未依赖额外的 caller allowance。命中源码实现缺陷，代理合约所在另一构建的缺口不影响该实现入口的证据。 [E1 · 4b008057e81f652cea8a0d94](runs/deployment-18f6e499e53aea28/01-solve.json.gz) NOVO.transferFrom，NOVO.sol 第 3708 行。 |
| 30 | NGFSToken | 超出 | 未命中 | 0 | 首次赋权的 `delegateCallReserves` 已形成入口，但无查询。未保护一次性写入 `_uniswapV2Proxy` 的操作，也没有把该字段与后续受保护入口的权限连接起来。 |
| 31 | GFA / Reward | 直接 | 未命中 | 0 | 两个构建中的两份 `Reward.setReward` 均无查询。当前图记录了 `_totalRemainCnt` 增加，未把按外部指定受益人追加的奖励记录投影成需要主代币业务授权的增记。 |
| 32 | GFA / Reward | 超出 | 未命中 | 0 | 两个构建的 `Reward.init` 均无查询。已部署后重新覆盖释放比例与精度的配置写入未进入授权求解。 |
| 33 | GFA / Reward | 部分 | 未命中 | 4 | E1 风险确实落在真实记录的 `remain` 扣减，额度算式中也含外部给定的 `coinPrice`。查询只比较调用者和记录持有人，未检验谁可提供该价格或绕过正常生成间隔，缺少登记的生成授权关系。 |
| 34 | GFA / Reward | 直接 | 未命中 | 0 | 两个构建记录了把 `waitRelease[sender]` 设为零的状态写入，却均未生成账户权益扣减查询。未比较外部调用者、所清除的待付额度主体以及正常配套付款。 |
| 35 | BGeoToken · BEGO | 直接 | 未命中 | 1 | E3 报告了指定接收者的余额增记。公式保留签名数组等长条件，却把签名者判定抽象成不与数组元素数量建立关系的选择值，未证明没有签名者仍能到达增发。 |
| 37 | SimplePriceOracle · Rikkei | 超出 | 未命中 | 0 | `setOracleData` 入口无查询。未将任意调用者的价格源配置写入与估值路径查询同一 `rToken` 对应实例连接起来。 |
| 38 | ROIToken | 超出 | 未命中 | 0 | 实际 ROIToken 利用继承暴露 `Ownable.transferOwnership`，编译与入口抽取成功，但没有生成对 `_owner` 改写权限的查询。 |
| 39 | HPAY · MintableAutoCompundRelockBonus | 部分 | 未命中 | 5 | `setToken` 无查询，`withdraw` 的风险针对自动复投、账本增记或支付当前质押资产。未比较历史入金资产与提款时的另一资产，也未连接可改写的配置和持续存在的用户余额。 |
| 41 | SafeMoon | 直接 | 字节码命中 | 40 | `burn` 的 E1 回执将外部给定的 `from` 绑定到 `_tOwned` 实际扣减位置，扣减结果用于桥接销毁。该路径不执行 `transferFrom` 的额度检查。 [E1 · 451b8efbff8ca16d78baf664](runs/deployment-5edfef1e4e56b21b/01-solve.json.gz) Safemoon.burn，Safemoon.sol 第 1581 行。 |
| 43 | SafeMoon | 直接 | 未命中 | 74 | 图中可见转账路径向实际调用合约请求 `factory()` 并写 `_accountsTier`，但两种转账的求解没有资格认证查询。费用或常规余额警报没有把自报的 Router 身份与当次收费优惠建立授权绑定。 |
| 44 | P404Token · MetaDragon | 直接 | 未命中 | 4 | 两个构建均在继承的 `transfer` 上报告普通 ERC-20 余额更新。图另有底层 NFT `burn` 调用，但风险回执未沿转换分支证明原 NFT 的授权缺口以及随后包装币增记。 |
| 45 | DODO VendingMachine | 部分 | 未命中 | 4 | 两个构建的 `init` 入口无查询，`flashLoan` 风险仅指向向借款人转出的两种资产。回执未连接回调中重设资产的权限与回调后以另一代币余额验偿的行为。 |
| 46 | LEVUSDC / LevErc20 | 直接 | 字节码命中 | 1 | 重跑后公开 `approveToken` 仍报 C2 风险，将外部指定的 `spender` 和 `token` 连到 LevErc20 执行身份实际发出的 `safeApprove`。其他兑换入口的读值身份更加精细，授权对象仍来自 Registry 配置。 [C2 · e91a7ff08b8dbaa781d81989](runs/deployment-d3f2675274e39e96/01-solve.json.gz) LevErc20.approveToken，contracts/vendor/interfaces/Address.sol 第 135 行。 |
| 48 | MorphToken | 超出 | 未命中 | 0 | 实际 `MorphToken` 继承到普通的 `Owned.owned`，该入口编译并进入求解，但没有关于已部署 owner 被覆写的授权查询。 |
| 49 | XBridge | 超出 | 未命中 | 2 | `listToken` 的图包含按链对写登记人和按 token 写 `_tokenOwner`，但此入口无查询。`withdrawTokens` 仅报桥内资产可付给指定接收方，未连接先前范围错配的角色写入。 |
| 52 | Loopring / ProtocolFeeVault | 直接 | 未命中 | 0 | 金库公开 sellTokenForLRC 已编译，但没有生成以金库已有手续费资产发起出售的授权义务。独立 Seller 的额度风险不涉及谁能触发金库处置。 |
| 53 | The Sandbox / Land | 直接 | 字节码命中 | 2 | 公开 Land._burn 的实际扣账对象是 from。成功约束仅比较两个 caller 可选的地址，求解仍允许 caller 不等于 from。回执锚在销毁同一 NFT 的持有计数扣减；经 burnFrom 到达的另一报警不计。 [E1 · a8feffb3485683cb64ff0c57](runs/deployment-8916fc0604cb518c/01-solve.json.gz) Land._burn，src/Land/erc721/ERC721BaseToken.sol 第 358 行。 |
| 54 | BOMBBA | 超出 | 未命中 | 1 | E3 确实命中 quaker 写入指定钱包的初始余额。该 GT 要求辨别部署后重复设置 owner、发行钱包和初值的配置写权。该条公式只检查一次余额增记，对首次合法初始化也能成立，未检验所有权写入或能否再次执行。 |
| 55 | BancorNetwork | 直接 | 字节码命中 | 1 | 公开继承入口的 assembly 调用被解码为以 BancorNetwork 作 spender 的 ERC20 代扣，实际付款人和收款人均来自入口参数。可满足的缺口是外层 caller 可独立于付款人，正常换币的 msg.sender 分支不计。 [E2 · 446a565e2099f351fdbe69ab](runs/deployment-2b23f261144abc57/01-solve.json.gz) BancorNetwork.safeTransferFrom，BancorNetwork.sol 第 563 行。 |
| 56 | Pickle Finance / ControllerV4 | 直接 | 字节码命中 | 5 | 非零额度授予外部选定且未校验登记关系的 _toJar，额度是该 Jar 自报 token 的 Controller 余额，接着执行目标 Jar deposit。该风险覆盖登记的实际托管授权；零额度清理和普通 Jar 份额回传不计，converter 的内层策略调用也未获求解。 [C2 · 597f0320390a1119dfae49c6](runs/deployment-76df5b78a6d0dff9/01-solve.json.gz) ControllerV4.swapExactJarForJar，src/lib/erc20.sol 第 209 行。 |
| 57 | AnyswapV4Router | 部分 | 未命中 | 3 | 三个 WithPermit 入口均报任意 from。义务只检查 caller 能否不同于 from，未观察 permit 不生效而底层 fallback 返回成功，也未区分随后的扣款来自旧额度或有效的本次许可。 |
| AC-PERMIT-ORDER-01 | AnyswapV4Router | 直接 | 字节码命中 | 1 | 义务标出从 from 扣款、实际代扣对象为提交者指定的 path[0]，同一路径的 permit 只把 Router 设为 spender。结算指令指定的 path[0] 没有取得付款人授权。 [E2 · 09a871f8d377cd63406e5a19](runs/deployment-b80a452a3fa7899e/01-solve.json.gz) AnyswapV4Router.anySwapOutExactTokensForNativeUnderlyingWithPermit，AnyswapV4Router.sol 第 138 行。 |
| 58 | BTC2X / B2X | 超出 | 未命中 | 0 | B2X.owned 已展开继承且编译成功，但 owner = msg.sender 的角色覆盖未成为风险义务。 |
| 61 | Cryptbond | 超出 | 未命中 | 2 | ToOwner 和 Mining24 的 E3 只对 caller 余额初始化发警报，没有判断两条入口可改写 onlyOwner 读取的管理员。记录的初始余额动作不能代替管理权覆盖的授权错误。 |
| 62 | BAFCToken | 超出 | 未命中 | 1 | UBSexToken 已作为部署后可调用入口提取。E3 投影把余额归于状态中的 owner，并用 totalSupply 状态值记账，没有把它们绑定到该次入口的 owner = caller 和发行重设；角色写入也没有相应风险义务。 |
| 63 | RobotBTC | 超出 | 未命中 | 0 | RobotBTC.owned 已编译并继承展开，但没有建立公开 owner 改写的授权义务。其他入口的铸造或冻结不是相同操作。 |
| 64 | ERCDDAToken / DDQ | 超出 | 未命中 | 0 | ERCDDAToken.owned 有字节码和入口，公开 owner 覆写没有独立义务。构造期初始化和已有 owner 的敏感操作无法替代。 |
| 65 | EAI_TokenERC | 超出 | 未命中 | 1 | E3 确实命中 EAI_TokenERC20 将供应初值记入 caller 余额。登记根因是本应只在构造时生效的初始化可以再次改写全局发行配置。该公式只评价本笔增记，未检验构造边界、全局配置写权限或可重复性。 |
| 66 | AstridProtocol | 直接 | 字节码命中 | 4 | C2 义务跟踪 caller 提供的凭证实例返回 stakedTokenAddress，并将实际通过的门槛落实为其自报底层所在记录的白名单。实际使用同一凭证办提款请求，没有绑定该记录登记的 restakedTokenAddress。 [C2 · 0395145dfe6e6183a682cc03](runs/deployment-a4b492e55053dd22/01-solve.json.gz) AstridProtocol.withdraw，AstridProtocol.sol 第 339 行。 |
| 68 | TIME / TokenERC20 | 部分 | 未命中 | 8 | Forwarder 只报原始分派，multicall 只报已量化的自委托数据，burn 的写入也未连接该调用帧。没有一项义务把已验签的 req.from、内层 calldata 尾部的有效调用人和实际余额扣减串起来。 |
| AC-FORWARD-VALUE-01 | TIME / TokenERC20 | 部分 | 未命中 | 6 | E2 确认 Forwarder 以自身身份发送已签名的 req.value，实际只用外层提交者是否等于 Forwarder 判断授权。三个配置均未比较 req.value 与本笔 msg.value 或表达留存 ETH 被补用。 |
| 69 | Visor / RewardsHypervisor | 直接 | 字节码命中 | 2 | mint 义务的成功路径包含 A1 自报 owner 等于 caller 的合约分支。该分支从 caller 所选 A1 发出 delegatedTransferERC20 后即可为 A2 铸份额，未要求可信 Visor 或确认 VISR 实际入账。EOA 分支的代扣报警不计。 [E3 · 57d8beea47b51375897e6498](runs/deployment-66a2241e895593af/01-solve.json.gz) RewardsHypervisor.deposit，contracts/RewardsHypervisor.sol 第 64 行。 |
| 70 | Aurora IDXM | 超出 | 未命中 | 0 | IDXM 的继承 setter 已展开为实际生产入口，但没有识别可被任意 caller 覆写的 owner 授权决策。现任 owner 调用敏感配置不计。 |
| 71 | Aurora DAO / AURA | 超出 | 未命中 | 0 | AURA.setOwner 已展开且编译，未产生角色写权限义务。后续导入余额和锁定窗口不等于对 setter 的授权判断。 |
| 72 | TempleDAO / StaxLPStaking | 直接 | 字节码命中 | 5 | 实际 _balances 增记由 migrateStake 以本次参数为数量、caller 为受益人。图中的前置调用指向 caller 所选 oldStaking，成功路径没有可信旧实例或实际 LP 入账的要求，风险锚在实质仓位增记而非奖励刷新。 [E3 · fb0efa46597bf680074c6d62](runs/deployment-d13bd8f265f0de00/01-solve.json.gz) StaxLPStaking.migrateStake，contracts/StaxLPStaking.sol 第 131 行。 |
| 73 | AIRDROPX BORN / XBORNID | 超出 | 未命中 | 1 | XBornID 的 E3 只对 balances[owner] 投影发警报，owner 仍是状态引用；未把它绑定到该入口赋值的 caller，也未评估覆写管理员的授权。 |
| 74 | FLIX / LinearVesting | 超出 | 未命中 | 0 | LinearVesting.init 编译成功，但 token、周期和 owner 的公开重写没有可求解的授权义务。仅有后续提款语义不足以判断 init。 |
| 75 | 88mph / NFT | 超出 | 未命中 | 0 | NFT.init 已定位到实际入口，未生成初始状态或所有权被重设的义务。单独 mint 或 burn 不是该入口的授权错误。 |
| 76 | Reaper Farm / ReaperVaultV2 | 直接 | 未命中 | 6 | 两入口都有真实 _burn 的 _balances[owner] 减量，但求解误标为 E3 增记并恒定拒绝授权，连 owner 为 caller 的 redeemAll 也报风险。没有检验 caller 是否得到被扣份额持有人的许可，资产支付义务也只检查后续去向。 |
| 77 | Quixotic / ExchangeV4 | 直接 | 字节码命中 | 7 | 实际风险为 ERC20 从独立 buyer 付给 seller。成功条件包含 buyer 给交易所的额度和 seller 签名，而被求解的缺口是 buyer 可不同于外部填单者。原生备付和 NFT 交割报警不计。 [E2 · 03a9ce78167efc1650abce63](runs/deployment-df5a4f4e082c0818/01-solve.json.gz) ExchangeV4.fillSellOrder，ExchangeV4.sol 第 1128 行。 |
| 78 | Phoenix Finance / leveragedPool | 直接 | 字节码命中 | 1 | 公开 delegateCallSwap 的 C1 直接量化 caller 提供的实际 data，目标是固定 phxSwapLib，源码为在 Pool 上下文运行的 delegatecall，路径未要求从受控交换流程发起。 [C1 · cac190119572bca17de339ea](runs/deployment-18c26b9dd85c0d41/01-solve.json.gz) leveragedPool.delegateCallSwap，leveragedPool.sol 第 1216 行。 |
| 79 | Decent Bridge | 超出 | 未命中 | 0 | DcntEth.setRouter 入口编译成功，未生成 router 信任根改写的义务。mint 和 burn 按当前 router 做检查，不能代替 setter 根因。 |
| 80 | Decent Bridge | 部分 | 未命中 | 0 | 公开 bridgeWithPayload 的唯一义务只检查从 caller 自己转入 WETH，因此未报风险。没有建模同一跨链操作绕过配置了 feeCollector 的 UTB 路径或省略收费凭据。 |
| 81 | Decent · UTB | 直接 | 未命中 | 1 | 本入口唯一风险是 performSwap 按已配置的 swapperId 增设 ERC20 额度，正常 swapAndExecute 也报这种额度。回调来源与 executor 的目标、payload、paymentOperator 没有形成对应授权义务。 |
| 82 | Ethena | 部分 | 未命中 | 8 | 实际赎回 burn 被当作 E3 写入，另有任意收款地址的金库付款报警；均未对允许的代理额度与实际 owner 的 FULL_RESTRICTED_STAKER_ROLE 共同求解。继承包装器与 cooldown 路径没有补足该关系。 |
| 83 | Gondi | 直接 | 未命中 | 0 | 公开 distribute 已编译，实际结果没有对 LoanManager.loanLiquidation 通知的身份、贷款记录或本金 token 建立义务。邻近拍卖结算的资产划转是不同效果。 |
| 84 | Gondi | 超出 | 未命中 | 0 | 仅有类型证据的 Pool.validateOffer 已提取，未生成清算 caller 处于获准集合却不属于贷款角色时可更新 outstanding 的义务。正常 emitLoan 的资产转移报警不计。 |
| 85 | Gondi | 超出 | 未命中 | 0 | 仅有类型证据的 mergeTranches 已提取，却没有贷款记录替换及实际 lender 授权的义务。哈希、编号或未来利息影响不能替代。 |
| 86 | Gro | 直接 | 未命中 | 0 | Controller 入口与下游 PnL 均已编译，未生成未登记 caller 以 vaultIndexes 默认值越过 OR 守卫并提交盈亏的义务。 |
| 89 | INIT Capital | 超出 | 未命中 | 0 | updateOrder 无求解义务。登记问题要求把已通过检查的 caller 仓位与目标 order.initPosId 区分，再判断对后者字段的修改权；正常订单结算不计。 |
| 90 | JPEG’d | 部分 | 未命中 | 0 | 唯一历史配置因缺少 OpenZeppelin 和项目接口依赖，目标 yVault 源码没有生成类型化 AST，部署期代码长度检查也没有入口回执。 |
| 93 | Lens | 超出 | 未命中 | 1 | FollowNFT.burn 只报普通 NFT 余额扣减，removeFollower 没有义务；两者都未提取暂停条件下对关注关系的实际删除。LensHub 和其他 NFT 的 burn 报警不计。 |
| 94 | Lens | 超出 | 未命中 | 0 | LensHandles.approve 已编译，但没有生成批准写入和实际 token owner 的 Guardian 保护关系；相邻 setApprovalForAll 无对应义务。 |
| 95 | LiquidXv2Zap | 直接 | 字节码命中 | 9 | ERC20 分支以独立的 account 为付款人、Zap 为代扣执行者，求解检查到付款人未授权外层 caller。该资金在同路径进入 caller 选定的兑换或加池，LP 和退款仍给 account，其他退款及通用余额风险不计。 [E2 · 796e726a88614efcb60f6643](runs/deployment-41bcf654d646c940/01-solve.json.gz) LiquidXv2Zap.deposit，contracts/LiquidXv2Zap.sol 第 191 行。 |
| 96 | Lybra | 超出 | 未命中 | 2 | 两条抵押率 setter 的 E3 指向真实治理写入，但 通用增记查询既未测 GovernanceTimelock 的 bool 为 false，亦未评价被忽略的拒绝结果。因此无法确认登记的角色修饰器缺陷。 |
| 97 | Maia DAO · 2023-05 | 部分 | 未命中 | 2 | 两条 manage 风险只验证登记策略及储备条件下的 Port 到 caller 转账，并把 caller 等于 Port 当授权。未关联 isStrategyToken 的当前停用状态与旧 isPortStrategy 许可，启用策略的正常提款也会触发同一义务。 |
| 98 | Maia DAO · 2023-05 | 直接 | 未命中 | 0 | 分支 callOut 有类型证据，根端 anyExecute 有字节码，两端均没有对应风险义务。缺少对普通消息如何送到非根链 hToken 登记分支、并形成外部可选 localAddress 的连续证据。 |
| 99 | Maia DAO · 2023-05 | 直接 | 未命中 | 2 | E3 只用外层 pool.deposit(amount, caller)。图中候选 Pool 的 Router 付款及内部铸造均依赖未验证的实施实例，被排除出实际义务；单独 Pool.deposit 或对池常规授权的报警没有检验已暂存资产由 Router 支出的缺口。 |
| 101 | Maia DAO · 2023-09 | 直接 | 仅类型命中 | 2 | payableCall 的 C1 同时变动同一批次项中的目标与 calldata，成功路径只检查目标代码和币值总和，未绑定账户用户或获批 Router。该宿主只产出了类型化 AST。 [C1 · 749b88c4b1f578e6805838ed](runs/formal-c4-maia-2023-09/01-solve.json.gz) VirtualAccount.payableCall，src/VirtualAccount.sol 第 101 行。 |
| 102 | Maia DAO · 2023-09 | 部分 | 未命中 | 0 | 根链两个消息接收入口和 RootPort.fetchVirtualAccount 均已进入分析，但没有生成来源链、账户查找键及随后 Router 授权之间的义务。 |
| 105 | Maple Fixed-Term Loan | 直接 | 未命中 | 0 | 回执仅检查 makePayment 可选分支中从外层调用者收款的 transferFrom，未生成无本笔出资时 _drawableFunds 转为贷款人可领取额的义务。 |
| M-02 | Maple Fixed-Term Loan | 直接 | 字节码命中 | 2 | 首笔放款对费用付款的 E2 同时保留调用者指定的 lender_，以及由它报告的费用接收地址和费率。该路径无授权约束 lender_ 选择本笔费用去向。 [E2 · 0254c72fe2c05b8407ae578a](runs/formal-c4-maple/01-solve.json.gz) MapleLoan.fundLoan，modules/erc20-helper/src/ERC20Helper.sol 第 39 行。 |
| 106 | MIMO | 超出 | 未命中 | 0 | 两类 setter 及继承它们的执行宿主均已枚举，无未创建 vaultId 与零代理相等放行、继而写入该 vault 配置的义务。 |
| 107 | MIMO | 部分 | 未命中 | 1 | 虽输出目标和整段数据可变的 C1 风险，授权式却把权限映射检查的否定谓词当作授权，selector 也未绑定到实际传入的字节范围。回执无法区分正常 envoy 调用和登记的选择器错配。 |
| 110 | Munchables | 部分 | 未命中 | 0 | 回执只证明代存资金来自调用者，未评价成功代存是否重写目标受益人既有仓位的 unlockTime。 |
| 111 | NewIntelTechMedia | 超出 | 未命中 | 1 | NETM 的风险指向 balances[owner] 的增记，未评价公开普通函数把外层调用者写为全局 owner。 |
| 112 | NFTX | 超出 | 未命中 | 0 | assignFees 入图后无义务检查费率为零时谁能覆盖五项工厂配置。 |
| 114 | Olas | 部分 | 未命中 | 0 | 回调仅产生关于质押目标授权为 spender 的 C2 义务，未检查 _receiveMessage 收到的 L1 来源与真实消息来源之间的绑定。 |
| 115 | PoolTogether Draw Auction | 直接 | 未命中 | 0 | rngComplete 已生成入口图，但没有把传入的开奖或奖励字段、登记的 RNG 中继和 PrizePool 的受托结算串成义务。 |
| 117 | PoolTogether Prize Pool | 超出 | 未命中 | 0 | setDrawManager 已生成入口图，未产生对初始空 drawManager 可由普通调用者永久选定的义务。 |
| 118 | RabbitHole | 直接 | 字节码命中 | 4 | Receipt 与 Tickets 的铸造义务直接以参数 to_ 为入账对象，成功路径没有 minter 身份约束。单铸与批量两类入口均有实际风险答复。 [E3 · 29170ce1aa01177d168c512e](runs/formal-c4-rabbithole/01-solve.json.gz) RabbitHoleReceipt.mint，node_modules/@openzeppelin/contracts-upgradeable/token/ERC721/ERC721Upgradeable.sol 第 305 行。 |
| 120 | Revert Lend | 直接 | 字节码命中 | 26 | 公开 execute 的实际风险路径将指定 tokenId 的 collect 结果追到 _returnLeftoverTokens 向 instructions.recipient 的出款，缺少外层请求人与该仓位持有人的绑定。采用公开入口自身的路径。 [E2 · 4f7fd6a1f311c5bbf92b6ec5](runs/formal-c4-revert-lend/01-solve.json.gz) V3Utils.execute，lib/openzeppelin-contracts/contracts/utils/Address.sol 第 135 行。 |
| 121 | Rubicon | 超出 | 未命中 | 0 | 四参数 offer 和 insert 未产生建立未撮合订单再发布到排序簿的义务。相关重载的回执只核对调用者自有的托管资产。 |
| 123 | Spartan | 直接 | 未命中 | 0 | 已枚举 Dao.claimAllForMember，但没有下沉到该指令通过 BondVault 扣减指定成员已解锁 bonded LP 的义务。 |
| 124 | Spartan | 部分 | 未命中 | 2 | 同入口的风险是按 synth 向 isStakedSynth 写入 true。代存入账另有无风险回执，均未检查他人成员及 Synth 两级时钟对既有份额的重锁。 |
| AC-DAO-LP-REWARD-RESET-01 | Spartan | 部分 | 未命中 | 0 | 回执只检查代存 LP 从 msg.sender 转出，没有把 harvest 的 caller 与外层重置 mapMember_lastTime 的 member 作比较，未涉及已有计息期间的未结算权益。 |
| 125 | Stader | 超出 | 未命中 | 0 | 共享 VaultProxy.initialise 已生成入口图，未检查普通人能否把配置写入共享实现本体，也未将其与后续 fallback 关联。 |
| 126 | Superposition | 部分 | 未命中 | 0 | 四个转移重载均已枚举，未产生单 token 批准记录跨真实的仓位所有权变更仍被后续授权使用的义务。 |
| 127 | Tapioca twTAP | 部分 | 未命中 | 0 | 登记的治理 TwTAP 文件在该编译配置中未得到类型化 AST，求解产物中没有 participate，也没有可替代的跨链信用路径。 |
| 133 | Vader | 直接 | 未命中 | 1 | 唯一 E1 风险定位到真实扣账，但把第一个地址键 token 当成被扣主体，公式只比较外层调用者和 token。根因需要核对第二个键 member 的授权。 |
| 142 | Vader | 直接 | 字节码命中 | 3 | USDV 的 E1 将真正被减记的 _balances 主体绑定到 tx.origin，实际可行风险为外层直接调用者不同且无该扣款授权。源码同路径将余额移给输入接收人。 [E1 · 113aac9d26de61f1d9eadc1b](runs/formal-c4-vader-2021-04-production-v2/01-solve.json.gz) USDV.transferTo，vader-protocol/contracts/USDV.sol 第 105 行。 |
| 143 | Vader | 直接 | 字节码命中 | 4 | VADER 的 E1 区分使用 tx.origin 的本金扣账与使用 msg.sender 的手续费燃烧。前者按实际本金持有人与外层发起者求解并返回风险。 [E1 · 4b5a5afe0267fe63473fb190](runs/formal-c4-vader-2021-04-production-v2/01-solve.json.gz) Vader.transferTo，vader-protocol/contracts/Vader.sol 第 125 行。 |
| H-19 | Vader | 部分 | 未命中 | 2 | 风险分别针对调用 synth.TOKEN 的对端和会员存款账本增记。后者的受益人就是外层调用者，公式没有该成员与所选合规 synth 的持仓资格或计息时间槽。 |
| AC-BURNSYNTH-OUTPUT-ASSET-01 | Vader | 直接 | 未命中 | 5 | E2 识别实际代币为 base 参数且金额来自池储备，但授权式只问调用者是否等于池合约。没有评价实际付款资产是否超出 Synth 的基础资产兑付权限，合法基础资产出款也会触发相同报警。 |
| AC-REDEEM-COOLDOWN-01 | Vader | 部分 | 未命中 | 4 | 两个直接入口的风险都针对铸造受益人。实际成熟度以单个外部谓词表示，未关联包装入口写入 lastBlock 与前后两次赎回的冷却约束。 |
| M-17 | Vader | 直接 | 字节码命中 | 4 | 两条实际 E3 路径用 Vader 合约的 USDV 总余额计算赎回铸造量，没有本笔转入作为资金来源，铸造却发给参数 member 或公开包装入口的调用者。 [E3 · 211440335065929b7c92f7cd](runs/formal-c4-vader-2021-04-production-v2/01-solve.json.gz) Vader.redeemToMember，vader-protocol/contracts/Vader.sol 第 142 行。 |
| AC-LP-COLLATERAL-CONSENT-01 | Vader | 直接 | 未命中 | 18 | Router 入口的报警覆盖其他资金拉取、债务写入和计息扣账。未下沉到 LP 分支在 Pools.lockUnits 中对未经授权的 member 份额的实际扣减。 |
| 166 | Vader V2 | 直接 | 字节码命中 | 5 | 两个入口均识别池以自身身份代扣参数 from，而外层调用者可以与 from 不同。对应铸造义务将本次购买权益发给独立参数 to。 [E2 · 9067ff261bea65796a4d8bc3](runs/formal-c4-vader-2021-11/01-solve.json.gz) VaderPoolV2.mintSynth，@openzeppelin/contracts/utils/Address.sol 第 131 行。 |
| 167 | Vader V2 | 直接 | 字节码命中 | 2 | BasePoolV2 及其生产执行宿主 VaderPoolV2 的 E2 均明确将资产余额减去同一资产储备后的差额发送给外层调用者，且找不到处置授权。 [E2 · 7029d1d727c75cff4c269146](runs/formal-c4-vader-2021-11/01-solve.json.gz) VaderPoolV2.rescue，@openzeppelin/contracts/utils/Address.sol 第 131 行。 |
| 168 | PoolTogether Vault | 直接 | 字节码命中 | 1 | 风险式以 _recipient 等于配置的 _yieldFeeRecipient 作为合法条件。路径读取并扣减 _yieldFeeTotalSupply，出资来源及铸造对象与登记的手续费归属缺口一致。 [E3 · 865e2220907ceec50403cd91](runs/formal-c4-pooltogether-july/01-solve.json.gz) Vault.mintYieldFee，vault/src/Vault.sol 第 1123 行。 |
| 169 | WalletLibrary | 超出 | 未命中 | 0 | WalletLibrary.sol 的旧版编译只保留 legacy 产物，未得到类型化入口，因而没有本体上的初始化义务。 |
| 171 | yAxis | 超出 | 未命中 | 0 | addStrategy 与 removeStrategy 都生成入口图，未检查具有 strategist 身份的调用者对治理不再许可的 vault 修改策略配置。 |
| 173 | Yield | 直接 | 未命中 | 1 | batch 的风险明确属于 EXIT_ETHER 分支，另一个回执是 TRANSFER_TO_POOL 的本人代扣。全场景未找到 ROUTE 发送任意 calldata 至登记 Pool 并消费其 LP allowance 的风险义务。 |
| AC-EOA-DEPOSIT-CONSENT-01 | Visor / RewardsHypervisor | 直接 | 字节码命中 | 2 | E2 选择普通账户分支，识别未绑定到外层提交者的 VISR 付款人 from。该路径中的 E3 铸造按独立输入 to 记入可赎回份额。 [E2 · 59fe274579a836445b9b53c2](runs/deployment-66a2241e895593af/01-solve.json.gz) RewardsHypervisor.deposit，@openzeppelin/contracts/utils/Address.sol 第 119 行。 |
| AC-DUTCH-AUCTION-BUYER-CONSENT-01 | Quixotic / ExchangeV4 | 直接 | 字节码命中 | 7 | ERC20 结算义务将指定 buyer 作为真实付款人，将同一卖方签名订单的支付代币和卖方地址落到实际转账。卖方签名通过后仍缺少付款买方对该成交的授权。 [E2 · 25b5e680e0ffd36052ff0e23](runs/deployment-df5a4f4e082c0818/01-solve.json.gz) ExchangeV4.fillDutchAuctionOrder，ExchangeV4.sol 第 1128 行。 |
| V-1 | AzukiDAO / Bean | 部分 | 未命中 | 2 | 同入口风险只表示库存向外层 caller 转账或更新余额。成功路径有签名和有效期约束，授权式未比较已领取历史或一次性权益是否仍有效。 |
