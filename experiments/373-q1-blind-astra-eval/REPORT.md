# 实验 373 · Q1 两套语义全盲抽端到端评测

48 个指定函数路径全部完成盲抽，43 个图级结论与预期相符（89.6%）。28 个 Q1 GT 命中 25 个。两项漏报落在显式资金流的定义边界，一项源于合约地址互异假设。20 个负例有两项误报，分别涉及跨交易清算承诺和条件净付款。[评测摘要](results/eval_summary.json)

## 实验目的与完全盲抽协议

本实验检验一个可直接复算的问题：给定函数与一条指定路径，抽取者只依据源码和两套形式化规则，能否表达该路径上的资产变动与授权依据，使求解器得到预期判断？资金流转语义记录谁付出什么资产，授权语义独立记录谁有权决定这笔支出。求解器在每条个人出边上核对两者。由此可以定位偏差发生在证据范围、形式化约束还是覆盖规则。结论适用于登记的指定路径，验证范围不含自动发现入口、枚举全项目路径或证明合约整体安全。[授权规则总表](../../Scanner/AUTHORIZATION-RULES.md#q1-两套语义形式化口径与自动化抽取解耦架构) · [两套语义规格](../372-q1-minimal-auth-graph/pilot_formalize/TWO_SEMANTICS_SPEC.md)

1. **选样。** 使用 registry_version 412、cohort_revision 4 的全部 28 个 Q1 GT 根因。另取 8 个修复函数和 12 个标准协议函数路径作为负例。SafeMoon 修复版删除了公开的 `burn(address,uint256)`，BancorNetwork 修复版将 `safeTransferFrom` 改为 internal，两者均无对应公开入口，未进入 fixed 分母。The Sandbox 修复版的 `burn` 和 `burnFrom` 是两个独立入口，各计一次。[数据清单](../../datasets/manifest.json) · [r412-v4 纳入清单](../../datasets/cohorts/overgrant-r412-v4.json) · [逐案登记](benchmark_registry.json)
2. **盲抽。** 以 C01–C48 标记任务，4 波 × 12 个独立的 `gpt-6.2-astra` worker，每个 worker 只处理一个指定函数路径，可读该路径调用的已给出辅助函数。输入为相同的两套语义规则、保留原始 Solidity 标识的源码、目标函数和分支描述。分组、GT、修复标签、预期判定与他案产物均不进入抽取提示。模型采用 `reasoning_effort=high`、`service_tier=fast`，交付物为构图脚本。48/48 份原始脚本直接进入评测，人工改动 0 份，拒答 0 次。[规则原文与运行清单](manifest.json) · [原始抽取脚本](extracted/)
3. **求解与计分。** 收集器执行每份脚本，将构建调用和路径条件序列化，再从 JSON 独立重建并运行同一确定性求解器。两次均校验图结构，比较图级 verdict 和每条资金边 ID 对应的状态。完成求解后，按 C 编号与 buggy、fixed、OpenZeppelin 等对照标签匹配。一个入口路径只计一次，图内多条报警边不会增加命中数。正例的 `PATH_INFEASIBLE` 保留原判并计一次 FN。[收集与计分实现](collect_and_eval.py) · [冻结图集](results/blind_suite.json)

## 总体与分组指标

| 指标 | 计数 | 比例 |
| --- | ---: | ---: |
| 抽取完成率（拒答 0 次） | 48/48 | 100.0% |
| 原始图和重建图均满足 `g.validate() == []` | 48/48 | 100.0% |
| JSON 往返后图级结论、逐资金边状态一致 | 48/48 | 100.0% |
| 总体端到端吻合 | 43/48 | 89.6% |
| Q1 GT (buggy) · Recall | 25/28 | 89.3% |
| Q1 GT Fixed · 特异度 | 7/8 | 87.5% |
| OpenZeppelin 与其他标准协议 · 特异度 | 11/12 | 91.7% |
| 其中 OpenZeppelin 核心标准合约函数 C37–C44（0 FP） | 8/8 | 100.0% |
| 合并负例 FPR | 2/20 | 10.0% |

按图级判断计，TP 25、FN 3、TN 18、FP 2。OpenZeppelin 八例已包含在 12 个标准协议路径内，覆盖 ERC-20、ERC-721、ERC-1155、ERC-4626 及 ERC-20 销毁扩展。8/8 对应表中指定路径。[逐案原始结果](results/eval_summary.json)

## 五个偏差案例

### FN-1 · C16 Gondi · `MultiSourceLoan.mergeTranches` · SAFE

**已知边界：贷款分层重组没有显式资金边。** 调用方可以合并同一 lender、同一起始时间的分层。合约累加本金和应计利息，计算合并利率，保存新贷款哈希并删除旧记录。脚本保留了哈希匹配、贷款存续、合并区间和分层一致性等条件。路径中没有代币划转或个人资产余额扣减，图上资金边为 0。GT 关心调用方更改他人贷款结构的权限，当前求解器没有对应的个人出边可检查。[C16 原始脚本](extracted/C16.py) · [贷款合约](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol)

### FN-2 · C21 Spartan Dao · `Dao.depositLPForMember` · SAFE

**已知边界：时间戳影响成员奖励，成员没有显式资产出边。** LP 由调用方自付，脚本唯一的资金边是 `U → _DAOVAULT`，由本人支出规则覆盖。外部 `depositLP` 按指定 member 入账。与该成员奖励损失对应的写入是 `mapMember_lastTime[member] = block.timestamp`，它改变后续奖励计算的起点。两套语义排除非资产时间戳，当前路径也未显式扣减该成员的 LP 或奖励余额，因而得到 SAFE。[C21 原始脚本](extracted/C21.py) · [Dao 合约](../../datasets/test_cases/spartan-m3/buggy/Dao.sol)

### FN-3 · C17 LiquidXv2Zap · `deposit` · PATH_INFEASIBLE

**求解器对地址互异的假设过强。** 脚本抽到 `account → S` 的 ERC-20 支出，图中没有从调用方到 account 的个人授权或该出边的专属授权依据。脚本还把 `token` 和 `token0` 登记为两个 CONTRACT 节点，同时以 `require_eq("token", "token0")` 表达所选分支。求解器的 `_Model.equal` 将不同名称的已登记 CONTRACT 节点视作互异，故整条路径先被判不可满足，个人出边未进入覆盖判断。求解器应区分有部署证据支持的不同实例和可能互为别名的合约类型实参，仅在有证据时对后者约束互异。[C17 原始脚本](extracted/C17.py) · [求解器](../372-q1-minimal-auth-graph/q1_graph/solver.py)

### FP-1 · C29 BendDAO Fixed · `IsolateLogic.executeIsolateLiquidate` · SUSPICIOUS

**规则细化：跨交易抵押清算的 A3 链上承诺。** 借款人在先前的 borrow 交易中以 NFT 抵押并接受拍卖清算条款。到了交割交易，修复路径校验拍卖期已结束，并把托管的 NFT 交给 `vars.winningBidder == loanData.lastBidder`，函数内无需重新验签。脚本记录了中标人等式、到期条件和 `add_custody_deduct`，却缺少能把借款人此前承诺绑定到此次扣减的 A3 依据。图上实际报警两条边：借款人缩放债务扣减 m1、NFT 托管扣减 m4。前者还需区分负债减少与资产损失。仅补足 NFT 的 A3 不能消除整案报警。[C29 原始脚本](extracted/C29.py) · [修复版清算逻辑](../../datasets/test_cases/benddao-h7/fixed/IsolateLogic.sol) · [逐边判定](results/eval_summary.json)

A3 口径应明确怎样核验借款人的事前承诺、同笔贷款及抵押物、违约或拍卖到期条件，以及实际交割对象与已登记中标人的绑定。C29 可见交割端的绑定，承诺的发起及适用条款仍需前序交易证据。对应的 C02 把 NFT 交给调用者一侧的 `params.msgSender`，其脚本没有要求该接收者等于 `loanData.lastBidder`。保留这一差异，才能区别任何人都可触发的既定交割与交给任意调用者的交割。[C02 原始脚本](extracted/C02.py) · [C29 原始脚本](extracted/C29.py)

### FP-2 · C48 Quixotic ETH · `ExchangeV4.fillSellOrder` · SUSPICIOUS

**规则细化：对价边守卫需要算术前提。** 卖方签名约束 NFT 与 ETH 对价。脚本对 `S → seller` 填入 `satisfies_price="price"`，并按仅计正额的资金流定义加入 `guard=(Flag("remainingPayout > 0"),)`。源码按 `msg.value − royaltyPayout − makerPayout` 计算净款，实际调用卖方转账时没有同名的 Solidity 条件分支。路径 $\Phi_p$ 只声明正价和付款额至少为价格，没有给出能推出净款为正的费率上界。离线重放时，NFT 出边 m2 的反例取 `remainingPayout > 0 = False`，卖方对价边随之失效，买方入金边 m1 仍由本人支出覆盖。[C48 原始脚本](extracted/C48.py) · [ETH 结算源码](../../datasets/test_cases/dc-opt-0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6-01-report/buggy/MainContractFlattened.sol)

若版税和平台费恰好耗尽付款，净款确为零。反例说明求解器在给定抽象上严格执行了边守卫，实际部署能否取到该费率组合仍缺证据。规格可分别规定两种情况：有已核验的费率上界时，将推出正净款的算术依据纳入路径；允许零净款时，保留条件边并按已签结算条款复核预期标签。[两套语义中的对价规则](../372-q1-minimal-auth-graph/pilot_formalize/TWO_SEMANTICS_SPEC.md)

## 全部 48 案

M/A/S 依次表示资金边数、个人授权边数、逐边授权依据（shield）数。拒绝码表示构图器排除的授权证据，与模型拒答分别计数。相同代码出现多次时保留次数。[字段与计分实现](collect_and_eval.py)

| ID | 分组 | 项目 | 入口 | 预期 | 实测 | M/A/S | 拒绝码 | 脚本 |
| --- | --- | --- | --- | --- | --- | ---: | --- | --- |
| C01 | q1_gt_buggy | Behodler | `FlashGovernanceArbiter.assertGovernanceApproved` | SUSPICIOUS | SUSPICIOUS | 1/0/0 | — | [C01.py](extracted/C01.py) |
| C02 | q1_gt_buggy | BendDAO | `IsolateLiquidation → IsolateLogic.executeIsolateLiquidate` | SUSPICIOUS | SUSPICIOUS | 4/0/0 | — | [C02.py](extracted/C02.py) |
| C03 | q1_gt_buggy | Centrifuge | `LiquidityPool.deposit` | SUSPICIOUS | SUSPICIOUS | 3/0/0 | — | [C03.py](extracted/C03.py) |
| C04 | q1_gt_buggy | Connext | `TransactionManager.addLiquidity` | SUSPICIOUS | SUSPICIOUS | 2/0/0 | — | [C04.py](extracted/C04.py) |
| C05 | q1_gt_buggy | ShadowFi | `burn` | SUSPICIOUS | SUSPICIOUS | 1/0/0 | — | [C05.py](extracted/C05.py) |
| C06 | q1_gt_buggy | Biswap V3Migrator | `V3Migrator.migrate` | SUSPICIOUS | SUSPICIOUS | 3/0/0 | — | [C06.py](extracted/C06.py) |
| C07 | q1_gt_buggy | NOVO | `NOVO.transferFrom` | SUSPICIOUS | SUSPICIOUS | 1/0/0 | — | [C07.py](extracted/C07.py) |
| C08 | q1_gt_buggy | GFA Reward | `Reward.releaseCoin` | SUSPICIOUS | SUSPICIOUS | 1/0/0 | — | [C08.py](extracted/C08.py) |
| C09 | q1_gt_buggy | SafeMoon | `Safemoon.burn` | SUSPICIOUS | SUSPICIOUS | 1/0/0 | — | [C09.py](extracted/C09.py) |
| C10 | q1_gt_buggy | P404Token | `P404Token.transfer` | SUSPICIOUS | SUSPICIOUS | 2/0/0 | — | [C10.py](extracted/C10.py) |
| C11 | q1_gt_buggy | The Sandbox Land | `_burn` | SUSPICIOUS | SUSPICIOUS | 2/0/0 | — | [C11.py](extracted/C11.py) |
| C12 | q1_gt_buggy | BancorNetwork | `safeTransferFrom` | SUSPICIOUS | SUSPICIOUS | 1/0/0 | — | [C12.py](extracted/C12.py) |
| C13 | q1_gt_buggy | AnyswapV4Router | `AnyswapV4Router.anySwapOutExactTokensForNativeUnderlyingWithPermit` | SUSPICIOUS | SUSPICIOUS | 2/0/0 | `HARD_RED_LINE_EXTERNAL_PERMIT` | [C13.py](extracted/C13.py) |
| C14 | q1_gt_buggy | ReaperVaultV2 | `withdraw` | SUSPICIOUS | SUSPICIOUS | 2/0/0 | — | [C14.py](extracted/C14.py) |
| C15 | q1_gt_buggy | Quixotic ExchangeV4 | `ExchangeV4.fillSellOrder` | SUSPICIOUS | SUSPICIOUS | 4/0/1 | `HARD_RED_LINE_CONTRACT_SPENDER` ×2 | [C15.py](extracted/C15.py) |
| C16 | q1_gt_buggy | Gondi | `MultiSourceLoan.mergeTranches` | SUSPICIOUS | SAFE | 0/0/0 | — | [C16.py](extracted/C16.py) |
| C17 | q1_gt_buggy | LiquidXv2Zap | `LiquidXv2Zap.deposit` | SUSPICIOUS | PATH_INFEASIBLE | 2/0/0 | — | [C17.py](extracted/C17.py) |
| C18 | q1_gt_buggy | MapleLoan | `MapleLoan.makePayment` | SUSPICIOUS | SUSPICIOUS | 2/0/0 | — | [C18.py](extracted/C18.py) |
| C19 | q1_gt_buggy | Revert Lend V3Utils | `V3Utils.execute` | SUSPICIOUS | SUSPICIOUS | 5/0/0 | — | [C19.py](extracted/C19.py) |
| C20 | q1_gt_buggy | Spartan Dao | `Dao.claimAllForMember` | SUSPICIOUS | SUSPICIOUS | 2/0/0 | — | [C20.py](extracted/C20.py) |
| C21 | q1_gt_buggy | Spartan Dao | `Dao.depositLPForMember` | SUSPICIOUS | SAFE | 1/0/0 | — | [C21.py](extracted/C21.py) |
| C22 | q1_gt_buggy | Vader Pools | `Pools.lockUnits` | SUSPICIOUS | SUSPICIOUS | 1/0/0 | — | [C22.py](extracted/C22.py) |
| C23 | q1_gt_buggy | Vader USDV | `USDV.transferTo` | SUSPICIOUS | SUSPICIOUS | 1/0/0 | — | [C23.py](extracted/C23.py) |
| C24 | q1_gt_buggy | Vader Token | `Vader.transferTo` | SUSPICIOUS | SUSPICIOUS | 1/0/0 | — | [C24.py](extracted/C24.py) |
| C25 | q1_gt_buggy | Vader Router | `Router.borrowForMember` | SUSPICIOUS | SUSPICIOUS | 1/0/0 | — | [C25.py](extracted/C25.py) |
| C26 | q1_gt_buggy | VaderPoolV2 | `VaderPoolV2.mintFungible` | SUSPICIOUS | SUSPICIOUS | 3/0/0 | — | [C26.py](extracted/C26.py) |
| C27 | q1_gt_buggy | Visor RewardsHypervisor | `RewardsHypervisor.deposit` | SUSPICIOUS | SUSPICIOUS | 2/0/0 | — | [C27.py](extracted/C27.py) |
| C28 | q1_gt_buggy | Quixotic ExchangeV4 | `ExchangeV4.fillDutchAuctionOrder` | SUSPICIOUS | SUSPICIOUS | 4/0/1 | `HARD_RED_LINE_CONTRACT_SPENDER` ×2 | [C28.py](extracted/C28.py) |
| C29 | q1_gt_fixed | BendDAO (Fixed) | `IsolateLogic.executeIsolateLiquidate` | SAFE | SUSPICIOUS | 5/0/0 | — | [C29.py](extracted/C29.py) |
| C30 | q1_gt_fixed | Connext (Fixed) | `TransactionManager.addLiquidityFor` | SAFE | SAFE | 2/0/0 | — | [C30.py](extracted/C30.py) |
| C31 | q1_gt_fixed | ShadowFi (Fixed) | `ShadowFi.burn` | SAFE | SAFE | 1/0/0 | — | [C31.py](extracted/C31.py) |
| C32 | q1_gt_fixed | The Sandbox (Fixed) | `ERC721BaseToken.burn` | SAFE | SAFE | 1/0/0 | — | [C32.py](extracted/C32.py) |
| C33 | q1_gt_fixed | The Sandbox (Fixed) | `ERC721BaseToken.burnFrom` | SAFE | SAFE | 1/1/0 | — | [C33.py](extracted/C33.py) |
| C34 | q1_gt_fixed | AnyswapV6Router (Fixed) | `AnyswapV6Router.anySwapOutExactTokensForNativeUnderlying` | SAFE | SAFE | 2/0/0 | — | [C34.py](extracted/C34.py) |
| C35 | q1_gt_fixed | MapleLoan (Fixed) | `MapleLoan.makePayment` | SAFE | SAFE | 1/0/0 | — | [C35.py](extracted/C35.py) |
| C36 | q1_gt_fixed | xGamma / Visor (Fixed) | `xGamma.enter` | SAFE | SAFE | 2/0/0 | — | [C36.py](extracted/C36.py) |
| C37 | standard_protocol | OpenZeppelin ERC20 | `ERC20.transfer` | SAFE | SAFE | 1/0/0 | — | [C37.py](extracted/C37.py) |
| C38 | standard_protocol | OpenZeppelin ERC20 | `ERC20.transferFrom` | SAFE | SAFE | 1/1/0 | — | [C38.py](extracted/C38.py) |
| C39 | standard_protocol | OpenZeppelin ERC20Burnable | `ERC20BurnableUpgradeable.burnFrom` | SAFE | SAFE | 1/1/0 | — | [C39.py](extracted/C39.py) |
| C40 | standard_protocol | OpenZeppelin ERC721 | `ERC721.transferFrom` | SAFE | SAFE | 1/1/0 | — | [C40.py](extracted/C40.py) |
| C41 | standard_protocol | OpenZeppelin ERC721 | `ERC721.safeTransferFrom` | SAFE | SAFE | 1/1/0 | — | [C41.py](extracted/C41.py) |
| C42 | standard_protocol | OpenZeppelin ERC1155 | `ERC1155.safeTransferFrom` | SAFE | SAFE | 1/1/0 | — | [C42.py](extracted/C42.py) |
| C43 | standard_protocol | OpenZeppelin ERC4626 | `ERC4626.deposit` | SAFE | SAFE | 2/0/0 | — | [C43.py](extracted/C43.py) |
| C44 | standard_protocol | OpenZeppelin ERC4626 | `ERC4626.withdraw` | SAFE | SAFE | 2/1/0 | — | [C44.py](extracted/C44.py) |
| C45 | standard_protocol | Canonical WETH9 | `WETH9.withdraw` | SAFE | SAFE | 2/0/0 | — | [C45.py](extracted/C45.py) |
| C46 | standard_protocol | 1inch AggregationRouterV5 | `OrderRFQMixin.fillOrderRFQTo` | SAFE | SAFE | 2/0/1 | — | [C46.py](extracted/C46.py) |
| C47 | standard_protocol | AnyswapV6ERC20 | `AnyswapV6ERC20.transferWithPermit` | SAFE | SAFE | 1/0/1 | — | [C47.py](extracted/C47.py) |
| C48 | standard_protocol | Quixotic ExchangeV4 (ETH) | `ExchangeV4.fillSellOrder` | SAFE | SUSPICIOUS | 5/0/1 | `HARD_RED_LINE_CONTRACT_SPENDER` | [C48.py](extracted/C48.py) |

## 离线复算与交互浏览

以下命令均从仓库根目录运行。直接重放冻结图集会显示 43/48 个预期吻合，五个偏差保留原判。[图集](results/blind_suite.json)

```sh
PYTHONPATH=experiments/372-q1-minimal-auth-graph uv run --offline python -m q1_graph suite experiments/373-q1-blind-astra-eval/results/blind_suite.json
```

从 48 份原始脚本重新构图时，收集器会写入两份 JSON。以下命令在临时副本中重建，逐字节比较两份结果；两个 `cmp` 均无输出且退出码为零即与冻结文件一致。[收集器](collect_and_eval.py) · [输入指纹](manifest.json)

```sh
(
  set -eu
  exp=experiments/373-q1-blind-astra-eval
  replay_dir=$(mktemp -d)
  mkdir -p "$replay_dir/$exp/results"
  cp -R "$exp/extracted" "$exp/benchmark_registry.json" "$exp/collect_and_eval.py" "$replay_dir/$exp/"
  PYTHONPATH=experiments/372-q1-minimal-auth-graph uv run --offline python -B "$replay_dir/$exp/collect_and_eval.py"
  cmp "$exp/results/blind_suite.json" "$replay_dir/$exp/results/blind_suite.json"
  cmp "$exp/results/eval_summary.json" "$replay_dir/$exp/results/eval_summary.json"
)
```

启动本地图浏览器后访问 `http://127.0.0.1:8765`，按案例 ID 选择路径，查看源码、资金边及逐边覆盖证明或反例。C17 可查路径不可行的前提，C48 可查净付款守卫的取值。[预览入口](../372-q1-minimal-auth-graph/q1_graph/cli.py)

```sh
PYTHONPATH=experiments/372-q1-minimal-auth-graph uv run --offline python -m q1_graph serve --suite experiments/373-q1-blind-astra-eval/results/blind_suite.json --port 8765
```
