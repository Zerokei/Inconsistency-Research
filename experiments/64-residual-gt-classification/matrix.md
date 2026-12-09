# 60 个机制的逐案分类

每项以实验 62 的机制序号标识。点击 GT 可打开实验 63 的对应行及各处源码。括号中为 finding 序号；重复投影另列。主类用于互斥计数，交叉线索只作检索。

## 已有鉴权的判断或执行出错（11 个机制）

| 项目及登记 GT | 子类 | 实际效果与预期授权 | 实验 63 的 R2 裁决及原因 | 交叉线索 |
|---|---|---|---|---|
| Axelar<br>[axelar-m6/M-06 (1)](../63-authorization-rule-union-audit/matrix.md#L7) | 身份或证明的判定条件过宽 | 使未被当前 owner 登记的同址远端服务通过 validateSender() 来源鉴权<br>预期：来源链与 remoteAddressHashes[sourceChain] 中登记的来源地址相匹配 | R2 不适用。来源接受分支跳过既有白名单，白名单保持原值。 | 来源与身份绑定 |
| Curves<br>[curves-h5/H-05 (10)](../63-authorization-rule-union-audit/matrix.md#L16) | 身份比较结果未阻断操作 | 调用 transferOwnership()/setManager() 等实际管理入口并通过失效的 modifier<br>预期：onlyOwner／onlyManager 应把身份不匹配落实为拒绝执行 | R2 不适用。onlyOwner/onlyManager 忽略比较结果。改变被比较的值也不能令无效检查生效。 | 来源与身份绑定 |
| BGeoToken · BEGO<br>[dc-bsc-0xc342774492b54ce5f8ac662113ed702fc1b34972-01-report/V-1 (35)](../63-authorization-rule-union-audit/matrix.md#L41) | 身份或证明的判定条件过宽 | 零个批准签名也通过 isSigned() 并向指定账户增发<br>预期：mint 请求必须取得认可签名者的有效且非空批准 | R2 不适用。多签判定接受空证明，签名者集合未被写入。 | — |
| TIME / TokenERC20<br>[dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/V-1 (68)](../63-authorization-rule-union-audit/matrix.md#L74) | 执行上下文中的主体或指令解释错误 | 让 _msgSender() 读取内层伪造的池地址，使 burn() 以该池身份执行<br>预期：可信 Forwarder 的原始 signer 后缀必须在 multicall 子调用中保持绑定 | R2 不适用。有效主体在当前调用上下文被错误还原。 | 来源与身份绑定 |
| Gro<br>[gro-h3/H-03 (86)](../63-authorization-rule-union-audit/matrix.md#L92) | 身份或证明的判定条件过宽 | 伪造策略盈亏进入 Curve/PnL 分支并影响记账，条件满足时诱发配置奖励铸造<br>预期：vaultIndexes 应证明 caller 是已登记 VaultAdaptor，而非采用默认零索引的地址 | R2 不适用。来源判断使用错误的逻辑连接；来源配置不变。 | — |
| Holograph<br>[holograph-m1/M-01 (87)](../63-authorization-rule-union-audit/matrix.md#L93) | 执行上下文中的主体或指令解释错误 | 把 calldata 尾部伪装为 source owner，使自定义 hook 的 onlyOwner 被错误满足<br>预期：Holographer 应按约定追加真实 caller，onlyOwner 不应从用户可控 data 推导身份 | R2 不适用。有效 sender 在 hook 链中解释错误。 | 来源与身份绑定 |
| JPEG’d<br>[jpegd-m9/M-09 (90)](../63-authorization-rule-union-audit/matrix.md#L96) | 身份或证明的判定条件过宽 | 绕过合约准入限制，以真实资产完成受限存款并取得自己的份额<br>预期：合约参与者须经 whitelist，构造期 extcodesize 为零不能替代该资格 | R2 不适用。资格检查取决于构造期代码长度，无权限配置写入。 | 配置建立与生命周期 |
| Lybra<br>[lybra-h3/H3 (96)](../63-authorization-rule-union-audit/matrix.md#L102) | 身份比较结果未阻断操作 | 查询返回 false 仍进入受保护函数，修改 setProtocolRewardsPool 等配置<br>预期：onlyRole/checkRole 应将角色查询的 false 结果落实为拒绝执行 | R2 消费关系待证。setMintVault 等错误放行可写资格表；登记源码已示写入，缺对应 mint 操作按该表有效认证主体的实现。setProtocolRewardsPool 的收款用途单独不足。 | — |
| MIMO<br>[mimo-h2/H-02 (106)](../63-authorization-rule-union-audit/matrix.md#L112) | 身份或证明的判定条件过宽 | 利用默认零地址相等预写未来金库的自动化或管理参数<br>预期：vaultOwner 与 caller/proxy 的身份比较须先确认金库与代理记录真实存在 | R2 消费关系待证。未创建 vaultId 可先写 _managedVaults[vaultId].manager；登记代码有 setter/getter 和白名单，缺用该实例字段认证具体管理操作的消费实现。 | — |
| MIMO<br>[mimo-h4/H-04 (107)](../63-authorization-rule-union-audit/matrix.md#L113) | 执行上下文中的主体或指令解释错误 | 用尾随授权 selector 通过检查，却以空 data 执行目标 receive/fallback<br>预期：鉴权使用的 selector 必须属于实际 delegatecall 的有效 data，而非声明长度之外的尾随字节 | R2 不适用。selector 检查与实际执行不一致，既有 permission 未被改写。 | 调用或编排边界 |
| RabbitHole<br>[rabbithole-h1/H-01 (118)](../63-authorization-rule-union-audit/matrix.md#L124) | 身份比较结果未阻断操作 | 经 mint/mintBatch 为任意接收者新增凭证或票据；奖励后果还依赖下游校验<br>预期：调用者必须为被指定的 minter；仅比较身份不足以许可 mint | R2 不适用。mint 的 minter 判断未有效阻止继续执行；minterAddress 无需被改写。 | — |

## 业务配置被无权主体决定（14 个机制）

| 项目及登记 GT | 子类 | 实际效果与预期授权 | 实验 63 的 R2 裁决及原因 | 交叉线索 |
|---|---|---|---|---|
| Basin<br>[basin-h1/H-01 (3)](../63-authorization-rule-union-audit/matrix.md#L9) | 改写实现地址 | 通过 upgradeTo()/upgradeToAndCall() 更换代理实现<br>预期：调用者应获得升级授权，另须满足 Aquifer 登记、代理上下文及实现兼容性条件 | R2 不适用。实现地址选择执行代码。该 GT 的升级操作自身未鉴权，没有给出被写后参与主体鉴别的配置。 | — |
| Behodler<br>[behodler-m13/M-13 (5)](../63-authorization-rule-union-audit/matrix.md#L11) | 改写待表决的提案内容 | 重写 user、asset、amount、flashGoverner、targetContract 等待提交参数<br>预期：提案参数写入应绑定有权准备该提案的主体；notCurrent 仅限制可修改阶段 | R2 不适用。写入提案的操作参数，待执行提案及其效果改变，审批主体资格不变。 | — |
| Curves<br>[curves-h4/H-04 (9)](../63-authorization-rule-union-audit/matrix.md#L15) | 改变费率、价格或记账依据 | 将 curves 改为恶意兼容接口合约，使后续分配读取伪持仓与供应量<br>预期：配置 curves 应取得协议管理授权 | R2 不适用。curves 提供持仓与供应量，决定 claimable 的金额。零金额不能领取，但没有独立的主体授权条件。 | 经济输入与计量 |
| AISPACE<br>[dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/V-1 (20)](../63-authorization-rule-union-audit/matrix.md#L26) | 改变费率、价格或记账依据 | 把自己或其他地址写入 Pairs，从而改变后续市场和待铸／待烧记账分支<br>预期：交易对标记应受管理配置授权，并匹配协议认可的交易对语义 | R2 不适用。Pairs[from/to] 选择交易记账分支，影响税费和数量，未认证有权调用的主体。 | 经济输入与计量 |
| AurumNodePool<br>[dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/V-1 (21)](../63-authorization-rule-union-audit/matrix.md#L27) | 改变费率、价格或记账依据 | 覆盖建节点价格和每日奖励速率，影响全体后续节点操作<br>预期：管理参数修改应具有与相邻 onlyOwner setter 一致的管理授权 | R2 不适用。节点价格与奖励速率用于计算。 | 经济输入与计量 |
| GFA / Reward<br>[dc-bsc-0xbcbcb0e7e28414e084c4a40c1ccc30b75629a7de-01-report/AC-CONFIG-REWARD-01 (32)](../63-authorization-rule-union-audit/matrix.md#L38) | 改变费率、价格或记账依据 | 覆盖 _mineDaliyRatio 等参数，可令正常记录后续新增 release 为零<br>预期：构造流程完成后再次改写全局奖励参数应取得管理授权 | R2 不适用。可重复设置的是释放比例和精度，控制奖励数量。 | 经济输入与计量、配置建立与生命周期 |
| SimplePriceOracle · Rikkei<br>[dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/V-1 (37)](../63-authorization-rule-union-audit/matrix.md#L43) | 改变费率、价格或记账依据 | 把抵押资产的报价合约替换为自控来源并影响后续估值<br>预期：资产 rToken 对应 oracle 应由可信管理配置流程指定 | R2 不适用。价格源参与借贷估值，GT 未显示它负责认证执行主体。 | 经济输入与计量 |
| HPAY · MintableAutoCompundRelockBonus<br>[dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/V-1 (39)](../63-authorization-rule-union-audit/matrix.md#L45) | 切换资产或偿还核算基准 | 切换资产地址，使同一未隔离 _balances 可按另一代币兑付<br>预期：切换质押与奖励资产应有管理授权并与既有账户账目保持受控关联 | R2 不适用。stakingToken/rewardsToken 选择计价和兑付资产。 | — |
| DODO VendingMachine<br>[dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/V-1 (45)](../63-authorization-rule-union-audit/matrix.md#L51) | 切换资产或偿还核算基准 | 覆盖资产地址，使闪电贷后续余额／偿还检查读取新配置<br>预期：运行后重设关键配置应具备调用者与生命周期授权 | R2 不适用。修改偿还检查引用的代币，引起余额基准变化。 | 经济输入与计量 |
| EtherCartel<br>[dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/V-1 (59)](../63-authorization-rule-union-audit/matrix.md#L65) | 改写既定收款地址 | 持续覆盖 ceoAddress，使后续买卖手续费流向调用者<br>预期：手续费受益人应由项目指定；此意图依据字段用途及买卖收费路径推断 | R2 不适用。ceoAddress 只指定手续费受益地址，买卖者身份条件不变。 | 受益人或委托范围 |
| Vader<br>[vader-h14/AC-INIT-POOLS-01 (136)](../63-authorization-rule-union-audit/matrix.md#L142)<br>[vader-m1/AC-INIT-POOLS-01 (147)](../63-authorization-rule-union-audit/matrix.md#L153)<br>[vader-m11/AC-INIT-POOLS-01 (158)](../63-authorization-rule-union-audit/matrix.md#L164) | 首次设置业务依赖 | 锁定错误或受控依赖，阻止可信初始化，使后续计算或 Factory 调用可能错误路由<br>预期：实际业务 Pools 的关键地址绑定应由可信配置流程建立；inited 不认证首次调用者 | R2 不适用。Pools 的依赖用于选择资产、合成资产工厂与计算模块，isSynth 在此验证资产；未出现该 GT 所需的执行主体授权判定。 | 配置建立与生命周期 |
| Vader<br>[vader-h14/AC-INIT-UTILS-01 (139)](../63-authorization-rule-union-audit/matrix.md#L145)<br>[vader-m1/AC-INIT-UTILS-01 (150)](../63-authorization-rule-union-audit/matrix.md#L156)<br>[vader-m11/AC-INIT-UTILS-01 (161)](../63-authorization-rule-union-audit/matrix.md#L167) | 首次设置业务依赖 | 锁定受控或错误依赖，改变依赖这些地址的资产判定、池状态读取和相关计算输入<br>预期：被协议采用的计算/资产判定实例应由可信主体建立依赖；inited 不认证首次 caller | R2 不适用。Utils 配置用户可选择的资产类别、价格及池来源，assetChecks 的被检查对象是资产组合。 | 配置建立与生命周期 |
| Vader<br>[vader-h14/AC-INIT-VADER-01 (140)](../63-authorization-rule-union-audit/matrix.md#L146)<br>[vader-m1/AC-INIT-VADER-01 (151)](../63-authorization-rule-union-audit/matrix.md#L157)<br>[vader-m11/AC-INIT-VADER-01 (162)](../63-authorization-rule-union-audit/matrix.md#L168) | 首次设置业务依赖 | 写入其选择的依赖并使 rewardAddress 绑定指定 USDV，消耗合法初始化机会<br>预期：可信方应决定升级兑换、转账计算和发行激励依赖；构造时已有 DAO 不代表 init 获得身份检查 | R2 不适用。Vader.init 写 VETHER/USDV/UTILS 与奖励地址；onlyDAO 所读的 DAO 是构造时确定，未由该 init 改写。 | 配置建立与生命周期 |
| Vader<br>[vader-m11/M-11 (155)](../63-authorization-rule-union-audit/matrix.md#L161) | 改变费率、价格或记账依据 | 未经治理选择追加 anchor，并可重复同一 token 获多数席位、决定中位价<br>预期：isAnchor 仅证明建池标记，不能替代来源清单的管理许可；同一来源不得重复取得独立权重 | R2 不适用。重复登记来源影响中位数的权重，未改变执行者资格。 | 经济输入与计量、来源与身份绑定 |

## 业务输入或消息来源未经认证（5 个机制）

| 项目及登记 GT | 子类 | 实际效果与预期授权 | 实验 63 的 R2 裁决及原因 | 交叉线索 |
|---|---|---|---|---|
| BabySwap · BabySmartRouter<br>[dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report/V-1 (25)](../63-authorization-rule-union-audit/matrix.md#L31) | 本次外部合约或业务事实未核实 | 用虚构储备与不交付预期资产的 swap 使虚假预计成交量进入奖励记账<br>预期：成交量输入应来自可信工厂／交易对并对应真实资产输出，而非任意兼容接口提供的预计数量 | R2 不适用。即时传入的 factory 影响成交量与奖励记账，未写入可信来源授权槽。 | 经济输入与计量、来源与身份绑定 |
| Pickle Finance / ControllerV4<br>[dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/V-1 (56)](../63-authorization-rule-union-audit/matrix.md#L62) | 本次外部合约或业务事实未核实 | 以伪份额和资产语义诱导策略提款，再借 Controller 上下文执行转换与向伪目标 Jar 存入<br>预期：两端 Jar 应与协议登记资产关系绑定；converter 的内部目标和参数应处于换仓委托范围内 | R2 不适用。Jar 及转换目标由当次调用传入，既有 Controller 能力被借用。 | 外部额度或受托身份、来源与身份绑定、受益人或委托范围、调用或编排边界 |
| Decent · UTB<br>[decent-utb-m3/M-03 (81)](../63-authorization-rule-union-audit/matrix.md#L87) | 消息或回调的真实来源未绑定 | 把自选桥后指令送入 _swapAndExecute，跳过预期桥接来源检查<br>预期：桥接回调用途要求认证实际来源；普通入口另有收费与签名准入 | R2 不适用。回调入口没有认证消息来源，可信来源配置未被改写。 | 来源与身份绑定 |
| Gondi<br>[gondi-h3/H-03 (83)](../63-authorization-rule-union-audit/matrix.md#L89) | 本次外部合约或业务事实未核实 | 经 Distributor 向登记 LoanManager 发送伪造的清算通知，可能污染贷款和资产核算<br>预期：principalAddress、tranche 与支付资产应绑定到已验证的清算事件 | R2 不适用。分配入口信任本次调用的贷款与分配输入。 | 经济输入与计量 |
| Olas<br>[olas-h2/H-02 (114)](../63-authorization-rule-union-audit/matrix.md#L120) | 消息或回调的真实来源未绑定 | 通过真实本地 token relayer 回调，令自选奖励数据被当作合法 L1 来源处理<br>预期：验证真实 messageSender，而非把已配置的期望地址原样当作本次来源证据 | R2 不适用。来源参数与真实发送者混用，未改写可信来源变量。 | 来源与身份绑定 |

## 资产处置缺少权利人同意或受益人绑定（7 个机制）

| 项目及登记 GT | 子类 | 实际效果与预期授权 | 实验 63 的 R2 裁决及原因 | 交叉线索 |
|---|---|---|---|---|
| BendDAO<br>[benddao-h7/H-07 (6)](../63-authorization-rule-union-audit/matrix.md#L12) | 实际收款者与权益归属未绑定 | 使用已托管竞拍款结算并把抵押物或池内权益交给自己，必要时补足差额<br>预期：结算所得应绑定既有 lastBidder 权益，不能仅依赖实际外部 caller | R2 不适用。已确定中标人，问题发生在结算时选择受益人。 | 受益人或委托范围 |
| Centrifuge<br>[centrifuge-m4/M-04 (7)](../63-authorization-rule-union-audit/matrix.md#L13) | 代为选择处置用途、参数或时机 | 替 receiver 部分领取并消耗其额度，份额仍送给 receiver<br>预期：对既有领取额度的操作应获得 receiver 同意，Pool 的下游 auth 资格不等于外部 caller 获准 | R2 不适用。使用 receiver 的领取额度、决定执行时机，未设置代理人或改写资格依据。 | 受益人或委托范围、调用或编排边界 |
| V3Migrator · Biswap<br>[dc-bsc-0x839b0afd0a0528ea184448e890cbaaffd99c1dbf-01-report/V-1 (26)](../63-authorization-rule-union-audit/matrix.md#L32) | 代为选择处置用途、参数或时机 | 擅自拉取并销毁他人 LP；同时使未绑定的 pair 返回与结算 token 错配<br>预期：caller 应取得 LP 持有人对完整迁移参数的同意；pair 及其资产语义应经可信核对 | R2 不适用。消耗 LP 持有者的既有批准。 | 外部额度或受托身份、来源与身份绑定、受益人或委托范围 |
| Loopring / ProtocolFeeVault<br>[dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report/V-1 (52)](../63-authorization-rule-union-audit/matrix.md#L58) | 代为选择处置用途、参数或时机 | 决定从金库向固定 Seller 转出并卖出的资产数量与时点<br>预期：协议资产处置应取得相应授权，不能由无需提供本金的第三方任意选择出售时点与金额 | R2 不适用。AMM 报价影响卖出时机和金额。 | 经济输入与计量 |
| LiquidXv2Zap<br>[liquidx-v1/V-1 (95)](../63-authorization-rule-union-audit/matrix.md#L101) | 代为选择处置用途、参数或时机 | 拉取 account 的 token 并强制兑换、加池；LP 及退款仍交给 account<br>预期：向 Zap 授予 allowance 不等于同意任意第三方选择具体兑换和加池参数 | R2 不适用。消耗既有 allowance，未改写其适用主体。 | 外部额度或受托身份 |
| Vader V2<br>[vader-v2-m21/M-21 (167)](../63-authorization-rule-union-audit/matrix.md#L173) | 实际收款者与权益归属未绑定 | 把实际余额超过 reserveForeign 的全部正差额转给自身<br>预期：未记账差额应由受控救援流程确定归属，不能默认授权第一个 caller 领取 | R2 不适用。surplus 的提取缺约束，未修改执行资格。 | 受益人或委托范围 |
| PoolTogether Vault<br>[vault-h4/H-04 (168)](../63-authorization-rule-union-audit/matrix.md#L174) | 实际收款者与权益归属未绑定 | 耗用已有待领取手续费额度并把对应份额铸给其指定地址<br>预期：他人可触发领取不等于可改写既定手续费受益人；recipient 应绑定配置或有效授权 | R2 不适用。配置受益人合法设定，分发时使用另一个收款参数。 | 受益人或委托范围 |

## 发行缺少有效批准（3 个机制）

| 项目及登记 GT | 子类 | 实际效果与预期授权 | 实验 63 的 R2 裁决及原因 | 交叉线索 |
|---|---|---|---|---|
| cERC20 · Melo<br>[dc-bsc-0x9a1aef8c9ada4224ad774afdac07c24955c92a54-01-report/V-1 (27)](../63-authorization-rule-union-audit/matrix.md#L33) | 可直接追加发行或重设初始供应 | 任意指定接收者和数量执行 _mint 增加供应与余额<br>预期：增发应具备发行身份、入金或有效签名等发行依据；txId 日志本身不构成批准 | R2 不适用。公开发行缺少入口鉴权，没有新授权关系写入。 | — |
| UERII / Token<br>[dc-eth-0x418c24191ae947a78c99fdc0e45a1f96afb254be-01-report/V-1 (51)](../63-authorization-rule-union-audit/matrix.md#L57) | 可直接追加发行或重设初始供应 | 每次向自身铸造固定数量，重复增加余额与 totalSupply<br>预期：源码全量预分配设计之外的追加发行应有身份、付款、签名或额度依据 | R2 不适用。公开 mint 改变发行量。 | — |
| EAI_TokenERC<br>[dc-eth-0x9ef0eb9d97e4e7c8612d4e5aaf9201e35bd3670b-01-report/V-1 (65)](../63-authorization-rule-union-audit/matrix.md#L71) | 可直接追加发行或重设初始供应 | 自选发行量并给自己记账，同时直接重写全局代币名称和符号<br>预期：初始供应和代币元数据应由受信发行过程确定 | R2 不适用。伪构造器重写发行量、余额和元数据，未改写 owner 权能。 | — |

## 合约的受托能力被上游调用者支配（7 个机制）

| 项目及登记 GT | 子类 | 实际效果与预期授权 | 实验 63 的 R2 裁决及原因 | 交叉线索 |
|---|---|---|---|---|
| MinterProxyV2 · Chainge Finance<br>[dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/V-1 (23)](../63-authorization-rule-union-audit/matrix.md#L29) | 调用者支配受托合约的执行权限 | 让代理以既有 spender 身份执行 transferFrom(victim,attacker,amount)<br>预期：本次调用的付款来源与 target/callData 应获得资产持有人同意并局限于已授权兑换 | R2 不适用。借用代理已有的 spender 能力，没有改写该授权。 | 外部额度或受托身份、受益人或委托范围、调用或编排边界 |
| MinterProxyV2 · Chainge Finance<br>[dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/AC-ALLOWANCE-01 (24)](../63-authorization-rule-union-audit/matrix.md#L30) | 为第三方授予超出本次请求的支出权 | 建立 MAX_UINT256 且成功返回后不撤销的代理 allowance，覆盖非本次入金资产<br>预期：授权对象、额度与期限应受本次有效入金和兑换委托范围约束 | R2 消费关系待证。写入外部代币 allowance，标准 ERC20 下该额度控制 target 后续 transferFrom。目标代币实现由运行时决定。 | 外部额度或受托身份、受益人或委托范围 |
| Carrot Token<br>[dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/V-1 (36)](../63-authorization-rule-union-audit/matrix.md#L42) | 调用者支配受托合约的执行权限 | 借 Carrot 对 Pool 的下游权限发送改 owner 指令，接管 Pool 管理权<br>预期：外部请求应局限于受托奖励指令或具备额外授权，不得借 Carrot 身份任意调用 Pool | R2 消费关系待证。转发可造成 Pool.owner 写入，但下游实现来自选定路径重建；核验该角色的有效消费还需额外证据。 | 调用或编排边界 |
| LEVUSDC / LevErc20<br>[dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/V-1 (46)](../63-authorization-rule-union-audit/matrix.md#L52) | 为第三方授予超出本次请求的支出权 | 让协议代理为自选 spender 建立自选资产、金额的 allowance<br>预期：spender、token 与额度应受一次有效兑换的委托范围限制 | R2 消费关系待证。approveToken 令协议建立外部 allowance；按 ERC20 可形式化，但实际 token 的消费实现未由此路径绑定。 | 外部额度或受托身份、受益人或委托范围 |
| Phoenix Finance / leveragedPool<br>[dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/V-1 (78)](../63-authorization-rule-union-audit/matrix.md#L84) | 调用者支配受托合约的执行权限 | 把自选 calldata 委托执行到固定 phxSwapLib，绕过外围参数、边界与结算流程<br>预期：交换库仅应接收受控业务路径构造并配套结算的参数 | R2 不适用。公开 delegatecall 执行由调用数据决定，登记 GT 未确定具体授权变量的写入和消费者。 | 调用或编排边界 |
| landNFT<br>[landnft-v1/V-1 (91)](../63-authorization-rule-union-audit/matrix.md#L97) | 调用者支配受托合约的执行权限 | 借 Minter 转调固定 NFT，为自选接收者铸造自选数量；历史交易确认攻击者取得 200 枚<br>预期：NFT 对 Minter 的 onlyMiner 授权不能扩张为任意外部用户的发行许可 | R2 不适用。Minter 已合法获准，却对上游请求缺乏鉴权。 | 外部额度或受托身份、调用或编排边界 |
| Maia DAO · 2023-09<br>[maia-2023-09-h1/H-01 (101)](../63-authorization-rule-union-audit/matrix.md#L107) | 调用者支配受托合约的执行权限 | 以 VirtualAccount 身份执行自选 ERC20/NFT 调用，条件满足时转出账户资产<br>预期：具有相同账户代理能力的入口均应受 requiresApprovedCaller 限制 | R2 不适用。payableCall 漏用既有批准条件。 | 调用或编排边界 |

## 公开入口绕过完整业务流程（5 个机制）

| 项目及登记 GT | 子类 | 实际效果与预期授权 | 实验 63 的 R2 裁决及原因 | 交叉线索 |
|---|---|---|---|---|
| Decent Bridge<br>[decent-bridge-m2/M-02 (80)](../63-authorization-rule-union-audit/matrix.md#L86) | 跳过包装步骤、登记或结算 | 绕过 UTB 收费链执行桥接，在已启用协议费时省去该费用<br>预期：UTB 的 retrieveAndCollectFees 及适配器 onlyUtb；报告确认直接 Router 路径省去协议费属于缺陷 | R2 不适用。绕过包装入口的费用与签名步骤。 | 调用或编排边界 |
| MIMO<br>[mimo-m6/M-06 (109)](../63-authorization-rule-union-audit/matrix.md#L115) | 跳过包装步骤、登记或结算 | 跳过 Registry 的既有代理检查并生成未写入 currentProxy 映射的代理；工厂仍将代理交给指定 owner 并标记为工厂创建实例<br>预期：现有 reference 将工厂创建与 Registry 的既有代理检查、currentProxy 登记视为应共同执行的正常流程；这一完整路径要求属于流程语义推断，当前片段未展示具体下游 action 的授权门禁 | R2 不适用。直接工厂部署遗漏 Registry 登记，未伪造 currentProxy 的授权写入。 | 调用或编排边界 |
| Rubicon<br>[rubicon-m31/M-31 (121)](../63-authorization-rule-union-audit/matrix.md#L127) | 跳过包装步骤、登记或结算 | 通过四参数 offer 和 insert 原子地创建、排序未经正常撮合的订单<br>预期：源码明确将四参数 offer 的非撮合路径限定为 authorized contracts，外层调用者应具有该执行资格 | R2 不适用。直接进入原应由授权 offer 编排的订单插入逻辑。 | 调用或编排边界 |
| Vader<br>[vader-m1/M-01 (144)](../63-authorization-rule-union-audit/matrix.md#L150) | 跳过包装步骤、登记或结算 | 完成自身份额对应池资产的提取，却不经过 Router 的 IL 保护计算、removeDepositData 和补偿支付；本来符合保护条件时，本次直接提取不支付相应 IL 补偿<br>预期：Pools.removeLiquidity 的注释说明其由 Router 包装，原报告明确建议对该入口增加 onlyRouter，维护者亦说明用户应按设计使用 Router；这一调用限制意图仍保留 reference 的推断性质 | R2 不适用。直接退出路径绕过 Router 的结算步骤。 | 调用或编排边界 |
| Yield<br>[yield-m7/M-07 (172)](../63-authorization-rule-union-audit/matrix.md#L178) | 规范创建地址或一次性流程被抢占 | 占用确定地址并获得该新 Join 的 ROOT，令治理完整接入交易在重复 CREATE2 时回滚<br>预期：规范 Join 的创建、ROOT/业务角色授权与 Ladle 登记应在可信资产接入流程中完成 | R2 仅解释伴随效果。新 Join 的 ROOT 确实授给 caller，但 GT 的既定资产接入受阻由确定性部署地址已被占用造成。仅凭该 ROOT 不能解释这一主后果。 | — |

## 条件变化后旧授权仍有效（2 个机制）

| 项目及登记 GT | 子类 | 实际效果与预期授权 | 实验 63 的 R2 裁决及原因 | 交叉线索 |
|---|---|---|---|---|
| Maia DAO · 2023-05<br>[maia-2023-05-h1/H-01 (97)](../63-authorization-rule-union-audit/matrix.md#L103) | 治理停用后仍接受原登记 | 继续通过 manage() 增加债务并从 BranchPort 提取该代币<br>预期：策略登记身份及当前 isStrategyToken[token] 许可应同时成立 | R2 不适用。登记与停用由授权者执行，manage 漏用已停用状态。 | — |
| Superposition<br>[superposition-h2/H-02 (126)](../63-authorization-rule-union-audit/matrix.md#L132) | 转手后未清除原批准 | 依据残留授权再次把 NFT 及底层仓位从当前 owner 转给自己或他人<br>预期：旧 owner 的单 token 授权应随所有权转移失效，不能代表新 owner 同意 | R2 不适用。批准由原权利人合法写入，转手后缺少清除；现有规则要求有一条不当写入。 | 配置建立与生命周期 |

## 合法操作受阻（6 个机制）

| 项目及登记 GT | 子类 | 实际效果与预期授权 | 实验 63 的 R2 裁决及原因 | 交叉线索 |
|---|---|---|---|---|
| Lens<br>[lens-m3/M-03 (92)](../63-authorization-rule-union-audit/matrix.md#L98) | 现有路径拒绝合法主体 | 只能使用关注权但没有 NFT 通用控制权的用户无法通过 unfollow 自行取消关注<br>预期：approveFollow 赋予 wrapped FollowNFT 的关注使用权；Hub 已验证 Profile 身份 | R2 不适用。已有 owner/delegate 遭遇额外限制，资格记录本身没有错误写入。 | — |
| Maia DAO · 2023-05<br>[maia-2023-05-m19/M-19 (100)](../63-authorization-rule-union-audit/matrix.md#L106) | 现有路径拒绝合法主体 | restakeToken 误传 true，令非 owner 到期后仍无法触发下一周期质押<br>预期：源码注释明确允许到期后任何人续押，isNotRestake 应区分续押与普通解押 | R2 不适用。本应获准的操作被 onlyOwner 阻断，没有授权依据的越权写入。 | — |
| TraitForge<br>[traitforge-h6/H6 (128)](../63-authorization-rule-union-audit/matrix.md#L134) | 现有路径拒绝合法主体 | owner 与 NFT 地址不同时 initializeAlphaIndices 的 onlyOwner 回滚，触发换代的铸造/融合失败<br>预期：跨代刷新应接受配置的 NFT 调用身份；owner 与 allowedCaller 可不同 | R2 不适用。选错 owner/allowedCaller 判断，角色表无需被改写。 | — |
| TraitForge<br>[traitforge-m17/M17 (129)](../63-authorization-rule-union-audit/matrix.md#L135) | 现有路径拒绝合法主体 | 因以操作人而非真实 owner 查询 isApprovedForAll，部分有效授权组合被错误拒绝<br>预期：应分别核验发起者对 NFT 的操作资格，以及真实 owner 对 NukeFund 的授权 | R2 不适用。已有批准被错误解释，合法 operator 受阻。 | 来源与身份绑定 |
| TraitForge<br>[traitforge-m8/M8 (130)](../63-authorization-rule-union-audit/matrix.md#L136) | 缺少合法转发入口 | ownership 移交后部署者不能直调，NFT 又无转发函数，DAO 阶段配置无法正常启用<br>预期：常规部署把 Airdrop ownership 交给 NFT 后，应存在由该 owner 转发 allowDaoFund 的可达入口 | R2 不适用。owner 合约缺转发入口，写入可信身份的主体没有越权。 | 调用或编排边界 |
| Wildcat<br>[wildcat-h3/H-03 (170)](../63-authorization-rule-union-audit/matrix.md#L176) | 缺少合法转发入口 | Controller 无对应入口，无法正常调整上限或执行 closeMarket<br>预期：Market 的 onlyController 有效，Controller 应向合法 borrower 提供对应受控转发入口 | R2 不适用。Controller 缺少合法 borrower 所需的转发能力。 | 调用或编排边界 |
