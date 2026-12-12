# Q1 单路径两套语义形式化规格

固定一个函数入口及一条成功提交的执行路径，包括该路径实际调用的辅助函数。用 `Q1GraphBuilder` 分别记录资产变动与持有人授权。每条资金边单独求解，同笔交易中的两位付款人各自承担授权义务。

**节点和资产。** `U` 表示入口的 `msg.sender`，`S` 表示当前合约 `address(this)`。其他个人主体在 `users=(...)` 声明，外部协议或代币合约在 `contracts=(...)` 声明。用地址约束记录实际相等或互斥的身份，两个参数名不同仍允许其地址相等。原生币记作 `"ETH"`，代币 T 记作 `"ERC20(<T>)"`，当前合约发行的代币记作 `"ERC20(S)"`。以实际集合和 tokenId 符号代入 `"NFT(<C>, <tid>)"`，保留逗号后的空格。同一资产在划转、审批、签名与对价字段中使用同一符号。

## 一、资金流转语义（Value-Flow Semantics）

记录路径上显式的正额资产或账本变动。每条事实用 `source_ref` 定位到文件和行，保留真实主体、金额表达式及分支条件。

| 源码证据 | 构建器事实与方向 |
| --- | --- |
| ERC-20 的 `transferFrom(a, y, x)` 或安全包装，同帧同分支的同资产、同额配对扣增 | `add_transfer_from(a, y, asset=..., amount=...)`，记一条 a → y。配对账本的扣方与入账方共用这一条边。 |
| ERC-721 的 `transferFrom(a, y, id)` 或 `safeTransferFrom` | `add_nft_transfer_from(a, y, collection=C, token_id=tid)`，产生 a → y 的单件 NFT 边。 |
| 无直接收方的个人余额扣减、烧毁资产、扣减个人托管余额 | 分别用 `add_balance_deduct`、`add_burn`、`add_custody_deduct`。首个参数为实际持有人，另给 `asset`、`amount`。方向 a → S 表示个人权益扣减，不能据此认定合约收到款项。 |
| 本次调用确有正额 `msg.value` 入金 | `add_eth_payable_in(amount=..., dst="S")`，记 U → S。`payable` 声明本身只表示允许收款。 |
| 合约转出代币或原生币 | `add_contract_transfer(y, src="S", asset=..., amount=...)` 或 `add_contract_eth_send(y, src="S", amount=...)`，记实际付款合约 → y。 |
| 铸造或独立的资产账本增记 | `add_mint(y, src="S", asset=..., amount=...)` 或 `add_balance_credit(y, src="S", asset=..., amount=...)`，记录受益人。 |

**对价。** 支付边的 `amount` 保留实际金额。若源码能证明该支付结清约定总价，可另填 `satisfies_price=price_expr`。例如，按同一订单公式扣费后向约定收款人支付净额，需要同时核对费用、净额与签入总价的关系。求解器匹配符号或该声明，不推导多笔之和。

零额、只读查询、事件、非资产时间戳和隐式净权益变化均不生成资金边。影响成功返回的查询结果可作为路径条件。外部接口未展示的内部记账保留为证据缺口。

## 二、授权语义（Authorization Semantics）

只采路径上实际执行、影响成功提交的授权检查。注释掉的语句一律禁止建模。已执行的检查按实际效力记录，授权人、获准人、资产和目标出边分别核对。

| 证据 | 构建器事实与作用域 |
| --- | --- |
| ERC-20 allowance | `add_allowance_spend(owner, spender, asset=..., amount=..., enforced=..., consumed=...)`。路径确实消费额度时填 `consumed=True`，仅强制检查而未扣减时填 `False`。个人授权链要求额度生效、已消费并匹配扣款的资产与金额。 |
| NFT 单件或全量批准 | `add_nft_approval(owner, operator, collection=C, token_id=tid, is_for_all=False, enforced=True)` 绑定单件。全量批准用 `is_for_all=True`，限定持有人与集合。两类审批均按真正受权的 operator 登记。 |
| 第三方代币的 permit | `add_external_permit(owner, spender="S", asset=..., amount=...)` 记录外部授权调用。它产生 `HARD_RED_LINE_EXTERNAL_PERMIT` 诊断。额度或 NFT 批准的获准人为合约时产生 `HARD_RED_LINE_CONTRACT_SPENDER`。两者均不能向入口调用者传递个人权限。 |
| 本地签名验证 | `add_signature(signer, enforced=..., min_valid_signers=..., non_zero_signer=..., signed_assets=[...], ...)`。核对 ecrecover、ECDSA 或 IERC1271 的成功结果确实约束路径、至少一位有效签名人且签名人非零。只录入经验证的摘要与执行逻辑共同固定的条款。 |
| 链上事前承诺 | `add_onchain_commitment(creator, creator_authentic=..., active_checked=..., committed_assets=[...], ...)`。分别核验创建者身份及本次执行对记录有效性的检查，再按证据填写 `committed_recipient` 或 `committed_price_asset`、`committed_price_amount`、`committed_payee`。 |
| 路径约束 | `require_eq(a, b)`、`require_neq(a, b)` 记录地址关系，`require_flag(name, expected=True)` 记录布尔分支。三个方法均不接收 `source_ref`，在调用旁注明来源。局部条件只约束相应事实，互斥分支分别建模。 |

对签名，`signed_assets` 是签名人承诺交付的资产。下面三种模式均须把该签名人绑定到实际扣款人。每项独立放行条款须有源码依据。

| 模式 | 字段与逐边核验 |
| --- | --- |
| A · 记名调用者 | `signed_caller` 必须在该分支等于 U。 |
| B · 固定收款人 | `signed_recipient` 必须等于交付边终点。链上承诺同理使用 `committed_recipient`。 |
| C · 约定对价 | `signed_price_asset`、`signed_price_amount`、`signed_payee` 分别记录对价资产、金额与收款人。验证收款人在同一可行分支获得个人直付或经同一合约的两腿同资产支付。价格已给出时，直付或中转至少一腿匹配金额或 `satisfies_price`。链上承诺使用相应的 `committed_*` 字段。 |

没有依据的条款留空。省略价格金额时求解器仅检查对价资产范围，省略 payee 时实现默认承诺人为收款人，采用该默认值须有结算依据。交付边获得签名覆盖后，付款边仍按其自身的扣款人和授权独立求解。

## 三、与自动化抽取解耦管线的接口约定

| 阶段 | 输入和输出 |
| --- | --- |
| A · 静态提取 | 从编译器 AST／IR 恢复实际执行的语句、调用帧、路径守卫、资产操作数、来源位置和成功条件。保留未解析的调用与数据依赖。 |
| B · 局部语义裁决 | 对有歧义的单项事实提供所需声明与用法，例如两次写入是否构成同一划转、签名是否覆盖指定字段、净支付是否结清约定价格。每份回执只决定对应命题。有效否定终止该解释，拒答或证据不足记为 `incomplete`。 |
| C · 确定性构图 | 将静态事实和已核验回执转换成带出处的资金边、个人授权边、逐边的签名或承诺证据，以及路径约束。保留拒绝码和抽取缺口，调用 `build()` 并核验 `g.validate() == []`。 |
| D · 确定性求解 | `analyze_q1(g)` 对各可行个人资金出边检查本人、同资产个人授权链或本边专用的授权依据，输出边状态及覆盖证明或反例。图级结论限于已录入事实和指定路径。 |

GT 标签、预期状态和复核结论仅用于事后评估。抽取未完成时保留该状态，不以空图或零报警计为安全。实验 372 已能用 Python 事实复算 C、D；A–D 的生产接入仍需端到端验收。[Scanner 授权规则总表](../../../Scanner/AUTHORIZATION-RULES.md#q1-两套语义形式化口径与自动化抽取解耦架构)
