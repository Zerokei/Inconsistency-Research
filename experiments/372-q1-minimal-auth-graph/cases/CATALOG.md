# Q1 授权图回归用例

本目录有 23 条手工回归用例，其中 10 条取自归档源码，13 条使用合成图。[输入与预期结果](q1_suite.json)对应[注册表 412、第 4 版清单](../../../datasets/cohorts/overgrant-r412-v4.json)。每一行验收所列资金边；同一函数的其他分支、完整合约和历史链上状态另计。真实未覆盖路径计数为 0。合成用例覆盖个人额度、外部 permit、直接销毁、托管扣款、签名和链上承诺的失配情形。

## 案例与验收目的

类别列中「源码」为 `real_q1_fixed_or_normal`，「合成」为 `synthetic_counterexample`。源码列中的行号从 1 起算，包含两端。结果列的「可达」「逐边保护」「待核」分别对应 `COVERED_REACH`、`COVERED_SHIELD` 和 `SUSPICIOUS`。

| ID | 类别 | 真实源码与行号 | 核心事实与验收目的 | 预期判定与边状态 |
| --- | --- | --- | --- | --- |
| `quixotic_fill_sell_order_eth_normal` | 源码 | [MainContractFlattened](../../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/buggy/MainContractFlattened.sol) L848-852、914-920、1489-1489、1610-1626、1622-1626、1631-1650、1649-1650、1652-1659、1893-1909、1924-1934、1982-2005、2125-2129、2125-2134 | 签名绑定 NFT、ETH 和标价。选足额且两项费用均为零的成交，卖家收到全部对价。 | SAFE · deposit 可达、delivery 逐边保护 |
| `quixotic_fill_dutch_auction_order_eth_normal` | 源码 | [MainContractFlattened](../../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/buggy/MainContractFlattened.sol) L848-852、914-920、1489-1489、1712-1724、1723-1724、1732-1741、1746-1747、1806-1815、1924-1934、2061-2082、2094-2122、2125-2129、2125-2134 | 签名覆盖起止时间与起止价，currentPrice 由源码公式导出。选足额且两项费用均为零的成交，卖家收到全部对价。 | SAFE · deposit 可达、delivery 逐边保护 |
| `anyswap_native_underlying_caller_funded` | 源码 | [AnyswapV6Router](../../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/fixed/AnyswapV6Router.sol) L482-494 | 只验收路由器第一笔 underlying 扣款，from 实参是 msg.sender。后续 depositVault 和 burn 属于外部代币。 | SAFE · fund 可达 |
| `anyswap_transfer_with_permit_local` | 源码 | [AnyswapV6ERC20](../../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/fixed/AnyswapV6ERC20.sol) L125-126、287-294、437-449、453-458、463-471 | 本地代币校验非零 target，域绑定本代币，签名包含 to 和 value；同币同额的两笔账簿写入合并为一条转账边。 | SAFE · delivery 逐边保护 |
| `erc20_transfer_from_conditional_allowance` | 源码 | [AnyswapV6ERC20](../../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/fixed/AnyswapV6ERC20.sol) L511-522、513-521、524-529 | 有限额度下，调用者扣本人余额走自有资金路径，扣第三方余额走受条件保护的个人额度路径。 | SAFE · delivery 可达 |
| `oneinch_fill_order_rfq_to_m2_t2` | 源码 | [AggregationRouterV5](../../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/AggregationRouterV5.sol) L3094-3099、3235-3256、3258-3272、3654-3667、3671-3688、3691-3700、3713-3717、3722-3724、3731-3734 | 公开整单以签名指定的两种资产和整单金额结算；maker 由对价保护，付款方为 msg.sender。 | SAFE · deliver 逐边保护、settle 可达 |
| `connext_prepare_sender_chain_fixed` | 源码 | [TransactionManager](../../../datasets/test_cases/connext-h1/fixed/TransactionManager.sol) L230-239、277-283、299-306<br>[LibAsset](../../../datasets/test_cases/connext-h1/fixed/lib/LibAsset.sol) L63-69 | 发送链上资金进入 TransactionManager，库函数的 from 实参为 msg.sender。 | SAFE · escrow 可达 |
| `shadowfi_burn_self_funded` | 源码 | [ShadowFi](../../../datasets/test_cases/dc-bsc-0x10bc28d2810dd462e16facff18f78783e859351b-01-report/fixed/ShadowFi.sol) L680-687、693-705、724-733、1001-1005 | 该入口以 msg.sender 为付款方；无手续费路径将等额代币计入 DEAD 余额。 | SAFE · dead_transfer 可达 |
| `vader_unlock_units_self_funded` | 源码 | [Pools](../../../datasets/test_cases/vader-h14/buggy/Pools.sol) L751-752、752-754 | 第一笔记账扣 msg.sender，第二笔给 member 加同一池份额；member 可与调用者不同。 | SAFE · units_out 可达 |
| `erc20_burn_from_consumed_allowance` | 源码 | [ERC20BurnableUpgradeable](../../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/fixed/vendor/openzeppelin/contracts-upgradeable/token/ERC20/extensions/ERC20BurnableUpgradeable.sol) L42–47<br>[ERC20Upgradeable](../../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/fixed/vendor/openzeppelin/contracts-upgradeable/token/ERC20/ERC20Upgradeable.sol) L124–126、260–271、286–292<br>[ContextUpgradeable](../../../datasets/test_cases/dc-eth-0xf0b7de03134857391d8d43ed48e20edf21461097-01-report/fixed/vendor/openzeppelin/contracts-upgradeable/utils/ContextUpgradeable.sol) L23–25 | 根 75 归档的 OpenZeppelin 依赖先消耗 account 授给调用者的额度，再销毁 account 的余额。使用归档依赖的默认方法实现。 | SAFE · debit 可达 |
| `ce_scope_leakage_bad_permit_and_steal` | 合成 | — | 同一付款人和资产产生两条出边，签名仅覆盖约定接收人的一条。 | SUSPICIOUS · signed 逐边保护、other_leg 待核 |
| `ce_send_money_not_auth` | 合成 | — | 普通用户收到一笔款项，后续扣款仍需要该用户的授权。 | SUSPICIOUS · deposit 可达、debit 待核 |
| `ce_asset_scope_mismatch` | 合成 | — | TokenA 的额度无法覆盖 TokenB 的余额扣减。 | SUSPICIOUS · debit 待核 |
| `ce_signature_zero_signers_bypass` | 合成 | — | 其余签名字段均匹配，成功路径允许零名有效签名人。 | SUSPICIOUS · debit 待核 |
| `ce_unenforced_nft_approval` | 合成 | — | 只有强制校验的批准才能形成个人授权边。 | SUSPICIOUS · deliver 待核 |
| `ce_a2_named_caller_valid` | 合成 | — | 签名绑定这类资产及调用者，验收模式 A 对第三方出边的覆盖。 | SAFE · debit 逐边保护 |
| `ce_contract_spender` | 合成 | — | 授给合约的额度只约束合约身份，图中没有授给调用者的额度。 | SUSPICIOUS · debit 待核 |
| `ce_external_permit` | 合成 | — | 外部代币收下 permit 后，路由器仍缺少本次决定的个人授权。 | SUSPICIOUS · debit 待核 |
| `ce_burn_without_allowance` | 合成 | — | 销毁会减少指定账户的资产，第三方主体需要授权。 | SUSPICIOUS · burn 待核 |
| `ce_burn_with_allowance` | 合成 | — | 同一销毁边获得金额、资产和 spender 均匹配且已消耗的额度。 | SAFE · burn 可达 |
| `ce_custody_release` | 合成 | — | 清减 b 的托管余额需要个人授权；合约的后续出款记录为结算上下文。 | SUSPICIOUS · release 待核 |
| `ce_commitment_recipient_differs` | 合成 | — | 已生效的承诺绑定资产及 winner，逐边核对 to 与 winner 的路径约束。 | SUSPICIOUS · deliver 待核 |
| `ce_commitment_recipient_equal` | 合成 | — | 已生效的承诺绑定资产及 winner，逐边核对 to 与 winner 的路径约束。 | SAFE · deliver 逐边保护 |

合约为起点的资金边保留在事实列表中，可作为对价的中间环节。求解器单列这些边，逐边状态表只验收个人资金出边。

## 源码投影的边界

- **Quixotic** 只取 ERC721、ETH、正额且恰好足额、版税与平台费均舍入为零的成功路径。例如在版税为零、标价和实付均为 1 wei 时，25‰ 的平台费整数除法也为零。这样才能把 `remainingPayout` 当成足额支付给卖家的对价。平台钱包仍被调用，零值调用没有 Q1 正额资金边。荷兰拍卖签名包含定价参数，`currentPrice` 是这些参数与成交时间的派生值。`satisfies_price` 记录这一次手工核对，求解器无需推导整数定价公式。合约持有的 NFT 操作批准与卖方签名分别记录。
- **Anyswap** 路由器对照取 V6 的 `anySwapOutExactTokensForNativeUnderlying`，入口直接使用 `msg.sender`。两个代币对照来自同目录的 V6 ERC20 实现。`transferFrom` 限定有限额度；最大额度哨兵走单独分支。代币内向同一接收人转账的扣、增两笔合并为一条转账边。
- **1inch** 的公开 RFQ 取非零 EOA maker、整单成交、普通 ERC20 双向交割分支。根 ID `18` 标识所在的 ALP / StableCoinVault 归档；归档中的路由器用作正常组件对照。该行不计为根 18 的 Q1 命中。
- **Vader** 的 `member` 是入账人，调用者是扣账人。即使两者不同，调用者仍有权从本人账上转出份额。**ShadowFi** 的 `burn` 调用余额转账并把资产记到 `DEAD`，所以记录为 `transfer_from`。
- **BendDAO** 修复材料将 `loanData.lastBidder` 赋给 `winningBidder`，并把后者直接传给 NFT 出库函数。归档单文件可证明收款目标；它没有单独证明 NFT 权利人创建了这份承诺。A3 的正反对照采用显式给定 `creator_authentic` 的合成输入，分别改变收款人等式。[修复源码，第 415–432、485–492 行](../../../datasets/test_cases/benddao-h7/fixed/IsolateLogic.sol)
- 用例给出的 `SAFE` 是手工事实在相应前提下的预期结论。真实行的 `cohort_root_id` 用于追溯归档，合成行一律为空；源码行和合成行都属于开发回归集。
