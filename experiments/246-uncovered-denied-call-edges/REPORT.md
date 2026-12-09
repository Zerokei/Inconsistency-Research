# 实验 246 · 未覆盖 GT 中的调用边恒拒绝

在 Scanner 已发布选版的 44 个未覆盖根因中，只有 #128 可证明在所登记配置下，一旦执行到该调用边，callee 的指定鉴权一定失败。其余 43 项新增 0 个。此处“未覆盖”沿用 registry_version 247 的发布矩阵，联合覆盖 127/171。按稳定 case/finding 身份核对 registry_version 252 的源码与绑定，44 项来自 43 个案例目录。#129、#130 包含同项目代码，根因分别计数。[取样与源码哈希](../245-uncovered-economic-authorization/manifest.json) · [本次证据版本](manifest.json)

计数要求登记问题本身对应一个已有调用点。由调用点独立确定 callee 的调用帧、实参以及允许使用的实例绑定，再检查它们和鉴权的全部放行分支能否同时成立。把执行者预设成无权地址、选定一次失败的用户授权状态，或假设一条源码中没有的转发边，均不能建立恒拒绝。GT 用于匹配根因。证明取自登记代码和绑定，未读 fixed。80 个源码文件与冻结选样哈希一致；这批案例中已登记 v1 绑定的只有 #128、#129。这里进行的是根因归类，没有穷举每份源码中的所有其他调用边。[逐项判定、源码位置](review.tsv)

| 结果 | 数量 | 案例与证据 |
|---|---:|---|
| 调用边身份与 callee guard 矛盾 | 1 | #128 的换代函数直接调用 EntropyGenerator。外部帧中的 sender 是 NFT；目标 owner 绑定到不同的部署账户。即便更换外层用户，此等式仍不成立。[调用点](../../datasets/test_cases/traitforge-h6/buggy/EntropyGenerator.sol#L4690) · [guard](../../datasets/test_cases/traitforge-h6/buggy/EntropyGenerator.sol#L83) · [绑定](../../datasets/test_cases/traitforge-h6/description/assets/instance-bindings.json) |
| 正规转发边缺失 | 2 | #130 NFT 只转发 startAirdrop，未调用 allowDaoFund。#170 Controller 转发利率调整，但未转发 setMaxTotalSupply 和 closeMarket。[NFT 转发](../../datasets/test_cases/traitforge-m8/buggy/NukeFund.sol#L4433) · [Controller 转发](../../datasets/test_cases/wildcat-h3/buggy/src/WildcatMarketController.sol#L487) |
| 判定随授权、输入或上下文改变 | 5 | #92 已包装的 NFT 仍可由 owner 或获全局批准的执行者通过。#100 内部调用保留原 sender，owner 可通过。#129 基金前置检查允许单 token 批准；目标 burn 也有放行分支。#87 的有效身份取决于转发数据与 hook。#90 的合约门禁有白名单分支。[Lens](../../datasets/test_cases/lens-m3/buggy/FollowNFT.sol#L4042) · [Maia](../../datasets/test_cases/maia-2023-05-m19/buggy/UniswapV3Staker.sol#L10007) · [基金](../../datasets/test_cases/traitforge-m17/buggy/NukeFund.sol#L4037) · [Holograph](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L9389) · [YVault](../../datasets/test_cases/jpegd-m9/buggy/YVault.sol#L1001) |
| 登记缺失，缺少必拒边的证据 | 1 | #109 的 Factory 直建漏写 Registry.currentProxy，创建本身可成功。源码没有将漏登记状态固定为某一目标调用边唯一的鉴权结果；同项目已核的消费检查也允许 vaultOwner 本人。[工厂](../../datasets/test_cases/mimo-m6/buggy/MIMOProxyFactory.sol#L866) · [登记路径](../../datasets/test_cases/mimo-m6/buggy/MIMOProxyRegistry.eb1a5016.sol#L45) · [消费检查复核](../243-receiver-registry-role-evidence/REPORT.md) |
| 其余已登记根因 | 35 | 涉及额外放行、调用步骤可独立执行、资产或配置权限归属、状态更新等。逐项列有判定理由和源码位置。[逐项记录](review.tsv) |

## 局部证明与入口可达性

用 Z3 核对了 #128 的局部身份等式。仅含调用帧与登记绑定时为 sat，加入目标 guard 的放行条件 owner == sender 后为 unsat。结论限定于登记配置；进入 callee 且运行到 onlyOwner 时一定无法通过。实验 244 的两个 mint 前缀是条件路径，仍缺同一状态下满足所有入口业务条件的见证。这次没有产生新的端到端命中或发布覆盖数。该 SMT 输入是人工从源码与绑定转录的等式，未对其余 43 项运行全程序求解。[局部 SMT 输入](edge.smt2) · [实验 244 运行结果](../244-modifier-candidate-continuation/REPORT.md)

从仓库根目录运行以下只读核验，预期输出依次为 sat、unsat。归类表来自人工回顾性复核，不能用这两次 SMT 查询复现逐项分类。

```sh
z3 experiments/246-uncovered-denied-call-edges/edge.smt2
```
