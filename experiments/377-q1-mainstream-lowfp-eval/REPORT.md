# 实验 377 · 12 个主流协议入口的 Q1 误报复验

**R2 最新结果为 11/12 个入口符合预期，联合基准为 58/59。** m02、m06、m10 的 11 条路径全部 SAFE，唯一保留的误报是 m05 清算。其 8 条路径均可达且在借款人抵押扣减边报警。四包原件指纹、12 项独立源码核验、逐案对照及复算入口见[R2 冻结验收](R2.md#冻结验收结果)。

## R1 冻结报告

**所选正常业务场景中，12 个入口有 4 个误报，案例级误报率为 33.3%。** 与 47 案基准合并后为 55/59 符合预期（93.2%），其中 GT 26/26、GT Fixed 9/9、第三方对照 20/24。单看合并后的对照误报率 4/24 会掩盖新增留出集上的回退。

本轮使用 9 个协议家族的 12 个生产入口。同一入口的多个分支只投一票，任一可提交分支报警，该入口即报警。协调端报告 12 包均一次交付、无拒答或主动截断，登记模型为 `gpt-6.2-astra`、推理档为 `high`。本地独立确认 12 份原件均通过随包校验，全部 57 条路径的 `suite` 与逐条 `case` 输出逐字段相同，重放前后原件 SHA-256 一致。没有逐会话成本或独立的首次通过回执。[原件指纹](results/model_hashes.json) · [逐路径回执及反例](results/eval_summary.json)

## 逐入口结果

S、警、不可达分别表示 `SAFE`、`SUSPICIOUS`、`PATH_INFEASIBLE` 的路径数。「受检边」按每条路径分别计，含因路径不可行而未触发的边；最右列是求解器对已编码 Q1 个人资产边采用的依据。

| 包及入口 | 案例判定 | S / 警 / 不可达 | 受检边 | 已观察到的覆盖或边界 |
|---|---|---:|---:|---|
| m01 · Uniswap V3 SwapRouter.exactInputSingle | SAFE | 8 / 0 / 0 | 16 | R0，入口附带款和回调中的本人付款；池的转出属 Q3 |
| m02 · Uniswap V3 NonfungiblePositionManager.collect | SUSPICIOUS | 2 / 4 / 0 | 18 | 本人领取用 R0；单件批准和集合操作员的两项仓位应收扣账报警 |
| m03 · Uniswap Permit2.permitTransferFrom | SAFE | 2 / 0 / 0 | 2 | 指定执行者的签名 A2_NAMED_CALLER，身份相等时有 R0 |
| m04 · Aave V3 Pool.withdraw | SAFE | 4 / 0 / 0 | 4 | R0 覆盖本人供应头寸的扣减 |
| m05 · Morpho Blue Morpho.liquidate | SUSPICIOUS | 0 / 2 / 2 | 8 | 两条直调的偿债人付款用 R0，借款人抵押扣减报警；两条回调模型不可行 |
| m06 · Compound III Comet.withdrawFrom | SUSPICIOUS | 0 / 2 / 0 | 2 | 指定金额和全部余额两个分支均拒绝管理人依据 |
| m07 · Seaport.fulfillBasicOrder | SAFE | 3 / 0 / 0 | 6 | NFT 交付分别有 A2 对价、R0、A3 对价；入款用 R0 |
| m08 · Safe.execTransaction | SAFE | 2 / 0 / 0 | 2 | 只检查提交人随调用支付的款项（R0），钱包本身的支付属 Q3 |
| m09 · Lido WithdrawalQueueERC721.claimWithdrawal | SAFE | 2 / 0 / 0 | 2 | R0 覆盖请求持有人核销自身权益，未使用 A3 |
| m10 · MakerDAO Dai.transferFrom | SUSPICIOUS | 2 / 1 / 0 | 3 | 本人用 R0、有限额度用 R1、最大额度被拒绝 |
| m11 · MakerDAO Pot.exit | SAFE | 1 / 0 / 0 | 1 | R0 覆盖本人份额扣减，Vat 内部资产移动属 Q3 |
| m12 · Liquity StabilityPool.withdrawFromSP | SAFE | 20 / 0 / 0 | 8 | 8 个分支检查本人本金扣减（R0），其余 12 个分支无受检 Q1 边 |

总计 46 条 SAFE、9 条报警、2 条不可达。72 条受检边记录中，51 条由 Reach 覆盖，4 条由边级盾覆盖，13 条报警，4 条随两条不可行路径被排除。9/57 是路径报警占比，同一入口拆分的路径数不同，不能用它估计案例级误报率。

## 四项误报怎样产生

下列「反例」都是求解器对已编码身份、守卫和授权证据的符号赋值。四项均核对了当前登记修订和评测分支的合法授权依据。完整的 partitions、flags、reach、拒绝码、边 ID 和源码行保存在[求解回执](results/eval_summary.json)，人工裁决及证据索引见[复核记录](review.json)。

| 入口 | 报警边与符号反例 | 源码证据与归因 |
|---|---|---|
| **m02 · 仓位应收款** | 单件批准或集合操作员 × 有无流动性，共 4 条路径。每条的 `entry.itemDebit0`、`entry.itemDebit1` 均报警。模型允许 `U ≠ Holder`；单件分支中 U 等于该 NFT 的获批地址，操作员分支的成员守卫为真；对两个 LEDGER 资产求 Reach 仍只有 U。 | 入口对同一个 tokenId 调用 `isAuthorizedForToken`，领取后更新该仓位的两项 `tokensOwed`。抽取已交付 NFT 授权与账本边。缺口在于将被授权仓位绑定到**这一次领取、这一项仓位的两笔派生权益**；集合批准不能无条件扩展到所有币种或所有人的余额。[入口及扣账](inputs/m02/src/U001.sol#L309) · [批准判断](inputs/m02/src/U053.sol#L292) |
| **m05 · 清算** | 指定扣押资产量、指定偿还份额两条直调都在 `entry.debit` 报警。不可健康守卫成立，`U ≠ Borrower`，清算人 U 的付款有 R0，但对借款人抵押品仍仅能到达 U。 | 借款须经本人或受托者，清算按同一市场检查头寸健康、减记债务并扣抵押物，最后从清算人收回贷款币，失败整笔回滚。原件写入条件和两侧资金流，却没有把这些事实联成扣抵押品的授权依据。当前订单与单件 NFT 托管规则不能直接证明这种偿债结算。另两条回调把入口 sender（U）等同于 CONTRACT 类型的 Callback，被当前角色互斥约束排掉；它们不能作为已验证的回调覆盖。[借款检查](inputs/m05/src/U001.sol#L247) · [清算与收款](inputs/m05/src/U001.sol#L347) |
| **m06 · 常驻管理人** | 两条路径均在 `market.supplyDebit` 报警。取 `U ≠ Source` 且 `member(Entry.managersOfSource,U)=true`，仍只有 U 可达。两次均记录 `ALLOWANCE_NOT_CONSUMED`。 | 写端由所有者设置或撤销管理人，读端以相同 owner、manager 检查 `hasPermission`。原件保留该检查，但将常驻布尔授权编码为 `allowance_spend(consumed=false)`。目前通用成员谓词只约束路径，数额额度规则会拒绝该 IR。支持这种 A1 需要保留授予者、受托人和具体操作范围。[授予](inputs/m06/src/U013.sol#L162) · [权限谓词](inputs/m06/src/U019.sol#L72) · [提款检查](inputs/m06/src/U001.sol#L959) |
| **m10 · 最大额度** | 仅 `m10_p03` 的 `entry.move` 报警。`Source ≠ U`、`AllowanceIsMax=true`，仍出现 `ALLOWANCE_NOT_CONSUMED`；有限额度分支用 R1 通过。 | 同一次读取的 `allowance[src][msg.sender]` 达最大值时足额放行，余额照常扣减，额度保持最大。原件备注已说明这一语义，却把“不递减”编码成“此次没有使用授权”。仅在独立内存副本切换此事实的 `consumed` 后，同一路径得到 SAFE。这里首先要校准字段含义；无需放宽所有未使用的额度。正式计分保留原件报警。[读取与扣账](inputs/m10/src/U001.sol#L72) |

## 验证边界

- 原件中仅 9 条路径自标 `completed`，48 条自标 `incomplete`。仅看全部路径均标为完成的四个入口（m03、m09、m10、m11），有一个误报。此子集单独报告，不替代全部留出入口的 4/12。
- 8 个未报警入口表示其已编码 Q1 边均未报警。Safe 的 2 个分支均未用阈值签名盾判定钱包自己的付款；Liquity 有 12 个分支无个人出边受检。不能据此声称阈值签名、所有回调、协议资产和所有路径均已验证。
- 本轮按预选的具体生产场景复核合法行为，未进行真实交易或价格精算。12 个入口来自 9 个家族，含有同系实现。33.3% 是此批留出入口的实测值，不能外推为主流协议总体误报率。

## 验收

五个实验目录的定向 pytest 共 321 项通过。Headless Chrome 在 1440、1100、390px 三个宽度逐卡检查 59 案主视图和 12 案快照，共 213 次，首屏均有源码、未见页面异常或文档横向溢出。桌面端另逐条打开 57 条新路径，对 12 个入口检查完整函数视图与原始 JSON；历史四个快照的数据逐项与旧目录比对相等。启动命令见[实验入口](README.md)。
