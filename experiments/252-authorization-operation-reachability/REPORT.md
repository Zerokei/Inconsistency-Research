# 实验 252 · 在给定配置下，业务操作有没有任何可通过鉴权的路径

按用户指定的历史 44 个根因重新筛查。除 #128、#130、#170 外，有 1 项源码可证明业务效果在正规授权路径上不可达（#11），有 1 项仅为候选（#109 的杠杆/清空场景），另有 3 项只对特定执行人存在障碍，36 项不符合。#11 的受信回调正常返回，它匹配的是身份分支导致业务效果不可达。若限定为鉴权必须 revert，新增已证项为 0。[44 项裁决与定位](review.tsv)

## 范围

取实验 245 冻结的 Scanner registry 247 余集。核对 44 个 finding 身份、说明哈希、80 份登记源码以及 registry 252 已登记的绑定。实验 248 发布后，#11、#35、#168 已计入正式覆盖，因此这 44 项在该版站点只余 41 项。#11 属历史名单中的新模式交集，不增加该版 Scanner 联合覆盖。[抽样与哈希](manifest.json) · [正式发布口径](../248-economic-credit-corpus/v2/RELEASE.md)

固定同一协议配置、业务阶段、对象和应产生的效果。允许换一个已获授权的执行者、使用代理转发或不同业务入口。更换资产、升级实现、改变既有授权、凭其他资产取得余额不等于完成原操作。若操作本身指定收款人或执行人，分别列出其边界。若正规的交易正常返回却因身份分支跳过效果，也单列该结果。评价参考用于识别 GT，证明采用源码和已登记配置；这次是回顾性排查。未部署或执行链上交易，未做全程序可达性求解。

## 原三案之外

**#11 TSURUWrapper，正规入金对应的包装发行不可达。** 操作是正常转入指定 ERC1155 的指定 id，按本次数量给本次存入者铸造包装币。构造函数固定 ERC1155 地址和 tokenID，且合约定义了数量换算。单笔真实回调的 sender 固定为该 ERC1155，校验 id 后执行 return。唯一按本次 ERC1155 数量铸币的语句位于其后。批量入口直接 revert。其余增发点分别处理构造初始分配、ERC721 入金和 unwrap 余数，没有一处结算这笔 ERC1155 入金。因此任何用户发起标准转入都不会得到这次入金的对应铸币。证明限于包装合约对受信回调的处理；未核实某一笔真实转入。该结果与登记的“非受信来源也可获发行”同属一个反向身份分支。[固定配置和兑换率](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1763) · [单笔、批量入口](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1833) · [余数处理](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1877)

**#109 MIMO，仅原报告提及而未具备完整源码路径的金库杠杆、清空功能保留候选。** 工厂直建的既有代理 P 不会被登记。按登记的 Factory 实现和 Registry 代码，Registry 唯一的写入使用这次新建的实例，补办时会得到另一代理。此点可证，但单凭它不能推出 P 没有执行金库业务的权限。实验 249 已证用户 U 直接调用 setManagement / setAutomation 会因漏登记而失败。此次核对了同一配置、同一金库及同样的设置参数：U 可以使用 P 的 owner-only multicall；其普通 CALL 使设置函数看到 sender=P。金库属 P 时，vaultOwner == msg.sender 的放行支成立。设置在 Action 合约本身写入，用同样参数仍须满足管理人名单或费率等业务条件。两个设置可排除“所有路径都因身份失败”。原案举例的 leverage / emptyVault 缺少完整消费端实现及身份检查，不能由这两项设置外推。[代理转发](../../datasets/test_cases/mimo-m6/buggy/MIMOProxyFactory.sol#L801) · [登记](../../datasets/test_cases/mimo-m6/buggy/MIMOProxyRegistry.eb1a5016.sol#L45) · [管理设置](../../datasets/test_cases/mimo-h2/buggy/contracts/actions/managed/MIMOManagedAction.sol#L33) · [自动化设置](../../datasets/test_cases/mimo-h2/buggy/MIMOAutoAction.sol#L1350) · [单路径复测](../249-receiver-followup-availability/REPORT.md)

## 主体和效果边界

| GT | 放行路径及其边界 |
|---|---|
| #92 Lens | 有专项关注许可的 Profile 可能无法自行取消，但 wrapped FollowNFT 的 owner 可以调用 removeFollower 清除同一关注关系。若操作要求“关注者单方面取消”，则需另记主体限定。[替代入口](../../datasets/test_cases/lens-m3/buggy/FollowNFT.sol#L4055) |
| #100 Maia | 同一到期头寸的 owner 可以通过 disputed guard 续押。非 owner 的独立续押权由注释声明。[入口与内部鉴权](../../datasets/test_cases/maia-2023-05-m19/buggy/UniswapV3Staker.sol#L9973) |
| #129 TraitForge | 在原见证的相同授权状态下，owner 已全局批准基金，owner 本人发起 nuke 即可通过两道鉴权。付款目标取自 msg.sender；这条路径覆盖销毁同一 NFT，但与“由指定代理领取款项”效果不同。后者还需证明独立的付款权。[身份与付款](../../datasets/test_cases/traitforge-m17/buggy/NukeFund.sol#L4032) |

已知三案也应保留各自的证明边界。#128 在既定绑定下，唯一的代数递增完成前必须经过必拒回调，完整入口到达换代阈值的见证仍待验证。#130 依赖审计仓库部署脚本的 ownership 移交；该案例目录未单独登记实例图。#170 的标准 Controller 将自身写入新市场的部署参数；其实现缺少相应转发。均以审计版本及给定配置为前提。[换代回执](../244-modifier-candidate-continuation/REPORT.md) · [所有权移交](../../datasets/test_cases/traitforge-m8/description/assets/evaluation-reference/r2/deployTasks.audit.ts#L51) · [Controller 绑定](../../datasets/test_cases/wildcat-h3/buggy/src/WildcatMarketController.sol#L238)

## 核验

在仓库根目录运行如下只读检查。对 #11 依次检查真实回调的身份关系及其与铸币条件的交集。对 #109 比较 owner 直调和代理普通 CALL 的身份检查。预期结果依次是 sat、unsat、unsat、sat。四项是从源码人工抽取的局部公式；其他入口和等效业务路径经源码审查。

```sh
z3 experiments/252-authorization-operation-reachability/controls.smt2
```
