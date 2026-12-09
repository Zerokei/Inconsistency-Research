# 实验 245 · 从经济操作授权复核 Scanner 未覆盖的 44 个 GT

**4 项可以直接用现行授权义务解释，其中 3 项属 E3，1 项属 E2。** 另有 5 项可以从现有效果切入，判中登记根因还须证明额外的主体归属或准入政策。最值得单独验证的新义务是第三方能否处分他人的既有仓位，共 4 项线索，其中 Maple 依赖还款政策。

分母取发布 Scanner 的 registry_version 247，在 171 个去重根因中筛出所有 Detector 均无 TP 或 Other_TP 的 44 项。工作树为 registry 252，本次按冻结的 247 清单核验 80 个登记源码文件的 SHA-256。三名 GPT-6.2 Sol 子代理各审不重叠的 15、15、14 个 GT，主代理复核边界与冻结运行记录。审查可见 GT，未运行新的 Taint。发布覆盖仍为 127/171。[样本清单](manifest.json) · [44 项裁决及源码行号](review.json) · [E 组选版](../238-economic-taint-budget-replay/v1/RELEASE.md)

## 直接适用的四项

| GT | 待验证的授权关系 | 已核实的检测阶段 |
|---|---|---|
| #35 BGeoToken，E3 | 对指定账户增发之前，是否取得发行批准？签名数组可全空，成员核验循环此时返回真。 | 正确的 `mint` 和余额增记入队。局部源码片段含铸币、签名修饰器、长度检查与签名者核验。[发行授权](../../datasets/test_cases/dc-bsc-0xc342774492b54ce5f8ac662113ed702fc1b34972-01-report/buggy/MainContractFlattened.sol#L1205) |
| #168 PoolTogether，E3 | 协议为配置的接收人累计手续费。额度限制数量，谁有权改变实际受益人？ | `mintYieldFee` 入队，识别出向参数接收人铸份额。冻结前端生成 Vault 全文件上下文时在处理文件级自由函数处抛出 TypeError。另有 owner 控制的收款人设置和费用归属说明，终审需取到该独立政策。[兑现入口](../../datasets/test_cases/vault-h4/buggy/Vault.sol#L12606) · [收款人设置](../../datasets/test_cases/vault-h4/buggy/Vault.sol#L12916) · [归属说明](../../datasets/test_cases/vault-h4/buggy/Vault.sol#L13061) |
| #11 TSURUWrapper，E3 | 包装币发行量是否有受信 ERC1155 回调证明的入金？受信来源提前返回，其他来源仍能进入铸币分支。 | 原版只选到两个额度相关入口，漏掉目标回调。底层用零地址作源地址调用共享 `_update` 铸币，该 helper 也实现转账；提取器按整个 helper 检查同账本扣减并抑制增记。需识别该调用对应的发行分支。[回调](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1833) · [共享更新](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1619) · [效果过滤](../215-entitlement-credit/detector.cjs#L58) |
| Anyswap AC-PERMIT-ORDER-01，E2 | 付款人给 Router 的 permit 是否也授权了本笔跨链指令中的收款人等业务参数？源链已扣款，远端结算仍有条件。 | 旧版 89 回执在 GT 补录后获 Other_TP。234 的同一入口为 `no_candidate`。本次定向复放加入 224 固定编码规则仍得 0 条。[源链入口](../../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/buggy/MainContractFlattened.sol#L483) · [GT 准入和原答](../../misc/dataset-workbench/GT_ADDITIONS.md#L30) · [定向结果](order-probes.json) |

## 五项需要额外证据的重叠

| GT | 现有 E 组能看到什么 | 同根因判定的边界 |
|---|---|---|
| #23 Chainge，E2 | 业务合约可作为 spender。普通入金由调用者自己支付。 | GT 所指代扣发生在另一笔受托动态调用中，须定位其实际付款人和执行者。234 将其列作边界，定向静态回放为 0 条。 |
| #44 P404Token，E3 | 外部 NFT 销毁成功后向发起人铸包装币。 | 须核实底层 NFT 的销毁条件、持有人的处分授权和增记受益人。档案只给出底层 burn 接口。原版漏掉目标 transfer，另一个 transferFrom 的额度候选与本根因无关。 |
| #68 TIME，E1 | 多文件 IR 诊断能在独立 burn 中找到扣减。 | 从 multicall 只能追到未解析的调用。只有把转发器验证的主体与内层扣款使用的有效主体联系起来，才对应登记根因。[定向诊断](debit-probes.json) |
| #90 JPEG’d，E3 | deposit 与 depositAll 的份额增记均入队；调用者足额出资，份额归本人。 | 政策另限制哪些合约可存款。须验证该准入规则适用于此入口及构造期身份识别的缺口。[资格政策](../../datasets/test_cases/jpegd-m9/buggy/YVault.sol#L996) |
| #114 Olas，E3 | 异常回调与正常消息入口都选中同一处对协议代币的 approve。 | 需证明谁能发出本次奖励指令。正常入口读取消息的实际 L1 发起人，异常入口把配置的预期来源填入校验。正常入口的正文未进入异常入口的局部片段。[两条入口](../../datasets/test_cases/olas-h2/buggy/GnosisTargetDispenserL2.sol#L658) |

## 可独立验证的扩展 · 既有仓位处分授权

设调用前已存在仓位 R，权利人为 H。入口允许 C 直接或间接选中 R。若成功执行会改变 H 对**原有仓位**的提款条件、债权条款或结算状态，就核对 H 对 C 的授权，或寻找允许任何人在该状态下代办的独立政策。静态证据需要连起写入前的仓位与后续消费该字段的业务操作。只给新增资金单独建仓、协议明示的公开结算及获准清算均可作合法对照。

| GT | 对原有权利的实际改变 | 最有判别力的证据 |
|---|---|---|
| #85 Gondi H‑01 | 合并出借人的分层债权，以新记录替换旧记录。 | 接口要求分层所有者发起；实现只核对各层 lender 相同。[合并入口](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L389) |
| #110 Munchables | 第三方代存时重设受益人已有本金的解锁时间。 | 即使本次新增量为零，之后提款读取的时间也可被改变。[仓位更新](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2814) |
| #123 Spartan | 第三方触发成员领取，改变未领取余额和关联权重。 | LP 只付给成员本人。仍须核对谁能决定其领取时点，单人领取入口提供了主体参照。[领取入口](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L631) · [剩余权益](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L240) |
| #105 Maple，条件项 | 从借款人已可提取余额中还款，增加贷款人可领取金额。 | 区分第三方自掏资金代还与消耗借款人已到账本金。后者还需证明借款人对用途或时点有决定权。[入口](../../datasets/test_cases/maple-h1/buggy/MapleLoan.sol#L1501) · [内部账务](../../datasets/test_cases/maple-h1/buggy/MapleLoan.sol#L911) |

另 6 项给出不同的扩展边界。#6 BendDAO 已托管竞价的结算应交付给已登记中标人，与 #168 可共享受益人对齐证据，经济效果是既有资产交付。#25 BabySwap 需跟踪可兑现的奖励权重及成交来源。#52 Loopring 与 #167 Vader V2 涉及库存处置，前者要证明交易决策权及 keeper 政策，后者依赖受控救援约定。#126 Superposition 需要验证 NFT 换手后旧批准的有效期。#127 Tapioca 的发行已经入队，仍须区分可创设新编号的链和仅承接已有 NFT 的链。其余 25 项的主因在来源认证、配置、工作流、误拒等范围。[逐项依据](review.json)

## 复核

E3 在定向选择的 8 份归档源码上重新枚举 178 个入口，保留 51 个候选，逐单元计数与实验 215 一致。另在有目标效果的 5 份源码上运行上下文生成，4 份生成局部片段，Vault 报错。该检查验证源码片段收集阶段。E1/E2 的定向摘要分别用于核对身份传播与付款边界，其中 TIME 采用多文件编译及旧 IR 兼容路径。该回顾性评估不提供全库 Precision 或 Recall。[静态结果及上下文](credit-replay.json) · [冻结授权模板](../227-credit-obligation-taint/rules.json)

从根目录运行以下只读 E3 核验，比较产物时保留组包失败。

```sh
uv run --offline python experiments/245-uncovered-economic-authorization/replay_credit.py | diff - experiments/245-uncovered-economic-authorization/credit-replay.json
```
