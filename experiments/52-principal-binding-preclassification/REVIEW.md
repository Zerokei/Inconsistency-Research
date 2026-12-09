# `principal_binding` 第一轮 Review

状态：全部为 proposed，不是用户已确认分类。

## 定义边界

本轮把“主体绑定偏离”限定为：代码已经存在某种主体选择、身份解析、授权查询、caller-context 恢复、状态键选择或效果受益人选择，但使用了与预期角色不同的主体。核心测试是：

> 保持授权谓词和业务效果基本不变，只替换或补全其所绑定的主体，是否足以修复问题？

若必须从零增加一项 owner/caller/allowance/role 检查，本轮不直接吸收，优先留给 `enforcement`。

## 建议纳入：16 个语义 finding 家族

| Finding 家族 | 子型 | 方向 | 为什么符合主体替换测试 |
|---|---|---|---|
| Axelar M-06 | identity domain collapse | escape | 来源身份应为 `(sourceChain, remoteAddress)`，同址短路把另一域主体当作当前链已登记来源。 |
| BendDAO H-07 | effect subject binding | escape | 结算效果交给当前 caller，而既有中标权益绑定的是 `lastBidder`。 |
| TIME/ERC2771 V-1 | caller-context transport | escape | 原始 signer 在 self-delegatecall/multicall 中丢失，`_msgSender()` 改从内层可控尾部恢复主体。 |
| Ethena M-01 | guard subject binding | escape | 禁入政策检查 caller/receiver，而应约束实际份额 owner。 |
| Holograph M-01 | caller-context transport | escape | hook 的 owner context 来自用户可控 data 尾部，而不是 Holographer 可信追加的真实 caller。 |
| INIT Capital H-01 | protected-object subject binding | escape | 入口检查一个 position 的控制者，却修改 `order.initPosId` 指向的另一 position。 |
| Lens M-08 | guard subject binding | escape | Guardian 状态读取 operator/caller，而保护选择属于实际 NFT owner。 |
| Maia H-02 | identity domain collapse | escape | VirtualAccount 只以地址解析主体，遗漏 source-chain domain。 |
| Malt M-05 | cross-entry subject-key drift | escape | 质押入口用 caller 记录同区块限制，解押入口按仓位 account 读取限制。 |
| Olas H-02 | source-principal provenance | escape | token bridge 路径把已配置的期望来源原样传入校验，而没有传入本次实际远端来源。 |
| TraitForge H6 | guard subject binding | blocked | 合法调用者是 configured `allowedCaller`，实际 guard 却要求 EntropyGenerator owner。 |
| TraitForge M17 | authorization-query subject binding | blocked | `isApprovedForAll` 对 operator/msg.sender 查询，而应对真实 NFT owner 查询其对 NukeFund 的授权。 |
| Vader USDV origin family | caller-context/effect subject binding | escape | 扣款主体取 `tx.origin`，但直接 caller 决定金额和接收人；改绑为实际付款授权主体可消除问题。 |
| Vader VADER origin family | caller-context/effect subject binding | escape | 与 USDV 同根机制，但作用于另一资产。 |
| Vault H-04 | effect subject binding | escape | 已计提手续费权益属于既定受益人，实际 mint recipient 却由任意 caller 指定。 |
| Yield Router allowance | protected-object subject binding | escape | 外层 caller 控制 ROUTE 的 `src/dst`，底层 allowance 只证明 holder 授权 Router，并未把本次 subject 绑定到外层 caller。 |

Vader 两个 finding 分别出现在 `vader-h14`、`vader-m1`、`vader-m11` 三个 case 中，因此是 6 条 GT 记录、2 个语义 finding 家族。全表合计 20 条记录、16 个语义家族。

## 暂不纳入：9 条边界候选

| Finding | 当前倾向 | 暂不纳入的原因 |
|---|---|---|
| Centrifuge M-04 | enforcement | 第三方可替 receiver 领取，核心似乎是完全缺少 receiver consent，而不是现有 guard 绑定到了另一个主体。 |
| Connext H-01 | enforcement | router/payer 由 caller 指定，但修复通常需要新增 caller 代表 payer 的权限关系。 |
| LP migration `dc-bsc-0x839…` V-1 | enforcement + authorization_basis | 既缺 payer/caller 授权，也缺 pair/token 来源绑定，不宜仅以主体替换概括。 |
| NFT burn `dc-eth-0x50f…` V-1 | authorization_basis / enforcement | caller 自填两个相等地址并不能形成 owner 证明；争点是伪造依据还是错误主体来源。 |
| Gro H-03 | authorization_basis | 默认零 index 使未登记 caller 被当作已登记来源，首先是 registration/existence 证明不足。 |
| Maia H-30 | enforcement / accounting attribution | 使用 Router 暂存余额为第三方铸 LP，是否存在可替换的明确主体键仍需源码级复核。 |
| MIMO H-02 | authorization_basis | 两个默认零地址相等，核心更像 equality 在缺少 existence 时不能证明 authority。 |
| Revert Lend H-04 | enforcement | 工具已获 NFT operator 权限，但公开 execute 完全缺少外层指令发起者约束。 |
| Vader V2 H-21 | enforcement | `from/to` 由 caller 指定且底层 allowance 有效；核心是缺少 caller 对 `from` 的代表权限。 |

## 类别分离对照

以下案例不应被 `principal_binding` 吞并：

| Finding | 更可能的类别 | 分离理由 |
|---|---|---|
| RabbitHole H-01 | enforcement | minter 比较结果未落实为回滚，主体本身没有绑错。 |
| MIMO H-04 | scope_or_context | selector 授权存在，但被用于与实际 delegatecall data 不一致的执行上下文。 |
| Superposition H-02 | scope_or_context | 旧 approval 在所有权变更后未失效，属于授权生命周期越界。 |
| 伪 Visor / 假外部合约发行 | authorization_basis | 受信业务合约身份或入金凭据本身不可证明。 |
| TraitForge M8 | enforcement / blocked | 授权给合约，但缺少合法主体能够触发的执行路径。 |
| Tapioca H-19 | scope_or_context | 发行操作未限制在主链，主体和发行身份不一定发生替换。 |

## 请重点裁决的三个边界

1. 是否接受“身份域是 principal 的组成部分”。若接受，Axelar M-06 与 Maia H-02 同属 `identity_domain_collapse`；若不接受，它们会落入 `scope_or_context`。
2. 是否允许 `principal_binding` 覆盖效果受益人/受影响主体绑错，而不仅限于 guard 主体。若不允许，BendDAO、Vault 和部分 Yield/Vader 案例需要转到 enforcement。
3. “完全没有 caller→payer/owner 关系”是否视为缺失绑定，还是统一交给 enforcement。本轮采用较窄口径：只有可以通过替换或固定现有 subject expression 修复时才纳入。
