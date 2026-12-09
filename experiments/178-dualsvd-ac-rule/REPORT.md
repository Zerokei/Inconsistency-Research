# DualSVD 公开 Access Control 候选规则在 19 个 GT 上的入口回放

registry_version 237。冻结[实验 177](../177-unguarded-critical-writes/REPORT.md)的 19 个尚未覆盖且符合第一类写入模式的 GT，评分对象为 21 个不同的公开问题入口。#3 包括两个代理升级入口，#21 包括两个经济参数 setter。内部根因函数和下游效果作为归因证据，不重复计分。每个 GT 扫描其问题入口所在的完整漏洞源码文件，共 19 份。扫描输入只含源码；返回后才按合约和函数定义核对 GT。

| 实际运行 | 成功返回的文件 | 全部候选函数定义（按文件计） | 问题入口入选 | GT 入选 |
|---|---:|---:|---:|---:|
| 原样作者脚本 | 0/19 | 无可用返回 | 不可计分 | 不可计分 |
| 仅修复遍历和空函数体处理 | 19/19 | 0 | 0/21 | 0/19 |
| 再映射直接调用名，保留原筛选条件 | 19/19 | 70 | 0/21 | 0/19 |

1. 原样规则在完整 AST 中遇到列表后继续调用 .values()，19 次均抛 AttributeError，没有返回候选。源码均由固定解析器在严格模式下成功解析。
2. 第一项诊断只让遍历正确走过列表并兼容无函数体的接口声明。19 份源码中所有 21 个问题入口均通过可见性条件，但它们的直接语句均缺少规则要求的 name 字段，敏感操作条件全部失败。
3. 第二项诊断把独立表达式语句中直接被调用的标识符或成员名映射到该语句的 name。例如将对象的 transfer(...) 映射为 transfer。保持原关键词、大小写和条件规则；不递归抽取赋值右侧、循环、复合条件中的调用，也不扩展同义词。15 个文件的其他函数合计入选 70 次，没有命中指定问题入口。没有复核其他候选的有效性，不能据此计算 Precision。

作者工件提供 AC 规则；未提供足以确定作者训练管线使用的逐语句 JSON 字段表示的生成入口。本次固定 @solidity-parser/parser 0.20.2。两个诊断均由本实验添加。结果不代表论文融合模型或学习型源码模型的性能。

## 各入口及漏筛原因

下表是补上直接调用名后仍未入选的原因。所有目标均未通过敏感操作关键词条件，权限保护判据尚未参与这些目标的淘汰。

| GT | 问题入口 | 入口源码中的操作 |
|---|---|---|
| #3 | [WellUpgradeable.upgradeTo](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L5000)、[WellUpgradeable.upgradeToAndCall](../../datasets/test_cases/basin-h1/buggy/WellUpgradeable.sol#L5011) | 两个入口都调用 _authorizeUpgrade 和 _upgradeToAndCallUUPS；升级槽写入在辅助函数中。 |
| #9 | [FeeSplitter.setCurves](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1307) | 直接给 curves 赋值。 |
| #20 | [AISPACE.setSwapPairs](../../datasets/test_cases/dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/buggy/MainContractFlattened.sol#L943) | 直接写 Pairs 映射。 |
| #21 | [AurumNodePool.changeNodePrice](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L573)、[AurumNodePool.changeRewardPerNode](../../datasets/test_cases/dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/buggy/MainContractFlattened.sol#L577) | 两个 setter 分别写建节点价格和奖励率。 |
| #27 | [cERC20.mint](../../datasets/test_cases/dc-bsc-0x9a1aef8c9ada4224ad774afdac07c24955c92a54-01-report/buggy/MainContractFlattened.sol#L316) | 通过 _mint 增发。 |
| #37 | [SimplePriceOracle.setOracleData](../../datasets/test_cases/dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/buggy/MainContractFlattened.sol#L2868) | 写资产对应的 oracleData 映射。 |
| #39 | [MintableAutoCompundRelockBonus.setToken](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3525) | 直接更换质押和奖励代币配置。 |
| #46 | [CurveSwap.approveToken](../../datasets/test_cases/dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/buggy/MainContractFlattened.sol#L2683) | 可见调用名为 safeApprove，授予 allowance 不在两个关键词中。函数声明位于基类 CurveSwap，经 LevToken 由 LevErc20 继承。 |
| #51 | [Token.mint](../../datasets/test_cases/dc-eth-0x418c24191ae947a78c99fdc0e45a1f96afb254be-01-report/buggy/MainContractFlattened.sol#L492) | 调用 _mint 向发起人增发。 |
| #59 | [EtherCartel.DrugDealer](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L22) | 直接把 ceoAddress 改为发起人。 |
| #65 | [EAI_TokenERC.EAI_TokenERC20](../../datasets/test_cases/dc-eth-0x9ef0eb9d97e4e7c8612d4e5aaf9201e35bd3670b-01-report/buggy/MainContractFlattened.sol#L33) | 直接重写总量、余额和元数据。三参数定义为登记源码中的真实入口。 |
| #85 | [MultiSourceLoan.mergeTranches](../../datasets/test_cases/gondi-m10/buggy/src/lib/loans/MultiSourceLoan.sol#L389) | 直接执行 _baseLoanChecks，合并逻辑在赋值表达式中，随后写入新贷款哈希并删除旧记录。 |
| #91 | [MinterReconstructed.mint](../../datasets/test_cases/landnft-v1/buggy/Minter.readable.sol#L27) | 直接的独立调用为 require，真正的 mint 在 for 循环中。本例使用登记的可读重建源码。 |
| #99 | [UlyssesRouter.addLiquidity](../../datasets/test_cases/maia-2023-05-h30/buggy/UlyssesRouter.sol#L4680) | deposit 在赋值表达式右侧，下游以 Router 资金出资并铸造 LP。 |
| #105 | [MapleLoan.makePayment](../../datasets/test_cases/maple-h1/buggy/MapleLoan.sol#L1501) | transferFrom 位于 require 的短路表达式内；_makePayment 在多变量赋值的右侧。GT 对应零金额分支。 |
| #110 | [LockManager.lockOnBehalf](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2707) | 直接调用 _lock；写旧仓位 unlockTime 在内部函数。 |
| #123 | [Dao.claimAllForMember](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L631) | claimForMember 位于循环和条件分支内，实际领取记账与权重变更在下游。 |
| #155 | [Router.listAnchor](../../datasets/test_cases/vader-m11/buggy/Pools.sol#L2657) | 直接调用 require、push、updateAnchorPrice，另有映射赋值；价格源登记没有关键词。 |
| #167 | [BasePoolV2.rescue](../../datasets/test_cases/vader-v2-m21/buggy/BasePoolV2.sol#L5627) | 直接调用 safeTransfer，区分大小写的 transfer 子串不能匹配 Transfer。 |

## 复核与复现

[逐次结果、AST 语句字段及其他入选函数](results.json) · [范围、输入与工件 SHA-256](manifest.json) · [作者规则原件](upstream/Access%20Control.py) · [原始发布地址](https://anonymous.4open.science/api/repo/HBSC-7904/file/get_rules/Access%20Control.py)。

从 manifest 指定的 npm 地址取得解析器并校验压缩包哈希，解压后使用 package/dist/index.cjs.js。从仓库根目录重放，将最后一个参数指向临时目录中的新文件；脚本校验规则、解析器和每份源码的哈希。相同 Node、Python 版本下可与 results.json 逐字节比对。

~~~sh
uv run --offline python experiments/178-dualsvd-ac-rule/replay.py \
  "experiments/178-dualsvd-ac-rule/upstream/Access Control.py" \
  /path/to/package/dist/index.cjs.js /tmp/dualsvd-ac-replay.json
~~~
