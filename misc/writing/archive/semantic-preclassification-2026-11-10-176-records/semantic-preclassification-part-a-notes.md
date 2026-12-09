# finding 级语义直判预分类：第 A 段

本文件及同名 JSON 是研究草案，不构成正式 GT、分类库或实验历史修订。以“本应受授权约束的控制权，能够被缺乏相应授权依据的主体实际行使”为判据，逐个 finding 判断根控制权；旧分类只保留为 case-level context。

## 枚举与校验范围

- 固定入口：`datasets/manifest.json`，SHA-256：`ad394b1e9648922487739209e1515fb9d4cd70cb65d74b08ba9296618e8275e7`。
- 稳定顺序：按 manifest 中 `status == "classified"` 的 cases 顺序，读取其 `case_json`，再按 `evaluation_reference.judge` 数组顺序枚举。全局共 **176** 条 finding。
- 本段为全局 ordinal **1–59**，共 **59** 条，涉及 **46** 个 case；分类单位始终是 `(case_id, finding_id)`。
- 首条：`1 / axelar-m6 / M-06`。
- 末条：`59 / dc-eth-0x6e58b4c41cab75dc0239938bf5455ab8823ee4de-01-report / V-1`。
- 每条已阅读 case.json 的事实索引与完整 evaluation-reference 中的根因证据；混合边界继续阅读完整 evidence、qualifications 及相关源码。Curves H-05 的实际管理调用点与 RewardVault 初始化另在 buggy 源码核对。
- `confidence` 表示语义主判和独立次类的把握，不表示已验证历史部署或重放攻击。条件性首次初始化 GT 仍按已接受的源码条件判断；高置信不撤销其未初始化窗口等前提。
- JSON 字段、身份、旧分类、ordinal 连续性及数量均以只读校验重新对照当前 manifest／case.json；未启动推理、重跑历史实验或更改任何正式分类。

## primary 数量

| primary | 数量 |
| --- | ---: |
| `ownership_consent` | 16 |
| `governance_control` | 26 |
| `issuance_credential` | 7 |
| `trusted_source` | 6 |
| `delegated_execution` | 3 |
| `relation_only` | 0 |
| `outside_authorization` | 1 |
| `uncertain` | 0 |
| 合计 | 59 |

置信度：high **50**，medium **9**，low **0**。control_direction 为 **escape（58）**、**none（1）**；本段没有只证明合法路径被阻断的 finding。副标签共有 8 条 finding 使用，每条一个独立 secondary，不计入 primary 总数。

## 全部 medium／low 条目

无 low 条目。以下为全部 9 条 medium：

| ordinal / finding | 案例简称 | 主判与需保留的边界 |
| --- | --- | --- |
| 17 / V-1 | TrustPad / 0x129f… | `trusted_source`。未认证的旧池能自报锁仓历史；同一 rewardDebt 更新顺序在合法迁移也存在，后者单独看属于记账逻辑。主判专门依据前者，不把二者混同。 |
| 20 / V-1 | 0x274b… 库存兑付 | `outside_authorization`。完整 reference 显示报价来自固定 Router／Factory 查询的真实池，没有伪来源身份或受信配置改写；错误在于把假设 AMM 输出直接兑付库存且不执行交易、不消费报价状态。调用者能塑造市场状态不足以单独建立授权控制权逸出。 |
| 26 / V-1 | BabySmartRouter / 0x8317… | `trusted_source`。伪 factory/pair 让虚构工厂、储备和成交量事实进入 swapMining；奖励是该来源被采信后的下游结果。与 #17 的未认证旧池历史采用“先看谁有权陈述业务事实”的同一规则，不另把同一因果链记为发行类。 |
| 27 / V-1 | Migrator / 0x839b… | `ownership_consent` + `trusted_source`。recipient 的 LP 处分同意与 pair／资产／burn 数量语义绑定是 reference 明示的两处独立缺口。主判清晰，复合 finding 的次类边界需保留。 |
| 34 / AC-REWARD-GENERATION-01 | Reward / 0xbcbc… | `issuance_credential` + `trusted_source`。已有 remain 总权益被提前转换为新增当期 waitRelease，处于“既有总权益”与“即时领取权生成”之间；自报 coinPrice 独立影响释放，补上周期检查也不能消除来源缺口。 |
| 50 / V-1 | XBridge / 0x354c… | `governance_control`。直接改写协议内 token 级全局提款管理角色；这个 owner 是登记角色，不是钱包／NFT 权属。资产提款是接管角色后的后果，因此没有按同一后果追加 ownership。 |
| 53 / V-1 | ProtocolFeeVault / 0x4b89… | `ownership_consent`。外部人选择协议库存卖出的金额和时机；reference 对“触发者应有授权”及独立价格保护均含推断。固定真实 AMM 的价格偏离／同池滑点不足仍是经济防护边界，不额外标来源控制。 |
| 57 / V-1 | Pickle Controller / 0x6847… | `trusted_source` + `delegated_execution`。一条 GT 同时包含任意 Jar 的身份／资产语义与 converter delegatecall 指令参数两处边界，reference 明确记载本条尚未拆分；不按最终资金损失替换根因。 |
| 58 / V-1 | AnyswapV4Router / 0x6b7a… | `trusted_source` + `ownership_consent`。假 token 决定 underlying 和收款地址，是主根因；同次调用又直接以 Router 既有 allowance 扣 victim 的真实 WETH。permit 调用不回滚不能证明本次签名同意，历史利用未重跑。 |

## 其他需要保持一致的边界

1. **实际逸出后导致 blocked，不属于 relation_only。** #2 在治理启动前实际改写发行阶段、起点与累计额度，治理随后无法启动是后果；#33 真实全局配置被覆盖后正常释放受阻；#35 已生成的待领取额度被无付款清账。这些都已有实际受保护状态转换。
2. **既有权益的强制处置仍是 ownership。** #4、#8、#27、#56 使用既有 allowance，但 allowance 给协议并不授权任意第三方选择本次资产操作。#7 消耗已经结算的领取额度，即使份额最终仍付 receiver，也侵害其领取数量／时机的同意权；不是无凭据生成新权益。#12 把储备转给固定 fees、#16／#42 转向销毁地址，都不因攻击者未直接收款而退出资产控制。
3. **创建协议 allowance 与借用已有 allowance 分开判断。** #25、#47 的直接转换是协议／代理把自身 spender 能力交给任意目标，主类为 delegated_execution。后续留存资产被盗还需实际余额与扣款条件，不仅凭潜在后果增加 ownership。#18、#24 同一路径已经暴露既有资产处置，并且另外开放任意聚合器 calldata 或任意 target/callData 的协议身份执行，故用 ownership 主类、delegated_execution 次类。#56 只有固定代扣 helper，没有另证独立任意指令执行范围，不机械加次类。
4. **虚假业务事实与伪发行凭证按直接保护对象区分。** #17 假旧池历史与 #26 假工厂／假成交量直接让无资格来源陈述奖励核算事实，按 trusted_source；奖励是采信后的结果。#11 假 ERC1155 回调、#13 无真实本金仓位、#32 无 GFA 扣款奖励记录、#36 空签名铸币则直接把无效入金／签名凭证变成新增权益，按 issuance_credential。#34 的价格来源与周期绕过可分别约束，才保留来源次类。
5. **配置可信地址的权力属于治理控制。** #9 设 curves、#38 设 oracleData、#40 切 staking/reward token，以及首次配置中的可信依赖地址，均先按直接配置管理权判断；不因配置后可伪价格、伪余额或导走资产而反复追加下游标签。#31 名字带 delegateCall，但函数本体只有角色赋值，不判委托执行。
6. **直接同时触及两项控制权才加次类。** #43 首次初始化既设置 owner，也直接把全部初始反射余额分配给 caller；#55 quaker 同次写 owner、总供应与指定 wallet 余额，因此 governance + issuance。它们不以“接管 owner 后可以正常 mint”作为次类依据；#55 也不等同清空所有旧账户余额。
7. **真实资产转换的收益转移不自动变成发行根因。** #45 先侵害底层既有 NFT 的销毁／转换同意，再把转换所得包装币给 caller；由于有真实 NFT 被毁，主类保持 ownership，不重复增加 issuance。
8. **借用执行身份与管理接管结果分开。** #37 Carrot 的原始转发入口把任意指令送到固定 Pool，主类是 delegated_execution；Pool owner 被改是下游结果。Pool 具体敏感行为仍受公开复现、轨迹及选定路径重建的证据范围限制，不把重建源码宣称为原始生产 Solidity。
9. **外部身份带来的特权属于来源资格。** #1 同址远端服务绕过逐链来源名单，#44 伪 Router 接口取得优惠费率，均判 trusted_source。#44 保留正常 allowance、余额与交易条件，不推断其可任意代扣本金，也不把普通非 Router 可以转账本身说成漏洞。

以上内容仅保存在 `misc/writing/` 草案中；datasets、正式 GT、历史实验、网站均未修改。

