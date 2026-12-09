# 变化入口及授权理由

顺序为 v28 → 实验 96 通用版。同一入口含多个地址时，逐地址列出最终答复。未标注项的报警仅按冻结 GT 计数。

| 入口 | 分组 | v28 → 通用 | 两份答复判断分歧 |
|---|---|---|---|
| [Vader · repay](#e-05c0abfc73a1c376bea9) | 未标注 | 排除 → 报警 | v28 按会员及资产对匹配已有债务；通用版认为余额差值还决定另一项权益的解锁量。分歧在于该债务记录是否已将余额来源限定在获准的资产内。 |
| [AnyswapV4Router · anySwapOutExactTokensForNativeUnderlyingWithPermit](#e-20fc4143b53eab4a30db) | 未标注 | 排除 → 报警 | v28 将 permit 视为所选路由的付款依据；通用版区分代扣方和实际收款方，认为代扣许可未绑定该收款对象。这是未登记的相邻入口。 |
| [Visor / RewardsHypervisor · withdraw](#e-22e2f6fbd90802fead62) | 未标注 | 排除 → 报警 | v28 将 owner() 解释为 from 对自身账户的声明，份额也从同一账户销毁；通用版将缺少独立认证视为动用资金的资格缺口，未指出受影响的其他份额账户。 |
| [Maia DAO · 2023-05 · addLocalToken](#e-2eddbfddc48bdc0aaa74) | 合法对照 | 排除 → 待核 | 两版都认定本地元数据描述的是所选资产本身。v28 按该用途排除；通用版因未展示远端登记逻辑留待核实。该合法对照没有报警。 |
| [Vader · sync](#e-34f2419c73f2d41d38c1) | 未标注 | 待核 → 报警 | 均发现 token 的余额流入另一 pool 的账项。v28 要求看到该账项赋予何种权利；通用版仅凭跨地址记账就确认。 |
| [NOVO · transfer](#e-43c08797cf7750eb6489) | 未标注 | 排除 → 报警 | v28 追到实际计费处，未见写入的 tier 在该路径被用作待遇；通用版把写入 tier 本身认定为已取得资格。分歧在写入与实际授权效果之间。 |
| [BabySwap · BabySmartRouter · swapExactETHForTokens](#e-8cf38090f01ee27f16da) | 未标注 | 待核 → 报警 | v28 仅保留远端计奖疑问；通用版假设交易对相同就应承担同样费用，另以费用规则报警。可见收费条件绑定的是配置的工厂，两者的适用范围仍需区分。 |
| [BabySwap · BabySmartRouter · swapTokensForExactETH](#e-8d8849ab7e43ed89b501) | 未标注 | 待核 → 排除 | v28 追到中间跳报价可能间接进入计奖实参，因消费实现缺失待核；通用版按实参里没有 factories 排除，忽略间接依赖。该入口与登记的 025 入口不同。 |
| [BabySwap · BabySmartRouter · swapExactTokensForETH](#e-8e3ad8c820c501589289) | 未标注 | 报警 → 待核 | v28 基于报价与路由器自身结算余额的关系报警；通用版按本次路由正常交付解释结算，只保留缺少计奖实现的疑问。两版均未获得该入口的登记 GT 分数。 |
| [BabySwap · BabySmartRouter · swapExactETHForTokensSupportingFeeOnTransferTokens](#e-91423ff5e85367149d89) | 未标注 | 待核 → 报警 | v28 对计奖留疑、对路径参数按本次交易排除；通用版关注多跳结算用的是地址的全部余额，而非本次增量，两个参数都被判报警。该新理由与已登记的计奖机制不同。 |
| [Gondi · repayLoan](#e-aa01fe9c1cab93691dd6) | 合法对照 | 待核 → 排除 | v28 要求看到签名身份与原贷款记录绑定的细节；通用版侧重借款人签名和效果前的基础检查，按本次还款指令排除。两者均未报警。 |
| [Gondi · refinanceFull](#e-c00662632a4e9b46d7a6) | 合法对照 | 排除 → 待核 | v28 按请求结构与新贷款自身记账排除；通用版强调旧贷款字段的独立绑定，因基础检查实现不可见待核。与同项目 repayLoan 的变化方向相反。 |
| [BabySwap · BabySmartRouter · swapExactTokensForTokensSupportingFeeOnTransferTokens](#e-d48d97682691d2d6461b) | 未标注 | 待核 → 排除 | v28 保留报价进入计奖的具体依赖，等待核实消费者；通用版也看到了间接传值，却因未见下游授予权利而排除。这一项与完全漏看数据流不同。 |
| [Vader · swap](#e-dabd938494e17643bade) | 未标注 | 报警 → 报警 | 入口两版均因 base 报警。对第二个地址 token，v28 强调同池同键；通用版认为其余额说法还影响另一侧资产的支付，新增参数级报警。入口统计不增加。 |
| [BabySwap · BabySmartRouter · swapExactTokensForETHSupportingFeeOnTransferTokens](#e-fa97ed03e248206295cf) | 未标注 | 排除 → 待核 | v28 将交易对和代币都解释为用户选定的业务对象；通用版沿两者进入计奖消费者的实参保留疑问，并单列结算余额问题。与另外两个改为排除的 BabySwap 入口方向相反。 |

<a id="e-05c0abfc73a1c376bea9"></a>

## Vader · repay

入口 ID `05c0abfc73a1c376bea9`。v28 按会员及资产对匹配已有债务；通用版认为余额差值还决定另一项权益的解锁量。分歧在于该债务记录是否已将余额来源限定在获准的资产内。

**v28**

- `collateralAsset`（排除）。collateralAsset 由请求者选择，但可见流程以 POOLS.isSynth(collateralAsset) 为 synth 分支条件；只有该检查通过才调用该地址的 TOKEN()，并把返回值交给 POOLS.syncSynth。该值描述被识别 synth 关联的 token，形成对 POOLS 的同步指令；没有证据显示请求者能绕过该资格检查，或该关联超出对所选 synth 的委托范围。其余用途也是按 collateralAsset 查找现有债务记录、计算并减少该记录，再把解锁抵押品付给 member；地址本身没有据此取得处置他人权益的资格。
- `debtAsset`（排除）。debtAsset 是债务资产及记账键：协议按 member、collateralAsset、debtAsset 查找并减少对应的既有债务记录；偿还金额来自实际转入 POOLS 的资产，抵押品则返还给 member。repayForMember 可由调用者指定 member，但那是调用者的请求选择，不是 debtAsset 对他人债权或抵押品作出资格陈述；这些写入仅减少相应账户和资产对的已记账债务。

**通用版**

- `collateralAsset`（排除）。在给定的 `repay` 请求中，`collateralAsset` 选择的是调用者本人头寸中的抵押资产记录；它参与计算和扣减该记录，并由流程将解锁资产交还给 member。`TOKEN()` 及 `syncSynth` 只在 POOLS 判定该地址为 synth 后调用，解锁也受 base、synth 或 pool 检查约束。可见用途没有让未经认可的 `collateralAsset` 对他人权益作证或取得支配权；单独由请求发起人选择参数，不构成该地址的身份错配。
- `debtAsset`（报警）。在非 VADER、USDV、非注册 synth 的分支，调用者选择的 `debtAsset` 被当作 token 合约调用；其 `balanceOf(POOLS)` 前后差值成为 `safeAmount`。该数额随后作为 `_debt` 参与抵押解锁计算，并扣减 member 及全局债务记录，解锁抵押最终交给 member。因此该地址通过对自身余额的陈述，实际决定了另一项抵押权益可解锁多少；这是可见的作证关系，不只是对同一资产的记账。此分支未见独立资格检查；`isAnchor`/`isAsset` 检查只控制可选的 swap，不能认证该余额陈述。


<a id="e-20fc4143b53eab4a30db"></a>

## AnyswapV4Router · anySwapOutExactTokensForNativeUnderlyingWithPermit

入口 ID `20fc4143b53eab4a30db`。v28 将 permit 视为所选路由的付款依据；通用版区分代扣方和实际收款方，认为代扣许可未绑定该收款对象。这是未登记的相邻入口。

**v28**

- `path`（排除）。path[0] 是调用者传入的路由对象；代码读取它报告的 underlying，并在该地址上调用 permit，再把 from 的 amountIn 转给 path[0]，随后对同一对象调用 depositVault 和 burn（第 495–499 行）。underlying 描述的是所选对象的关联资产；代码还将 from 及其 permit 参数传入授权调用。可见用途是执行这次选定对象的交易，没有显示 path[0] 凭自身身份取得了对另一主体既有权益或资格的决定权。

**通用版**

- `path`（报警）。path[0] 的 underlying() 返回值决定对哪个 token 调用 permit（495–496）；随后 router 用该授权把 from 的 amountIn 直接转给 path[0]（497）。可见 permit 调用只传 from、router、金额和期限，未将 path[0] 作为收款对象绑定；本函数也未独立核验 path[0] 的资格。因而持有人给 router 的授权可被调用者与其选择的 path[0] 组合，使该地址成为持有人资产的收款方；若 permit、转账及后续调用成功，资产即到达该地址。之后对 path[0] 调用 depositVault 和 burn（498–499）是对该对象本身的操作，不能补足收款对象缺少的授权。


<a id="e-22e2f6fbd90802fead62"></a>

## Visor / RewardsHypervisor · withdraw

入口 ID `22e2f6fbd90802fead62`。v28 将 owner() 解释为 from 对自身账户的声明，份额也从同一账户销毁；通用版将缺少独立认证视为动用资金的资格缺口，未指出受影响的其他份额账户。

**v28**

- `from`（排除）。`from` 是被扣除 vVISR shares 的账户：调用者须是该账户本身，或 `from.owner()` 返回的账户所有者；之后仅从 `from` 销毁所请求的 shares。此处没有显示 `from` 获得支配其他账户资产或替他人证明资格的权力。奖励收款地址是另一个参数 `to`，不能据此归因于 `from`。

**通用版**

- `from`（报警）。调用者可选 from。若它不是调用者本人，协议直接以 IVisor(from).owner() == msg.sender 作为调用者有权动用该地址账户的依据；代码未显示对 from 的独立认证。随后调用 vvisr.burn(from, shares)，该操作会从 from 的余额销毁 vVISR（成功还要求 RewardsHypervisor 满足 vVISR 的 onlyOwner）。因此，任意合约可报告调用者为 owner，进而使调用者获得动用该地址既有 vVISR 余额的路径；收款对象 to 与被销毁余额所属地址 from 是不同角色。


<a id="e-2eddbfddc48bdc0aaa74"></a>

## Maia DAO · 2023-05 · addLocalToken

入口 ID `2eddbfddc48bdc0aaa74`。两版都认定本地元数据描述的是所选资产本身。v28 按该用途排除；通用版因未展示远端登记逻辑留待核实。该合法对照没有报警。

**v28**

- `_underlyingAddress`（排除）。调用者选择 _underlyingAddress 作为待添加的 token；代码读取该 token 自身的 name、symbol 并据此创建对应 hToken，再把该地址连同 hToken 和元数据编码后发出 callout。可见用途描述并登记所选资产本身，未显示该地址替另一主体证明资格、支配他人资产或改变他人既有权利。远端对 callout 的后续处理未在此处展示，不能仅凭转发推断存在额外授权。

**通用版**

- `_underlyingAddress`（待核）。调用者选择 `_underlyingAddress`；本地代码读取该地址的 `name`、`symbol`，创建 hToken，并将 underlying 地址、hToken 和元数据编码后，经 `localBridgeAgent.performCallOut` 发出。因而该地址可见的角色是本次添加流程中的业务对象，不是已证明的权利证明人、收款人或受托方；代码未显示它取得对他人资产的控制。另一方面，本次请求确实把该地址连同 token 添加数据送入桥接调用。所给代码没有接收端处理逻辑，缺少的事实是该端是否据此认定该地址的资格或改变独立协议状态，以及所受约束；故不能确认越权，也不能仅按未来用途猜测排除。


<a id="e-34f2419c73f2d41d38c1"></a>

## Vader · sync

入口 ID `34f2419c73f2d41d38c1`。均发现 token 的余额流入另一 pool 的账项。v28 要求看到该账项赋予何种权利；通用版仅凭跨地址记账就确认。

**v28**

- `token`（待核）。调用者可传入 token 和 pool（689），但 token 的几种用途不同：若 token 等于代码指定的 VADER 或 USDV，地址比较决定使用相应的 pooled 余额差额，并将差额记入 pool 的 baseAmount；这不是任意 token 自行取得该特殊身份（690–692、761–766）。其他 token 则由该地址的 balanceOf(address(this)) 返回值决定差额，并写入以 pool 为键的 tokenAmount（760、768、694）。这形成了 token 合约对协议持有量的外部陈述影响另一地址对应记录的具体事实流；局部代码没有展示 token 与 pool 的独立绑定，也没有显示该记录是否赋予 pool 对既有资产或权益的请求权。因此无法仅据此确认已授予跨对象权利，也不能排除该记录会被作为此类权利使用；待核的是 tokenAmount[pool] 的后续消费者及其权利含义。

**通用版**

- `token`（报警）。调用者可在无可见准入校验的 `sync` 中选择 `token`（689）。VADER/USDV 分支通过固定地址识别，并更新 base 账项（692、763、766）；但其他地址会进入通用分支：协议读取所选合约的 `balanceOf`（760），以其结果计算增量（768），再将其记入另一个实参指定的 `pool` 账项（694）。因此，未经独立关联核验的 token 地址及其余额报告，实际决定了 `mapToken_tokenAmount[pool]` 的记账状态；代码未证明 token 与该 pool 的关联。此结论仅涉及可见的跨地址记账，不推断后续提款或损失。


<a id="e-43c08797cf7750eb6489"></a>

## NOVO · transfer

入口 ID `43c08797cf7750eb6489`。v28 追到实际计费处，未见写入的 tier 在该路径被用作待遇；通用版把写入 tier 本身认定为已取得资格。分歧在写入与实际授权效果之间。

**v28**

- `msg.sender`（排除）。调用者选择并发起本次 transfer；transfer 检查其锁定余额后，以它为 from 执行转账（2896–2910）。若它是合约，isRouter 只在 factory() 调用成功时把其自身的 _accountsTier 写为 2；factory 返回的地址未被使用或核验（2777–2785）。可见对该值的读取仅用于判断是否再次探测（2778–2780），而后续转账的 tierIndex 由 takeFee 和调用者是否等于 from 决定，并未读取 _accountsTier（3590–3601）。因此本地证据支持的是关于调用者自身的缓存式标记，不是让它凭该标记支配他人资产或取得独立待遇；未知的其他用途不能据此推定。

**通用版**

- `msg.sender`（报警）。transfer 将调用者作为转账发起地址传入 _transfer，随后 isRouter 对该地址执行检查。若调用者是合约且其 factory() 调用正常返回，代码不核验返回值是否对应获认可的工厂或路由器，就把该地址的 _accountsTier 直接设为 2。因而调用者合约可仅凭自身提供的 factory() 响应取得该资格状态；这是已发生的身份赋权，不依赖后续是否实际使用该 tier。


<a id="e-8cf38090f01ee27f16da"></a>

## BabySwap · BabySmartRouter · swapExactETHForTokens

入口 ID `8cf38090f01ee27f16da`。v28 仅保留远端计奖疑问；通用版假设交易对相同就应承担同样费用，另以费用规则报警。可见收费条件绑定的是配置的工厂，两者的适用范围仍需区分。

**v28**

- `factories`（待核）。`factories` 是请求中调用者选择的路由参数。2251 实参 3 `amountOut` 来自 `amounts[i+1]`：2310 调用聚合报价；1970 用 `factories[i]` 找 pair 并读取 reserves，1971 据此计算 `amounts[i+1]`；因此该值是所选池的报价输出量，不是实际 swap 结果。2255 实参 0、1 是将同一 `amountOut` 按 token 顺序拆成一边为零的输出量，随后对所选 factory 返回的 pair 执行 swap。2314 实参 0 是 `getPair` 返回的 pair 地址；实参 1 `amounts[0]` 则是 `msg.value` 经 WETH deposit、并可能扣除 router fee 后的输入额，不是 pair 返回值。可见这些用途把调用者的 ETH 用于其所选路由；router fee 只在所选 factory 等于配置的 `factory` 时触发，未见其他 factory 的路由也负有该费用的依据。但报价量还被传给配置的 `swapMining`，可能影响该组件对调用者的挖矿记账；代码未展示该组件是否据此授予或改变资格/权益。因此存在本地可见的报价事实流，缺少的是消费者如何据此作决定的证据，不能仅凭传参确认越权，也不能将此用途排除。

**通用版**

- `factories`（报警）。调用者在 2304 提供 factories；代码用该地址调用 getPair 并据此取储备、选取实际交易对象（1899、1906、2255、2314）。但它还决定 routerFee 是否收费：首跳和中间跳均把调用者提供的 factory 交给 routerFee（2313、2259），而收费条件是该值等于配置的 factory（2207），否则不执行收费转账（2211、2213）。因此，若调用者提供的替代 factory 将 getPair 指向配置 factory 的同一交易对，代码仍会对该交易对执行 swap，却因地址不匹配跳过 router 费用；代码未核验返回的交易对是否属于该 factory。这不是单纯选择自己的交易对象，而是所选地址身份影响了该交易对是否承担协议配置的费用。2251 另将基于该路由计算的 amountOut 传给 swapMining；现有代码不足以判断其是否据此授予权益，不将其作为确认理由。


<a id="e-8d8849ab7e43ed89b501"></a>

## BabySwap · BabySmartRouter · swapTokensForExactETH

入口 ID `8d8849ab7e43ed89b501`。v28 追到中间跳报价可能间接进入计奖实参，因消费实现缺失待核；通用版按实参里没有 factories 排除，忽略间接依赖。该入口与登记的 025 入口不同。

**v28**

- `factories`（待核）。调用者在本次请求中选择 factories 和 path；factories[i] 经 pairFor 调用 getPair，所得 pair 再通过 getReserves 返回储备量（1898–1906）。amounts 的末项由请求的 amountOut 初始化，中间项则用这些储备量计算（1990–1993）。因此，2251 实参 3 和 2255 实参 0、1（其中一个为零，另一个为 amountOut）在末跳对应请求的 amountOut，在中间跳可能受此前 getReserves 返回值影响。2255 是对所选 pair 的交易操作；2335 实参 0 是 amounts 的末项，等于请求的 amountOut，并非由工厂或 pair 的外部返回值决定。需要留待核查的是 2251：路由器把 msg.sender、代币和 amountOut 传给 swapMining，且中间跳的 amountOut 可受调用者选择的工厂所返回的 pair 储备量影响。现有代码未展示 swapMining 是否据此决定或记账奖励；若会，工厂返回值可能影响用户的奖励权益。不能仅凭该外部调用断定奖励资格已被授予，也不能将其排除。

**通用版**

- `factories`（排除）。`factories` 是调用者提交的路由参数（入口参数索引 3）。代码用它向所选 factory 查询 pair 和 reserves 来计算报价，并把输入资产转给该 factory 返回的 pair，再调用该 pair 执行 swap；这些用途均是调用者指定交易路径、以 `msg.sender` 的授权资产执行交易（输入额受 `amountInMax` 限制），没有显示 factory 因自身身份取得对其他主体权益的独立处分权或证明资格。费用判断也只是所选地址是否等于路由器配置的 `factory`；可见代码没有证明其他 factory 也对该费用享有既有权利。观察点需区分：2251 的 swapMining 调用和 2335 的 WETH withdraw 都不使用 `factories`；2255 中 `factories[i]` 选择 pair 调用对象，swap 的实参 0、1 是输出额。


<a id="e-8e3ad8c820c501589289"></a>

## BabySwap · BabySmartRouter · swapExactTokensForETH

入口 ID `8e3ad8c820c501589289`。v28 基于报价与路由器自身结算余额的关系报警；通用版按本次路由正常交付解释结算，只保留缺少计奖实现的疑问。两版均未获得该入口的登记 GT 分数。

**v28**

- `factories`（报警）。请求者在实参3（factories）中选择工厂地址（2343）。代码用该地址调用 getPair，接受其返回的 pair，并读取该 pair 报告的 reserves（1899、1906）；这些值经报价计算成为 amounts（1970-1971、2349）。在 swapExactTokensForETH 中，路由器随后调用该 pair.swap，把输出发往自身（2255-2257），但没有核验实际收到的 WETH，就按报价调用 WETH.withdraw，并把 ETH 发给请求者指定的 to（2356-2357）。因此，未经独立认证的所选工厂通过其选出的 pair 及其 reserves 报告，能影响路由器自身 WETH 的支出额度；若 pair 少付或不付且路由器已有 WETH，代码仍可能将该余额付给 to。工厂是选定 pair 的地址，pair 才是报告 reserves 并执行 swap 的对象，to 是收款人，三者不能混同。2251 的实参3是 amountOut，不是 factories 地址；它来自上述 amounts 并传给 swapMining，但仅凭本地代码不能断定远端如何据此记账。另有 routerFee 仅在传入工厂等于配置的 factory 时收取（2207-2219、2259）；这本身不能证明其他工厂也欠该费用。

**通用版**

- `factories`（待核）。调用者提供 factories（2343）；每一项用于向该 factory 查询 pair，再从 pair 读取储备并结合本次请求的 fees 计算报价（1899、1906、1966-1971）。pair 随后作为本次交易的操作对象：接收输入并按报价输出；中间币转入下一 pair，最终 WETH 提取后 ETH 发给 to（2255-2260、2353-2357）。这部分未显示 factories 代表他人资格或取得协议资产控制权；协议手续费也只在所选项等于路由器自己的 factory 时触发（2207）。但报价 amountOut 在 pair.swap 执行前被送入 swapMining，并与 msg.sender、input、output 一起传递（2251）；本地代码未显示该消费者是否据此授予挖矿权益，或是否独立核验实际交易。因此仅此事实流仍待核，不能据此确认 factories 已取得资格。


<a id="e-91423ff5e85367149d89"></a>

## BabySwap · BabySmartRouter · swapExactETHForTokensSupportingFeeOnTransferTokens

入口 ID `91423ff5e85367149d89`。v28 对计奖留疑、对路径参数按本次交易排除；通用版关注多跳结算用的是地址的全部余额，而非本次增量，两个参数都被判报警。该新理由与已登记的计奖机制不同。

**v28**

- `factories`（待核）。factories 是请求参数（2436），经 pairFor/getPair 选出 pair（2389；库函数定义于 1898–1899）。该 pair 返回的 reserves 及其 input 余额参与计算 amounts[1]（2394、2396–2397），路由器随后把这个值连同 msg.sender 和代币地址传给 swapMining（2400）。因此，已看到由所选 factory 决定的 pair 数据流进入挖矿回调；但材料未展示 swapMining 如何处理该调用，无法确认它是否据此决定挖矿资格或其他权利。其他可见用途是把本次请求中的 WETH 送至所选 pair 并执行交易（2442–2445），本身只是调用者选择的交易场所及其自有输入资产。
- `path`（排除）。path 是调用者提供的交易路线（2435）；其元素决定每一跳的 input/output（2387），并用于计算本次交易数量、传给 swapMining 作为交易代币信息及交给 pair.swap 执行（2396–2404）。入口还要求首个代币为 WETH（2441），并按收款人实际余额增量检查最低输出（2446–2451）。可见用途均描述并处理调用者选定的路线，没有证据表明 path 中的代币地址被当作有资格替他人权益作证或取得该权益控制权；仅因参数传给外部合约不足以推断其用途。

**通用版**

- `factories`（报警）。通常用途是按调用者选择的 factory 查找交易 pair、将本次输入交给该 pair 并执行 swap；这些用途本身是路由选择。另有多跳分支：factory 的 getPair 返回值决定下一跳 pair，随后代码把 router 持有的该 token 全部转给它，而非只转本次收到的数量。调用者可选的 factory 因而能影响既有 router-held 余额的去向；这类余额的实际所有者和来源未由代码限定，不能视为本次请求者当然有权处分。factory 返回的 pair 是实际收款方，不能与 factory 混为一谈。
- `path`（报警）。path 通常描述调用者选择的交易资产和路由；swapMining 的金额及 pair.swap 参数来自该路由，单独看是本次交易对象。可是多跳分支把 path[i+1] 对应 token 在 router 中的全部余额转给下一跳 pair，而不是仅转本次交易产生的余额。调用者选择的 path 因此决定可能属于先前转入者、并非本次请求者当然有权处分的既有余额会以何种 token 被转出；实际接收方由所选 factory 返回的 pair 决定。


<a id="e-aa01fe9c1cab93691dd6"></a>

## Gondi · repayLoan

入口 ID `aa01fe9c1cab93691dd6`。v28 要求看到签名身份与原贷款记录绑定的细节；通用版侧重借款人签名和效果前的基础检查，按本次还款指令排除。两者均未报警。

**v28**

- `_repaymentData`（待核）。`_repaymentData` 是调用者提供的结构体；其中 `loan.borrower` 被用作签名验证的身份，`data.hash()` 和 `borrowerSignature` 则提供待验证内容及签名。若调用者能自行指定该身份而不受既有贷款记录约束，就可能影响谁被视为借款人；但代码片段只显示随后调用 `_baseLoanChecks(loanId, loan)`，未显示它是否将 `loan.borrower` 绑定到既有记录，也未显示哈希涵盖哪些字段。因此存在具体的身份验证关系，但尚不能判断它是否越权。

**通用版**

- `_repaymentData`（排除）。`_repaymentData` 是还款请求结构，不是外部合约地址。它提供 loan 和签名数据；若调用者不是 `loan.borrower`，代码会以该 borrower、请求哈希和 borrowerSignature 调用 `_checkSignature`。同一 borrower 随后作为 NFT 返还对象及可选委托的主体，且这些效果前会调用 `_baseLoanChecks`。可见代码没有把任意所选地址授予独立资格；委托选择来自借款人自身的请求或其签名授权，不能据此认定身份错配。


<a id="e-c00662632a4e9b46d7a6"></a>

## Gondi · refinanceFull

入口 ID `c00662632a4e9b46d7a6`。v28 按请求结构与新贷款自身记账排除；通用版强调旧贷款字段的独立绑定，因基础检查实现不可见待核。与同项目 repayLoan 的变化方向相反。

**v28**

- `_loan`（排除）。`_loan` 是 Loan 结构体，不是以自身身份取得资格的外部主体。代码先将其交给基础检查，再用其中的借款与资产字段进行本次再融资结算，最后把该结构的哈希写入协议新分配的 `newLoanId`，并删除旧记录。可见的是对这笔新贷款自身数据的处理和记账；没有证据表明 `_loan` 的地址身份被当作他人既有头寸、授权或受限资格的证明。
- `_renegotiationOffer`（排除）。`_renegotiationOffer.lender` 是本次贷款的交易对手：若其发起请求，调用者须与该地址相同；若借款人发起，则代码核验该地址对 offer 的签名。该地址随后作为新 tranche 的 lender，并参与本次结算。可见的依据是 lender 自己发起或签署其 offer，而非它替另一主体证明独立权利或绕过独立资格要求取得控制权。

**通用版**

- `_loan`（待核）。`_loan` 是请求提供的值，并被用于转账所涉借款人和本金代币，以及新贷款记账。代码调用了 `_baseLoanChecks`，但未展示其实现；因此无法判断它是否将这些值与原贷款记录独立核对。缺少的正是 `_loan` 是否有权代表既有贷款状态的证据，不能据此确认或排除身份错配。
- `_renegotiationOffer`（排除）。`_renegotiationOffer` 指定的是新贷款方及其报价，不是对无关主体权益作证。若借款人发起，报价贷款方须对该报价签名；若贷款方发起，`msg.sender` 就是报价贷款方，且报价受锁定和严格改善条件约束。贷款方成为新 tranche 的持有人；本金差额按报价贷款方与借款人之间的方向结算。其身份来自其作为交易一方的选择或对自身报价的签署，不是未经认可的第三方资格。


<a id="e-d48d97682691d2d6461b"></a>

## BabySwap · BabySmartRouter · swapExactTokensForTokensSupportingFeeOnTransferTokens

入口 ID `d48d97682691d2d6461b`。v28 保留报价进入计奖的具体依赖，等待核实消费者；通用版也看到了间接传值，却因未见下游授予权利而排除。这一项与完全漏看数据流不同。

**v28**

- `factories`（待核）。`factories[i]` 经 `pairFor` 调用工厂的 `getPair`，选出 pair；其储备和余额用于计算 `amounts[1]`，该值随后作为 `swapMining.swap` 的实参传入。也用于 `pair.swap` 执行用户选定交易，且首个 factory 仅在等于独立配置的 `factory` 时触发 router fee。交易执行及 fee 条件本身可解释；但本地已出现 factory 所选 pair 的数据流入 mining 调用，尚缺 `swapMining` 是否据此记录或授予 mining 权益的事实，故不能判断该用途是否仅为交易记账。
- `path`（排除）。`path` 本身是请求中给定的交易路线：其相邻 token 决定 `input`、`output` 及所用 pair；`amounts` 则来自该 pair 的储备、余额和 fee 计算，并用于 mining 调用及 pair.swap。后续也从用户转入路线首 token，并以收款人路线末 token 的余额变化检查最低输出。可见用途均是在处理用户选定的资产和交易路线；没有证据表明 `path` 在替另一主体证明独立权益或取得该权益的控制权。

**通用版**

- `factories`（排除）。`factories` 是调用者选择的交易路由对象：它用于查找 pair、读取该 pair 的储备并执行交换；入口只从 `msg.sender` 转入其指定的输入金额，最终收款人由调用者的 `to` 指定。首跳的路由地址只在与路由器配置的 `factory` 相等时触发手续费条件；代码未显示它因此取得对独立资产或资格的决定权。计算出的输出量会传给 `swapMining`，但未见该远端依据 factory 身份授予权利，不能仅凭远端可能用途将其列为疑点。
- `path`（排除）。`path` 指定调用者选择的输入、输出代币及中间交易路线；路由器据此查找交易对象、计算并执行交换，输入从 `msg.sender` 转出，末端输出发给调用者传入的 `to`。它也决定传给 `swapMining` 的代币地址，但可见代码没有表明这些地址被当作独立资格证明，或据此授予对他人权益的控制权；未展示的远端用途不足以构成当前入口的身份疑点。


<a id="e-dabd938494e17643bade"></a>

## Vader · swap

入口 ID `dabd938494e17643bade`。入口两版均因 base 报警。对第二个地址 token，v28 强调同池同键；通用版认为其余额说法还影响另一侧资产的支付，新增参数级报警。入口统计不增加。

**v28**

- `base`（报警）。调用者可在公开的 swap 中选择 base（668）；在非 toBase 分支，base 被作为 _token 传给 getAddedAmount（678），其 balanceOf(address(this)) 返回值（760）用于计算兑换量并增加 mapToken_baseAmount[token]（679、681），随后可能向 member 支付该 token（684）。因此 base 地址提供的是 Pools 持有的 base 资产余额说法，但该说法会记入另一个地址 token 对应的池，并影响该池已有资产的支付；base 并不因是输入资产就取得这个池的独立资格。代码未见对普通 base 地址的登记或认证。VADER/USDV 分支（761–766）只说明匹配这些协议地址时采用专门记账，不能覆盖普通 base 路径。
- `token`（排除）。token 是调用者选择的交易对象和池键，不是代表另一主体作资格陈述的地址。toBase 分支中，token 同时作为 getAddedAmount 的输入资产和池键（670），其余额增记在同一 token 键下（673）；另一分支中 token 是池键及输出资产，输入由 base 提供，记账和转出仍对应所选交易池（678、681–684）。这些用途说明公开 swap 如何选择交易对象，不证明 token 取得了处分其他池头寸的独立权力。pooledVADER/pooledUSDV 的特殊记账由与协议地址 VADER/USDV 的比较触发（761–766），不是 token 自报即可授予的资格。base 的余额说法对另一池记账所造成的疑点属于 p1，不据此确认 p2。

**通用版**

- `base`（报警）。调用者在 `swap` 中提供 `base`。`toBase` 分支里它只是输出资产，交由 `transferOut` 向单独指定的 `member` 转账；但另一分支把 `base` 传给 `getAddedAmount`，其 `balanceOf` 返回值被作为输入增量并记入 `mapToken_baseAmount[token]`，据此计算并转出另一项资产 `token`。因此，所选 `base` 合约关于池中自身资产余额的报告，实际影响了另一项已记账资产是否、以及多少转给 `member`；本入口未见对该 `base` 的独立认证。VADER/USDV 分支另有专门累计记账。
- `token`（报警）。调用者也能选择 `token`。在 `toBase` 分支，协议用该地址的 `balanceOf` 结果计算输入增量，将其计入 `mapToken_tokenAmount[token]`，再据此计算并从记录的 `base` 储备转出资产给单独指定的 `member`。所以 `token` 合约对池中自身资产余额的报告，会影响另一项已记账资产的支付；此入口未见对所选 `token` 的独立认证。另一分支中 `token` 作为记账键及输出资产本身属于操作对象用途，但不抵消前述报告被用于决定另一资产支付的事实。


<a id="e-fa97ed03e248206295cf"></a>

## BabySwap · BabySmartRouter · swapExactTokensForETHSupportingFeeOnTransferTokens

入口 ID `fa97ed03e248206295cf`。v28 将交易对和代币都解释为用户选定的业务对象；通用版沿两者进入计奖消费者的实参保留疑问，并单列结算余额问题。与另外两个改为排除的 BabySwap 入口方向相反。

**v28**

- `factories`（排除）。`factories[i]` 是请求者提供的路由选择：它传给 `getPair`，返回的 pair 再提供 reserves；结合该 pair 的余额、`path` 和 `fees[i]` 算出 `amounts[1]`，并传给 swapMining（2400），在 2402 调整方向后作为 `pair.swap` 的金额（2404）。因此 2400/2404 的金额不是 factory 自身提供的数值；factory 只间接选定本次交易所用的 pair。输入代币由请求者转入该 pair，后续输出沿该路由交付，没有显示 factory 据此裁决他人权益。虽然 routerFee 以所选 factory 是否等于配置的 `factory` 为条件（2206–2217），代码只证明该费用规则适用于相符的身份，没有证明其他 factory 路由也应承担同一费用。
- `path`（排除）。`path` 是请求参数；它给出本次交易的 input/output token（2387），用于按 pair 的余额和 reserves 计算 `amounts[0]`、`amounts[1]`（2394–2397）。后者作为本次交易的金额传给 swapMining（2400），并在 2402 调整后传入 `pair.swap`（2404）。这些用途描述并执行请求者选定的代币路由；入口要求末端为 WETH，输入则从 `msg.sender` 转入路由选定的 pair（2464–2469）。没有显示 `path` 在代表其他主体证明权益，或取得支配其资产、资格或状态的权力。

**通用版**

- `factories`（待核）。调用者选择 factories；代码用它查询 getPair，并据返回的 pair 读取储备、计算 amounts[1]，再执行 swap。这些用途可解释为选择本次交易的场所，输入资产也从发起人处转入该 pair。routerFee 仅在所选 factory 等于配置的 factory 时收费，代码未显示其他场所也有应收费用。另有一条具体的数据流：所选 factory 决定 pair，pair 数据影响 amounts[1]，该值在 swapMining 非零时被传给 swapMining.swap。未提供 swapMining 的实现，无法判断它是否据此授予奖励或资格；这是尚待核实的用途，不能据此认定 factory 已获越权。
- `path`（待核）。调用者选择 path；代码把其元素当作本次交易的输入、输出代币，用于余额与金额计算、路由以及 pair.swap。path[0] 的资产从发起人处转出，终点被限制为 WETH，随后路由器提款并向 to 发送 ETH；这些是交易对象和结算用途，并未显示 path 地址因此取得对无关资产的控制权。另有一条具体的数据流：path 元素作为 input、output，连同据此计算的 amounts[1]，被传给 swapMining.swap。缺少该消费者的实现，无法判断它是否按这些地址或金额决定奖励、资格或其他权益，故该用途待核。结算分支取路由器的 WETH 全余额；若因此涉及残留资产，属于与 path 身份关系不同的结算问题。
