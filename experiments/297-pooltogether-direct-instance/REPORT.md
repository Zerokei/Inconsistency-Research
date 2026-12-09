# PoolTogether #115 的同链 relayer 配置

Scanner 0.3.6 能读出同链部署中 `RngRelayAuction.rngAuctionRelayer` 指向 `RngAuctionRelayerDirect`。在八月的完整审计范围中，加入这条配置前后，A2 都没有为 `RngRelayAuction.rngComplete` 生成候选。[逐项结果](results.json)

## 部署依据

审计提交锁定的 draw-auction 版本是 `f1c6d14a`。项目的 `DirectIntegration.setUp` 第 46 行创建 Direct relayer，第 54 行把该实例传给拍卖合约的构造函数。第 73 行的正常流程由同一个 Direct 实例调用这场拍卖。生产合约把构造参数写入 `address public immutable rngAuctionRelayer`。这条绑定适用于同链测试配置，测试材料仅用来确定实例身份。链上部署没有在本轮取样。[测试原文](evidence/DirectIntegration.t.sol.txt#L46) · [生产合约赋值](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L10439) · [登记的案例绑定](../../datasets/test_cases/pooltogether-draw-h2/description/assets/instance-bindings.json)

## 静态对照

两次运行均采用八月原审清单和 solc 0.8.19。17 份生产源码和 97 份依赖全部编译成功。两次的三个候选位置完全相同。Scanner 将项目的 A2 分析标为 `incomplete`，两份回执各有相同的 22 条调用解析缺口。实验 295 已在同一生产范围逐阶段定位 #115，Direct 到 `rngComplete` 的调用边存在，筛选停在 `no_address_relation`。[输入与指纹](manifest.json) · [原范围的阶段记录](../295-project-input-recovery/relay-stages.json)

| A2 输入 | 实例状态查询 | 项目静态候选 | `rngComplete` 候选 |
|---|---|---:|---:|
| 原审源码 | 未提供实例配置 | 3 | 0 |
| 同一源码和同链部署配置 | `known → RngAuctionRelayerDirect` | 3 | 0 |

A2 目前从生产源码构建调用边并筛选地址关系，只把进入 `review` 的入口交给后续阶段。补充的绑定能够回答“接收方认哪个调用者”。要用于筛选，A2 需要在决定是否保留这条边时读取接收方的绑定，并核对它指向的实例是否与边上的调用方一致。函数是否实际执行调用者检查仍需后续判定。[A2 入口](../../Scanner/scanner/detectors.cjs#L67) · [实例读回](receipts/state.json) · [无绑定回执](receipts/without.json.gz) · [有绑定回执](receipts/with.json.gz)

复测可导出登记的 `pooltogether-august` 项目，将测试原文按配置中 `evidence.setup.path` 的相对位置复制到导出的项目根。在同一项目、编译器、范围和构建配置下运行两次 `scanner scan --static-only --detectors A2`，第二次加 `--instance-state` 并指定下列配置。两份输出使用独立目录。[项目输入](../../datasets/scanner_inputs/r405/projects/pooltogether-august/provenance.json) · [Scanner 场景配置](scenario.json)
