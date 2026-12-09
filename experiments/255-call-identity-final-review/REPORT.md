# 实验 255 · 调用身份不可达的终审复核

按实验 252 定义的既定配置和业务阶段、实验 254 的三个开发根因计分，直接报警从 0/3 提高到 **1/3**。#128 可以直接报，#130 缺本案 owner 绑定，#170 缺权限持有合约的运行期依赖。[逐项计分](scores.json)

| 计分单位 | 254 | 255 |
|---|---:|---:|
| 有目标候选或直接报警的案例 | 3/3 | 3/3 |
| 直接报警的案例 | 0/3 | 1/3 |
| 直接报警的目标操作 | 0/4 | 1/4 |
| 全部输出 | 8 条候选 | 1 条直接报警、7 条候选 |

## 输入和比较

沿用 registry_version 252，重新生成候选。三个包的 SHA-256、八条原始候选及旧版裁决均逐项比对。独立分析进程只收到匿名源码与本案绑定。GT、修复、部署脚本、案例编号和目标方法列表均不进入分析。回执产生后，按 254 报告中已有的根因与操作对应关系计分。三个案例均参与过规则设计。未访问外部模型、链或网络。留出集和全库 Precision 未测。[清单](manifest.json) · [输入准备](../254-call-identity-reachability/run.py) · [回执](results.json)

## 逐案终审

**#128，TraitForge 换代。** 旧版要求调用方无继承、只有一个运行期函数，且仅两条语句，唯一写入把一个布尔值置为 true。新版按标量状态声明枚举运行期写者，检查写入后的必经高层外调、callee 的 modifier 顺序和角色绑定。currentGeneration++ 是唯一运行期写入。它和 entropyGenerator.initializeAlphaIndices() 在同一顺序块，写入后不能提前正常返回。若回调因暂停提前失败，递增亦回滚；若通过暂停检查，onlyOwner 必拒 NFT。即使另一个地址能单独调用随机数合约，也无法提交 NFT 上的递增。相邻价格和映射可以有其他写者。[递增和回调](../../datasets/test_cases/traitforge-h6/buggy/EntropyGenerator.sol#L4682) · [回调入口](../../datasets/test_cases/traitforge-h6/buggy/EntropyGenerator.sol#L3809)

前缀解释器从同一映射单元的递增和阈值分支选出 generationMintCounts[1] = 10000 作为阶段前提。按构造赋值计算白名单截止时刻，取其后一秒，计算叶子并解释带参 modifier，再按源码报价 0.25 ETH 从 mintToken 重新解释。暂停和重入检查通过，最后停在 EntropyGenerator 的 owner 检查。forge 的配置未知，mintWithBudget 的循环未作具体见证。一个正常入口足以见证拒绝；所有入口均无法提交换代由唯一写点和回滚证明独立保证。[公开入口](../../datasets/test_cases/traitforge-h6/buggy/EntropyGenerator.sol#L4518) · [阶段分支和计数器](../../datasets/test_cases/traitforge-h6/buggy/EntropyGenerator.sol#L4617)

阶段值来自源码，是解释起点。回执没有证明从构造初态能连续成功铸造 10,000 次，也未证实实际部署曾达到此状态。若要求每项直接报警附有从部署到阶段的完整可达性证明，本次满足该条件的案例为 0/3。

**#130，Airdrop.allowDaoFund。** 开关写入前的 started 和 !daoAllowed 是业务条件。旧版的单语句要求会排除这种方法。即使两个条件都满足，本案的实例图仍为空。Ownable 构造器允许部署账户成为 owner；这种配置与输入相容，已启动且尚未放行 DAO 时，owner 亲自调用可以通过鉴权。NFT 转发同权限的其他方法无法排除账户持权。未借用同项目其他案例的角色边。[owner 初始化](../../datasets/test_cases/traitforge-m8/buggy/NukeFund.sol#L60) · [业务条件](../../datasets/test_cases/traitforge-m8/buggy/NukeFund.sol#L2636)

**#170，Wildcat 的关闭市场和调整供应上限。** 旧版把内存字段视为写回未明，并将利率、准备金率的其他写者算进关闭操作的障碍。新版对齐两个入口的实参和 helper 的形参，均追到 _state = state。关闭字段和上限字段的持久化路径可见。市场构造器从部署调用者取回 Controller 参数，包内的标准 Controller 实现返回自身。可以分析由这一实现创建的市场，本包没有具体实例绑定。标准 Controller 没有这两个方法的显式转发，但公开的 deployMarket 使用 LibStoredInitCode.create2WithStoredInitCode，包内没有该实现，不能穷尽以 Controller 身份发起的外部调用。两个操作均保留候选。[关闭市场](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L3290) · [上限设置](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L2805) · [写回](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L2572) · [缺实现的运行期调用](../../datasets/test_cases/wildcat-h3/buggy/src/WildcatMarketController.sol#L354)

## 反例和复算

九项内存对照覆盖撤去绑定、将 owner 改绑为调用者、另增目标字段写者、另增无关字段写者、写入前无条件拒绝、可选回调、外层 modifier 可以正常跳过函数体、移除匹配的计数递增、仅为关闭市场加入显式转发。另一个换代写者和必拒前置条件都会撤回 #128 直接报警，无关价格写入仍可直接报。增加关闭转发只消除关闭市场候选。[反例](controls.py) · [反例回执](controls.json)

在本目录分别运行以下命令，只读复算输入、分析结果、反例和计分。各脚本加 --write 才会重建相应产物。分析依赖实验 254 的发现器和解析器、241 的前缀解释器及本地 solc、Z3、js-sha3。

    uv run --offline python run.py
    uv run --offline python controls.py
    uv run --offline python evaluate.py
    shasum -a 256 -c SHA256SUMS
