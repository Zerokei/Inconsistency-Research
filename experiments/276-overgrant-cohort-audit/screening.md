# 越权研究范围逐项筛选记录

registry_version 256。排除项按「评测所需材料不足」和「不符合本文的越权研究范围」归类。每项的具体原因及原裁决见表内记录。建议恢复准入的案例另列。汇总及边界规则见[研究报告](REPORT.md)。

## 已登记根因中移出的 17 项

### 评测所需材料不足（6 项）

| 登记身份 | 具体原因 | 此前裁决 | 判断依据 |
|---|---|---|---|
| AC-INIT-WELL-V2-01 · Basin · [basin-h1 / AC-INIT-WELL-V2-01](../../datasets/test_cases/basin-h1/description/assets/evaluation-reference.json) | 政策、实例或事件归因待证 | 条件成立 | 版本 2 入口允许第三方为版本 1 克隆指定 LP Token 配置及所有者。成立须先确认该克隆自身承担正式业务并有预期配置者，已展示的外层代理是在另一份存储中原子完成版本 2。 [复核](../../datasets/test_cases/basin-h1/description/assets/evaluation-reference.json) |
| #51 · UERII / Token · [dc-eth-0x418c24191ae947a78c99fdc0e45a1f96afb254be-01-report / V-1](../../datasets/test_cases/dc-eth-0x418c24191ae947a78c99fdc0e45a1f96afb254be-01-report/description/assets/evaluation-reference.json) | 政策、实例或事件归因待证 | 条件成立 | 普通调用者确可反复为自己新增 UERII，是否属于无权发行取决于创建阶段一次性发行是否为项目实际规则。材料只有通用示例注释与初始铸币支持该规则，未确认运行期公开铸币的产品定位。 [复核](../../datasets/test_cases/dc-eth-0x418c24191ae947a78c99fdc0e45a1f96afb254be-01-report/buggy/MainContractFlattened.sol#L479) |
| #59 · EtherCartel · [dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report / V-1](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/description/assets/evaluation-reference.json) | 政策、实例或事件归因待证 | 条件成立 | 普通玩家可以重写后续开发者手续费的收款人。费用用途和收款流向已确认，但还需独立依据说明谁有权指定收款人。 [复核](../175-unguarded-effect-obligations/REPORT.md#L19) |
| #87 · Holograph · [holograph-m1 / M-01](../../datasets/test_cases/holograph-m1/description/assets/evaluation-reference.json) | 政策、实例或事件归因待证 | 条件成立 | Hook 的 onlyOwner 存在身份误读，但登记源码的默认安全转移 hook 仅要求 Holographer。还需确认已注册且使用 owner 鉴权保护具体敏感操作的实际 hook。 [复核](../../misc/planning/gt-detection-paths.md#L166) |
| #144 · Vader · [vader-m1 / M-01](../../datasets/test_cases/vader-m1/description/assets/evaluation-reference.json) | 政策、实例或事件归因待证 | 条件成立 | 用户可提取本人份额，原报告和维护者说明支持由 Router 包装该子步骤。须把直接发起这项子步骤本身认定为 Router 排他的业务决定；补偿与记录缺失不能单独证明合法退出被拒，另有明确允许的直提入口。 [复核](../../datasets/test_cases/vader-m1/description/assets/evaluation-reference.json#L6) |
| #155 · Vader · [vader-m11 / M-11](../../datasets/test_cases/vader-m11/description/assets/evaluation-reference.json) | 政策、实例或事件归因待证 | 条件成立 | 登记参考支持部署者预期完成初始选源及一个来源应只占一席。要把公开添加认定为越权，还须确立发布正式报价源名单的排他主体；名单去重本身是集合规则。 [复核](../65-config-decision-audit/matrix.md#L135) |

### 不符合本文的越权研究范围（11 项）

| 登记身份 | 具体原因 | 此前裁决 | 判断依据 |
|---|---|---|---|
| #92 · Lens · [lens-m3 / M-03](../../datasets/test_cases/lens-m3/description/assets/evaluation-reference.json) | 仅有授权误拒 | 误拒 | 获准使用关注凭证的 Profile 管理者，通过 Hub 已具备取消对应关注的资格，却被额外的通用 NFT 控制权要求拦下。 [复核](../../datasets/test_cases/lens-m3/buggy/FollowNFT.sol#L4027) |
| #100 · Maia DAO · 2023-05 · [maia-2023-05-m19 / M-19](../../datasets/test_cases/maia-2023-05-m19/description/assets/evaluation-reference.json) | 仅有授权误拒 | 误拒 | 协议明确允许非仓位 owner 在旧激励结束后触发续押，但 restakeToken 的参数让内部检查继续按 owner-only 回滚。 [复核](../../datasets/test_cases/maia-2023-05-m19/buggy/UniswapV3Staker.sol#L9998) |
| #103 · Malt · [malt-m5 / M-05](../../datasets/test_cases/malt-m5/description/assets/evaluation-reference.json) | 其他业务或计算根因 | 定义外 | 同一操作者仍在处置自有质押仓位，登记证据证明同区块保护和奖励快照被绕过。裁判以防重入解释该保护，未确立哪一方对解押时点享有可被夺取的独立决定权。 [复核](../../datasets/test_cases/malt-m5/description/assets/evaluation-reference/r2/malt-report-judge-excerpt.txt#L1) |
| #109 · MIMO · [mimo-m6 / M-06](../../datasets/test_cases/mimo-m6/description/assets/evaluation-reference.json) | 仅有授权误拒 | 误拒 | 工厂认可的代理持有金库时，代理 owner 本人有权设置金库管理人或自动化配置。漏登记使其在这两条身份检查中无法被识别，实验 249 核实了这两项操作的拒绝。 [复核](../249-receiver-followup-availability/REPORT.md#L13) |
| #128 · TraitForge · [traitforge-h6 / H6](../../datasets/test_cases/traitforge-h6/description/assets/evaluation-reference.json) | 仅有授权误拒 | 误拒 | 协议指定的 NFT 合约在换代时必须刷新 Alpha 索引，但目标按 owner 而非登记业务调用者拒绝了这条回调；需满足到达换代且 owner 与 NFT 地址不同。 [复核](../244-modifier-candidate-continuation/REPORT.md#L13) |
| #129 · TraitForge · [traitforge-m17 / M17](../../datasets/test_cases/traitforge-m17/description/assets/evaluation-reference.json) | 仅有授权误拒 | 误拒 | 当持有人给操作人单枚或全局授权、给基金全局授权且未给基金单枚批准时，前置判断误用操作人查询对基金的全局授权，可拒绝本可进入 NFT 销毁路径的组合。结论限于这处鉴权。 [复核](../241-authorization-false-rejection/REPORT.md#L31) |
| #130 · TraitForge · [traitforge-m8 / M8](../../datasets/test_cases/traitforge-m8/description/assets/evaluation-reference.json) | 仅有授权误拒 | 误拒 | 常规部署将 Airdrop owner 设为 TraitForgeNft，空投开始后由该角色启用 DAO 收款。NFT 合约缺少转发路径，使已有 owner 权限无法通过正常部署后的流程行使。 [复核](../../datasets/test_cases/traitforge-m8/description/assets/evaluation-reference.json#L6) |
| H-11 · Vader · [vader-h14 / H-11](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) | 其他业务或计算根因 | 定义外 | 调用者可按公开规则兑换并取得正常输出类型，缺陷是普通资产余额增量被当作基础资产储备和兑换投入。登记证据只支持资产识别和计价错误，未显示兑付对象或决定者的授权被替换。 [复核](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json#L2134) |
| H-13 · Vader · [vader-h14 / H-13](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json) | 其他业务或计算根因 | 定义外 | 公众可以在已登记标的上按规则购买新 Synth，缺陷是发行计算把不合格币种当作基础资产投入。当前根因是入金币种及记账校验，未确定额外的发行决定权被交给其他主体。 [复核](../../datasets/test_cases/vader-h14/description/assets/evaluation-reference.json#L2223) |
| #170 · Wildcat · [wildcat-h3 / H-03](../../datasets/test_cases/wildcat-h3/description/assets/evaluation-reference.json) | 仅有授权误拒 | 误拒 | 借款人应能通过 Controller 决定其市场的供应上限和关闭。受限的实际市场入口和 Controller 的缺失转发，使这两项已赋予的业务决策不能按协议流程执行。 [复核](../../datasets/test_cases/wildcat-h3/description/assets/evaluation-reference.json#L6) |
| #172 · Yield · [yield-m7 / M-07](../../datasets/test_cases/yield-m7/description/assets/evaluation-reference.json) | 仅有授权误拒 | 误拒 | 取得 Wand 授权的治理主体无法在完整流程中为新资产创建并登记 Join，公开创建的实例已占用协议预期地址。陌生人取得的 ROOT 对象仍是未入册的 Join。 [复核](../../datasets/test_cases/yield-m7/description/assets/evaluation-reference.json#L6) |

## 历史排除目录的 53 个候选案例

### 评测所需材料不足（22 项）

| 登记身份 | 具体原因 | 此前裁决 | 判断依据 |
|---|---|---|---|
| [LaunchZone · SwapXProxy / SwapX 实现](../../datasets/excluded_cases/dc-bsc-0x0ccee62efec983f3ec4bad3247153009fb483551-01-report/description/index.html) | 缺少漏洞版本的关键源码 | 缺事件实现源码（语义复核为过授） | 历史执行与事件材料支持第三方替持有人决定兑换。持有人给 spender 的额度未授予第三方决定权；事件实现缺原始 Solidity。 |
| [GROKD](../../datasets/excluded_cases/dc-bsc-0xec61196d3e2ae276eecf070110075118abd1f63e-01-report/description/index.html) | 缺少漏洞版本的关键源码 | 缺事件实现源码（语义复核为条件成立） | 事件资料支持普通参与者改动矿池奖励参数，原始实现欠缺；谁有权决定该次配置及其鉴权机制尚待独立核实。 |
| [Orbit Chain · EthVault](../../datasets/excluded_cases/dc-eth-0x1bf68a9d1eaee7826b3593c20a0ca93293cb489a-01-report/description/index.html) | 政策、实例或事件归因待证 | 已满足签名门槛（语义复核为所称偏差未成立或未证实） | 历史提款满足七位不同 owner 签名，签名如何取得未知。异常金额无法单独确立合约越权。 |
| [Bad Guys by RPF](../../datasets/excluded_cases/dc-eth-0xb84cbaf116eb90fd445dd5aeadfab3e807d2cbac-01-report/description/index.html) | 政策、实例或事件归因待证 | 白名单数量配额（语义复核为条件成立） | 首次合格调用可以批量铸币；按每人最多一枚的授权会构成超授，按每人只能调用一次则不成立。 |
| [DHC No.54 · pancakeCall](../../datasets/excluded_cases/dhc-bsc-0x64dd59d6c7f09dc05b472ce5cb961b6e10106e1d/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-bsc-0x64dd59d6c7f09dc05b472ce5cb961b6e10106e1d/description/assets/source-records.json) |
| [DHC No.39 · approve](../../datasets/excluded_cases/dhc-bsc-0x724dbea8a0ec7070de448ef4af3b95210bdc8df6/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-bsc-0x724dbea8a0ec7070de448ef4af3b95210bdc8df6/description/assets/source-records.json) |
| [DHC No.33 · callSwapContract](../../datasets/excluded_cases/dhc-bsc-0x7ba5dd9bb357afa2231446198c75bac17cefcda9/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-bsc-0x7ba5dd9bb357afa2231446198c75bac17cefcda9/description/assets/source-records.json) |
| [DHC No.20 · 0xac3994ec](../../datasets/excluded_cases/dhc-bsc-0x8c2d4ed92badb9b65f278efb8b440f4bc995ffe7/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-bsc-0x8c2d4ed92badb9b65f278efb8b440f4bc995ffe7/description/assets/source-records.json) |
| [DHC No.51 · claimToken](../../datasets/excluded_cases/dhc-bsc-0xed1afc8c4604958c2f38a3408fa63b32e737c428/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-bsc-0xed1afc8c4604958c2f38a3408fa63b32e737c428/description/assets/source-records.json) |
| [DHC No.21 · 0xf6ebebbb](../../datasets/excluded_cases/dhc-eth-0x05f016765c6c601fd05a10dba1abe21a04f924a5/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-eth-0x05f016765c6c601fd05a10dba1abe21a04f924a5/description/assets/source-records.json) |
| [DHC No.45 · 0x090f88ca](../../datasets/excluded_cases/dhc-eth-0x0ad8229d4bc84135786ae752b9a9d53392a8afd4/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-eth-0x0ad8229d4bc84135786ae752b9a9d53392a8afd4/description/assets/source-records.json) |
| [DHC No.29 · 0x7ca06d68](../../datasets/excluded_cases/dhc-eth-0x1ae3929e1975043e5443868be91cac12d8cc25ec/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-eth-0x1ae3929e1975043e5443868be91cac12d8cc25ec/description/assets/source-records.json) |
| [DHC No.1 · erc20TransferFrom](../../datasets/excluded_cases/dhc-eth-0x43dc865e916914fd93540461fde124484fbf8faa/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-eth-0x43dc865e916914fd93540461fde124484fbf8faa/description/assets/source-records.json) |
| [DHC No.5 · setMerkleRoot](../../datasets/excluded_cases/dhc-eth-0x47c4b3144de2c87a458d510c0c0911d1903d1686/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-eth-0x47c4b3144de2c87a458d510c0c0911d1903d1686/description/assets/source-records.json) |
| [DHC No.35 · _transfer](../../datasets/excluded_cases/dhc-eth-0x6feac5f3792065b21f85bc118d891b33e0673bd8/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-eth-0x6feac5f3792065b21f85bc118d891b33e0673bd8/description/assets/source-records.json) |
| [DHC No.28 · uniswapV3MintCallback](../../datasets/excluded_cases/dhc-eth-0x7caec5e4a3906d0919895d113f7ed9b3a0cbf826/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-eth-0x7caec5e4a3906d0919895d113f7ed9b3a0cbf826/description/assets/source-records.json) |
| [DHC No.14 · redeem](../../datasets/excluded_cases/dhc-eth-0x82c063afefb226859abd427ae40167cb77174b68/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-eth-0x82c063afefb226859abd427ae40167cb77174b68/description/assets/source-records.json) |
| [DHC No.19 · 0xe7d25975](../../datasets/excluded_cases/dhc-eth-0xa2473460f86e1058bdd0a2c531b15534fd403d97/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-eth-0xa2473460f86e1058bdd0a2c531b15534fd403d97/description/assets/source-records.json) |
| [DHC No.25 · initialize](../../datasets/excluded_cases/dhc-eth-0xb8a5890d53df78dee6182a6c0968696e827e3305/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-eth-0xb8a5890d53df78dee6182a6c0968696e827e3305/description/assets/source-records.json) |
| [DHC No.67 · emergencyExit](../../datasets/excluded_cases/dhc-eth-0xf17ca0e0f24a5fa27944275fa0cedec24fbf8ee2/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-eth-0xf17ca0e0f24a5fa27944275fa0cedec24fbf8ee2/description/assets/source-records.json) |
| [DHC No.2 · velocore__execute(0xec378808)](../../datasets/excluded_cases/dhc-linea-0xb7f6354b2cfd3018b3261fbc63248a56a24ae91a/description/index.html) | 缺少漏洞版本的关键源码 | SourceCode=NA（语义复核为材料不足） | 原库提供入口及原因简签，缺少独立的授权范围与执行关系材料。[原始简签](../../datasets/excluded_cases/dhc-linea-0xb7f6354b2cfd3018b3261fbc63248a56a24ae91a/description/assets/source-records.json) |
| [QuickSwap / StellaSwap](../../datasets/excluded_cases/quickswap-h1/description/index.html) | 政策、实例或事件归因待证 | 整仓冷却机制（语义复核为条件成立） | 自费加仓权明确；是否有权重置对方存量资产的锁期，是另一项决定。登记确认冷却后果，未独立确立锁期的专属决定权。 |

### 不符合本文的越权研究范围（30 项）

| 登记身份 | 具体原因 | 此前裁决 | 判断依据 |
|---|---|---|---|
| [AditusToken](../../datasets/excluded_cases/aditus-v1/description/index.html) | 被指控的路径未产生所称越权 | 原报告路径未证实（语义复核为所称偏差未成立或未证实） | approveAndCall 写持有人自己的额度；回调后的 transferFrom 仍核验直接调用者的授权。 |
| [Astaria](../../datasets/excluded_cases/astaria-m32/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 零额准备金操作遇到拒绝零额转账的代币时回滚，合格调用者也会失败。 |
| [Asymmetry](../../datasets/excluded_cases/asymmetry-m7/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 任何人可自费补奖励，缺陷是声明金额未绑定实际入金；未确立受托指令被冒用。 |
| [Axelar](../../datasets/excluded_cases/axelar-m7/description/index.html) | 符合对应版本的授权政策 | 按项目或标准采用的政策（语义复核为符合既有政策） | 身份与票数门槛有效；项目采纳内部多签协调模型，未要求每一次相同指令拥有独立提案身份。 |
| [CoinToken](../../datasets/excluded_cases/cointoken-v1/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 用户销毁自己的资产，错误在反射单位及记账同步。 |
| [SpaceGodzilla](../../datasets/excluded_cases/dc-bsc-0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0-01-report/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 资金缺少价格保护，未确立该维护操作必须由特定主体触发。 |
| [SELLC · StakingRewards](../../datasets/excluded_cases/dc-bsc-0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675-01-report/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 普通用户可卖出；报价未与真实成交及储备消耗关联，库存超付。 |
| [YIEDL · SpotVault](../../datasets/excluded_cases/dc-bsc-0x4edda16ab4f4cc46b160abc42763ba63885862a4-01-report/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 被销毁份额属于本人；已有根因是兑换参数与赎回数量、资产及接收人未绑定，未指向独立的持有人委托。 |
| [DxBurnToken · BIGFI](../../datasets/excluded_cases/dc-bsc-0xd3d4b46db01c006fb165879f343fc13174a1ceeb-01-report/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 销毁主体固定为本人；反射单位混用、供应更新失真。 |
| [UselessEthereumToken](../../datasets/excluded_cases/dc-eth-0x27f706edde3ad952ef647dd67e24e38cd0803dd6-01-report/description/index.html) | 其他业务或计算根因 | 原根因为算术回绕（语义复核为定义外） | 正确核验额度并由调用者自授权，既有余额回绕仍可发生；另有错误额度比较。 |
| [Virgo_ZodiacToken](../../datasets/excluded_cases/dc-eth-0x4b15b2d301dd81e05fc404e16bdd138b29dcdefd-01-report/description/index.html) | 其他业务或计算根因 | 原根因为算术回绕（语义复核为定义外） | 合法自授权仍允许既有余额回绕；另一个 allowance 缺陷不能代替本条根因。 |
| [RC / TokenSale](../../datasets/excluded_cases/dc-eth-0x5a50c7d96fc68ea2f0bee06d86cd971c31f85604-01-report/description/index.html) | 超出既定威胁模型 | 可信 owner 假设（语义复核为威胁模型外） | origin 身份与登记对象可以不同，但路径依赖受信 owner 主动进入不受信合约，在冻结威胁模型之外。 |
| [Seal Finance / Farm（CVE-2021-3006）](../../datasets/excluded_cases/dc-eth-0x89cce324de3f212b39d090375b3732a19ec54d30-01-report/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 白皮书允许公开触发 rebase，异常增发来自定价输入，发行角色和收受方未变。 |
| [Compound / CErc20Delegate](../../datasets/excluded_cases/dc-eth-0xa035b9e130f2b1aedc733eefb1c67ba4c503491f-01-report/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 任何主体都不应经 sweep 处理底层资产，收款方固定。错误是同一资产被识别成两种资产。 |
| [Abracadabra / ZeroXStargateLPSwapper](../../datasets/excluded_cases/dc-eth-0xa5564a2d1190a141cac438c9fde686ac48a18a79-01-report/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 公开 Swapper 的残留余额进入下一笔结算，现有记录未指向跨交易的特定主体独占认领权。 |
| [Coinlancer（CVE-2018-17111）](../../datasets/excluded_cases/dc-eth-0xe81d72d14b1516e68ac3190a46c93302cc8ed60f-01-report/description/index.html) | 被指控的路径未产生所称越权 | 修饰器未使用（语义复核为所称偏差未成立或未证实） | onlyOwner 写反，但没有业务函数使用它，未产生被它放行或阻断的操作。 |
| [DimonCoin](../../datasets/excluded_cases/dc-eth-0xf084d5bc3e35e3d903260267ebd545c49c6013d0-01-report/description/index.html) | 其他业务或计算根因 | 原根因为算术回绕（语义复核为定义外） | 名义接收者余额即使在合法自授权下仍会回绕；并存的额度检查错误无法解释本条根因。 |
| [Grim Finance / GrimBoostVault](../../datasets/excluded_cases/dc-fantom-0x660184ce8af80e0b1e5a1172a16168b15f4136bf-01-report/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 用户用自己的资产入金，重入时重复结算同一增量；核心是资产快照和更新顺序。 |
| [Delegate](../../datasets/excluded_cases/delegate-m1/description/index.html) | 符合对应版本的授权政策 | 按项目或标准采用的政策（语义复核为符合既有政策） | 全局 operator 按原协议可授独立的单 token 权限，撤销前者不自动清除后者。后来收紧策略不追溯旧行为。 |
| [Ethena](../../datasets/excluded_cases/ethena-m2/description/index.html) | 符合对应版本的授权政策 | 按项目或标准采用的政策（语义复核为符合既有政策） | SOFT 限制按项目政策只禁止存款；允许提款与此一致。 |
| [InsureDAO](../../datasets/excluded_cases/insure-h1-review/description/index.html) | 被指控的路径未产生所称越权 | 原指控路径回滚（语义复核为所称偏差未成立或未证实） | 后续零地址 controller 调用回滚并撤销之前的变化；登记所述的资产处分没有完成。 |
| [InsureDAO](../../datasets/excluded_cases/insure-h7/description/index.html) | 超出既定威胁模型 | 可信管理员假设（语义复核为威胁模型外） | 任命恶意 Market 的权力依赖管理员作恶或失陷；超出当前可信管理员假设。 |
| [Maia DAO · 2023-05](../../datasets/excluded_cases/maia-2023-05-h18/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 项目允许公开建立 BridgeAgent；同笔结算的重复执行源于回调与 nonce 更新的顺序。 |
| [Ondo Finance](../../datasets/excluded_cases/ondo-m1/description/index.html) | 符合对应版本的授权政策 | 按项目或标准采用的政策（语义复核为符合既有政策） | 赎回或退款时仍须符合 KYC。按项目政策，已失去资格的收款人没有无条件收款权。 |
| [Salty](../../datasets/excluded_cases/salty-h1/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 任何人可释放固定受益人及既定进度的团队代币；滞留来自外层转发遗漏历史余额。 |
| [SOFA Automator](../../datasets/excluded_cases/sofa-h1/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 持有人正常存取自己的资产仍会出现份额定价及向下取整错误。 |
| [Stader](../../datasets/excluded_cases/stader-m1/description/index.html) | 仅有授权误拒 | 同址更新参数与角色写入（语义复核为误拒） | 同址更新后登记的 admin 仍是原主体，执行角色却被撤销，导致随后管理操作被拒。以前置参数错误排除与后续确有误拒可以并存。 |
| [Stader](../../datasets/excluded_cases/stader-m11/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 分红按阈值允许公开触发，结算仍限指定合约。计算遗漏已分发的历史奖励。 |
| [veRWA](../../datasets/excluded_cases/verwa-h7/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | checkpoint 有意向所有人开放；缺陷是 epoch 游标可回退。 |
| [Yieldy](../../datasets/excluded_cases/yieldy-m11/description/index.html) | 其他业务或计算根因 | 业务根因（语义复核为定义外） | 持有人额度正确消耗，无效的零地址被允许接收；受角色约束的供应量销毁并未发生。 |

### 建议恢复准入（1 案）

| 登记身份 | 此前裁决 | 建议恢复的依据 |
|---|---|---|
| [AzukiDAO / Bean](../../datasets/excluded_cases/dc-eth-0x8189afbe7b0e81dae735ef027cd31371b3974feb-01-report/description/index.html) | 权益消费与防重放（语义复核为过授） | 已经兑现的同一笔签名权益仍能由同一人再次兑现，第二次领取超过剩余授权；原分类按权益消费记账排除。 |
