# Finding 级语义直判预分类：第 C 段

本文件与 `semantic-preclassification-part-c.json` 是研究草案，仅描述语义预分类，不修改正式 GT、用户分类库、数据集、实验历史或网站。判断单位始终是 `(case_id, finding_id)`；`old_categories` 仅复制该 case 当前标签作为上下文，不表示每条 finding 都适用全部旧标签。语义依据为“缺乏相应授权依据的主体，实际行使本应受限的控制权”，primary 按根控制权选择。

## 枚举与完整性

- 枚举顺序：读取 `datasets/manifest.json` 的 `cases` 原顺序，仅纳入 `status == "classified"`；对其 `case_json` 中 `evaluation_reference.judge` 按数组原顺序全局从 1 计数。
- 全库枚举结果：120 个 classified cases、176 条 findings。
- 本段起点：119，`rabbithole-h1 / H-01`。
- 本段终点：176，`yield-m7 / AC-ROUTER-ALLOWANCE-01`。
- 本段共 58 条，ordinal 连续为 119–176，覆盖 23 个 case，`(case_id, finding_id)` 无重复。
- 源清单 `datasets/manifest.json` SHA-256：`ad394b1e9648922487739209e1515fb9d4cd70cb65d74b08ba9296618e8275e7`。
- 旧分类 `datasets/ac_categories.json` SHA-256：`c539536be488460b4491c670949c04c90bcb207beeeda8ce7b21146349dc24bd`。
- 已逐项读取所涉完整 `assets/evaluation-reference.json` 的描述、限定条件与源码证据；跨 case 相同的 Vader finding 另核对描述哈希及 source_scope 源码哈希，仍分别保存三份稳定身份。
- 本段 JSON 可解析；已检查每条均含要求的 14 个字段、枚举值合法、`secondary` 为数组且不重复 primary、顺序与原始 judge 一致。

## 数量

| primary | finding 数量 |
| --- | ---: |
| ownership_consent | 15 |
| governance_control | 33 |
| issuance_credential | 2 |
| trusted_source | 0 |
| delegated_execution | 1 |
| relation_only | 4 |
| outside_authorization | 3 |
| uncertain | 0 |
| 合计 | 58 |

`secondary`：158 的 `trusted_source`、176 的 `delegated_execution`，各 1 条；secondary 不额外计入 58 条的 primary 分母。`control_direction`：escape 51、blocked 4、none 3、uncertain 0。`confidence`：high 54、medium 4、low 0。confidence 描述语义判断证据的清晰程度，不是实际部署存在、历史攻击成功或损失数额的确认。

## 全部 medium / low

没有 low。四条 medium 如下，最终仍保留明确的 primary，供后续人工复核：

| ordinal / finding | 预分类 | 边界说明 |
| --- | --- | --- |
| 122 `rubicon-m31 / M-31` | delegated_execution / escape | `RubiconMarket.sol:1235` 的注释明确说 matchingEnabled 时四参数 offer 仅可供 authorized contracts；普通 caller 却能执行该非撮合能力并 insert。根控制权取“特殊执行路径的主体资格”，而不是调用者自己资产的权属，也不把依赖集成的报价后果直接当来源认证根因。该能力与一般业务流程一致性的界限仍需统一定义。 |
| 124 `salty-h1 / H1` | outside_authorization / none | `Upkeep.sol:990` 的 release 本来就公开且 beneficiary 固定，`step11` 在 1362 行起只按新读出的 releasable 转出，遗漏已经释放到账的余额。本段把它视为会计完整性问题：没有证据表明公开触发释放的时点本应由团队另行授权；不因资金滞留这一后果自动推断资产授权逸出。 |
| 170 `vader-v2-m21 / M-21` | ownership_consent / escape | `BasePoolV2.sol:5627` 把未记账正差额直接转给 caller，按用户确认的受控救援目标，普通 caller 越过了既有资产处置同意。但授权预期依赖原报告/用户确认约定，源码本身不能说明每笔差额的产权；选 ownership 而非 governance，是因为被控制的是既有资产的归属处置，不是协议配置。 |
| 175 `yield-m7 / M-07` | governance_control / escape | `JoinFactory.sol:2125` 的公开 createJoin 抢占唯一 CREATE2 地址并把新 Join 的 ROOT 给 caller，阻断 3559 行起受 auth 保护的 Wand.addAsset。选治理首次部署/角色配置控制，不仅按最终交易回滚放入 relation_only；该 Join 尚未获协议登记，不能扩大为接管现有资产。 |

## 其他边界与一致性决定

- **119 与 120，RabbitHole**：失效的 onlyMinter 直接让非 minter 发行 Receipt/Tickets，归 issuance_credential；独立的初始化抢占建立 owner 和关键配置，归 governance_control。不能因同案旧标签而整案同分。
- **121、169、176，受托工具与 allowance**：NFT/代币对工具、池或 Router 的授权不等于允许任意外层 caller 处置该持有人的资产，三条 primary 均为 ownership_consent。176 还存在任意 calldata 由 Router 身份执行这一可定位的执行范围缺口，因此单独给 delegated_execution secondary；121 与 169 未把同一资产授权链重复记作第二项控制权。
- **125、126，Spartan**：领取资产给本人也可以未经同意改变其既有领取权、权重或锁定状态，故归 ownership_consent。126 攻击者花费自己的代存资金并不授权其重锁他人的已有资产，亦不把权重变化自动扩展为治理接管。
- **127 与 172，共享实现/库本体**：第三方先取得实现本体初始配置或多签管理权，primary 为 governance_control；delegatecall、销毁及依赖钱包/clone 停止执行是后续后果。严格保留未初始化前提、实际依赖关系，以及历史 SELFDESTRUCT 语义限制，不把它们泛化为 EIP-6780 后删除既有代码的现行结论。
- **128，Stader M11**：公开分红按既定比例和固定目标执行，settleFunds 仍受 nodeRegistry 认证；先分红后结算改变的是历史奖励/罚款口径，归 outside_authorization，而非第三方获得罚款结算执行权。
- **130，Tapioca H-19**：非主链 participate 实际发行本应由 HOST_CHAIN_ID 唯一分配的新仓位编号，归 issuance_credential / escape。主链 mint 被阻断是后果；endpoint、trusted remote 校验仍成立，不给 trusted_source。
- **131、133、173**：合法 NFT 调用者身份不匹配、owner 合约无转发入口、Controller 缺对应业务入口，均为 relation_only / blocked。不存在反向证明未经授权者已行使相应管理权。
- **134，Unlock M-08**：尽管最终表现是 setLockTemplate 回滚，第三方已经消费并设定了治理模板依赖的一次性初始化状态，所以归 governance_control / escape。135 是独立的 Unlock 业务 owner 首次配置抢占；标准 deployProxy 原子初始化的限制证据照常保留，不把实现初始化等同代理接管。
- **137–146、148–157、159–168，Vader 重复登记**：三案各包含八条 init 配置 finding 和两条 transferTo origin finding。reference revision 均为 6，对应每种 finding 的描述哈希与 source_scope 源码哈希一致；源码 SHA-256 均以 `d85192a8a19c` 开头。八种 init 一律根据各自写入的依赖配置判 governance_control；两种 transferTo 依据受害者交易中的中间合约可无 allowance 扣款判 ownership_consent。每条仍以自身 case_id/finding_id 独立保留，未去重或合并。Factory 后续任意铸造是错误建立 POOLS 身份的结果，不另给 issuance secondary。
- **147，Vader M-01**：调用者处理自己的份额，缺失的是 Router 的 IL 保护补偿和存入记录更新；两个入口的差异不在授权主体、可达资格或控制范围，故按与 124 Salty、128 Stader 相同的会计/结算口径归 outside_authorization / none。不能仅因存在 pair function 就放进 relation_only；后者保留给授权约束、合法主体或合法执行路径本身的不一致。底层退出本身可成功，不写 blocked，也不把独立的 tx.origin 钓鱼 finding 混入本条。
- **158，Vader M-11**：未授权修改 anchor 清单是 governance_control primary；同一来源重复登记获取多个独立席位，构成可分别修复的来源身份/权重绑定缺口，给 trusted_source secondary。不是因为价格可能造成损失就附加标签。
- **171，Vault H-04**：`_yieldFeeTotalSupply` 是既有应计手续费权益，任意 recipient 改向侵害的是配置受益人的领取权，因此按 ownership_consent，而不因兑现时调用 _mint 就归 issuance。
- **174，Yaxis M-13**：strategist 身份真实，但对已被治理撤销许可 vault 的策略增删不再有目标授权，实际发生治理管理范围逸出；不放进仅描述函数间检查差异的 relation_only。

## GT 表述/示例待复核：132 traitforge-m17 / M17

正式 reference 描述举例称：Alice 把“单 token 销毁权授予 NukeFund”，并把 Bob 设为全局操作人；Bob 因 `isApprovedForAll(Bob, NukeFund)` 为假而被拒绝。但登记源码 `datasets/test_cases/traitforge-m17/buggy/NukeFund.sol:4038` 的第二项是：

```solidity
nftContract.getApproved(tokenId) == address(this) ||
  nftContract.isApprovedForAll(msg.sender, address(this))
```

若第一项确为 true，第二项即使为 false，整个 OR 也应通过；因此该示例无法支持其声称的拒绝。源码中的“以 msg.sender 而非真实 owner 查询全局授权”仍可直接核实：在真实 owner 对 NukeFund 给全局授权、操作人另有 NFT 操作资格而单 token approved 并非 NukeFund 的授权组合中，会漏掉 owner 的全局授权。这一说明只解释预分类为何维持 relation_only / blocked，并不替换正式 reference 的示例或确认新事实。

处理状态：保留现有 finding 身份、正式 GT 和源码原样；在正式分类决定前，应先澄清原 reference 示例及其依据。JSON rationale 明确指出此证据问题，未把有冲突的示例当作已成立的具体执行链。

