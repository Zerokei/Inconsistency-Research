# 实验 295 · 审计范围、历史源码与原编译器

在上一轮差距中，八项被归因为范围、源码或编译。Scanner 0.3.6 用相同的 Detector 规则重跑七组项目输入，其中 **五个根因在登记函数恢复了静态候选**。另有一项在不同的正式审计中生成候选，一项已经定位到下游的静态筛选，一项仍缺原始 Solidity。评分基于 registry 405 的冻结样本，三份新取得的物理槽值快照登记在 registry 406。此次模型请求为零。[逐项结果](results.json) · [原扫描回执](reports/) · [实验清单](manifest.json)

| 登记根因 | 原来缺失的证据 | 同范围复测 |
|---|---|---|
| NOVO #29 | NOVO 的源码能说明它调用 NFT，单凭类型不能证明是哪个 NFT 部署。BSC 区块 18,225,002 的 getter、打包地址字段与下游代理实现槽确定了具体的 NovoNFT。 | B1、B2、B3 均在 `NovoNFT.initialize` 第 1823 行生成候选。 |
| ALP · Apollo Vault 首次初始化 | 外层 StableCoinVault 的生产范围没有包含底层实例。BSC 区块 36,727,073 的 `getVaults()` 和数组首元素指向同一个代理，其实现是 ApolloXBscVault。 | B1、B3 均在 `ApolloXBscVault.initialize` 第 27 行生成候选，与外层金库的初始化是两个入口。 |
| DODO · FeeRateModel 首次 owner | DVM 中的接口转换只限定了类型。Ethereum 区块 12,000,000 的 getter 与实际地址槽均指向经验证的 FeeRateModel。 | B2 在 `FeeRateModel.initOwner` 第 44 行生成候选。B1 只报了 `DVM.init`。目标方法声明在 FeeRateModel 继承的 InitializableOwnable 中。区块取证确立了部署关系，首次初始化窗口仍属独立的历史前提。 |
| WalletLibrary #169 | 源码由 solc 0.4.10 验证，评测时经过 0.4.17 的兼容入口，原始汇编未通过。 | 原编译器核对 32 项 ABI。B1 从旧版声明树恢复 `initMultiowned` 第 107 行和 `initWallet` 第 219 行，按一个根因统计。 |
| Vader V1 H-19 | 原审仓库在生产源码里导入 `hardhat/console.sol`，没有依赖锁文件。 | 保留 20 份生产源码，补一份编译依赖后 20/20 取得类型信息。C2 在 `Vault.harvest` 第 101 行生成候选。这是非目标根因，版本 Hardhat 2.8.3 属于已验证的兼容构建。 |
| PoolTogether 八月 #115 | 原评测缺 30 处导入。两个构建即使引用相同的库文件，也可能把其下游导入解析到不同版本。 | 17 份生产文件及 97 份依赖全部通过 solc 0.8.19。A2 找到 Direct relayer 到 `RngRelayAuction.rngComplete` 的调用边，地址关系筛选返回 `no_address_relation`。 |
| PoolTogether 八月 #116 | 八月原审清单没有列 PrizePool，七月把它列为生产目标。 | 八月的两个 PrizePool 副本都保持依赖角色。七月 B1 在 `PrizePool.setDrawManager` 第 299 行生成候选。两次审计固定不同 Git 提交，构造赋值和整个 setter 均与登记实现对应。 |
| LAND #91 | 已绑定到历史 Minter 的 1,038 字节 runtime 和研究重建文本，缺可重编译并对应部署的原始 Solidity。 | Sourcify 无匹配记录。固定 CID 的公开网关没有返回可验证的元数据，其他来源也未取得原始源码。该项保留为“源码缺口”。[原始运行字节码绑定](../../datasets/test_cases/landnft-v1/description/assets/reconstruction/r3/runtime-binding.json) · [本次来源回执](archive/land-source-queries.json.gz) |

**#115 可以用一次范围消融解释。** 完整审计有两个具体 relayer，`RngAuctionRelayerDirect` 与 `RngAuctionRelayerRemoteOwner` 都继承 `RngAuctionRelayer`。接收方以普通 `address` 保存 `rngAuctionRelayer`，A2 使用的名称证据无法唯一指向 Direct。仅从原清单移去 RemoteOwner 这个并列实现，调用边不变，地址筛选就从 `no_address_relation` 变为 `review`。旧组件的三份生产文件也只有 Direct。正式结果采用全部 17 份；这一步发生在 Decider 之前。[三组阶段对照](relay-stages.json)

DODO 的两个 Detector 读取同一个 `FeeRateModel.sol`。部署 ABI 含 `initOwner`，实际声明落在文件的父合约段。B2 会枚举生产合约实际暴露的继承入口，B1 的初始化枚举会跳过依赖段中的声明，因此这次 B2 有该候选，B1 的唯一候选仍是 `DVM.init`。[部署的声明范围](../../datasets/scanner_inputs/r405/projects/members/dodo-fee-model/build.json) · [B1 的入口枚举](../../Scanner/scanner/rules/99-init.cjs)

## 后续扫描怎样选择输入

Code4rena 的生产文件由当次原审清单决定。编译导入按照项目锁定的 Git 提交和每个子项目的 remapping 解析；合并文件前还要核对整个导入图。部署项目按指定历史区块组织。先由 getter 和物理槽绑定实例，再核实代理的实现，最后用原编译器重新生成运行字节码。对 Sourcify 的部分匹配，验证程序只接受位于已核验边界的编译器元数据差异和编译器标出的不可变量。取证的三项中 Apollo 是完整匹配，NOVO 与 DODO 的实现属于可执行代码匹配。[五份验证回执及历史读数](archive/) · [历史源码成员](../../datasets/scanner_inputs/r405/projects/members/)

所有 Detector 读取同一份生产清单。每个编译配置的回执保留兼容与不可用的源码，项目报告另列每个生产文件在自身编译配置下的结果。NOVO、ALP、DODO 的生产文件在各自登记版本中分别为 3/3、3/3、2/2 取得类型信息。旧版 solc 只返回声明树时，报告标记为 `legacy_declarations`。具体选择与核验入口见[项目输入索引](../../datasets/scanner_inputs/r405/projects/index.json)和[Scanner 使用说明](../../Scanner/README.md)。

三个相关地址字段及其读数分别保存在 [NOVO 快照](../../datasets/test_cases/dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report/description/assets/storage-snapshots/project-addresses-r1.json)、[ALP 快照](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/description/assets/storage-snapshots/project-addresses-r1.json)和 [DODO 快照](../../datasets/test_cases/dc-eth-0x051ebd717311350f1684f89335bed4abd083a2b6-01-report/description/assets/storage-snapshots/project-addresses-r1.json)。每份记录的有效时点是指定区块末。源码、代理角色、生产范围和部署读数留在各自的输入或来源记录中。GT 标签在扫描返回后才参与问题函数匹配。

在仓库根目录执行下面的核验。加 `--rerun` 会重新执行七组本地静态扫描和 #115 的三组对照。变更前后的 148 和 149 份实现文件分别按指纹冻结。[0.3.5 源码](scanner-0.3.5.tar.gz) · [0.3.6 源码](scanner-0.3.6.tar.gz)

```sh
uv run --offline python experiments/295-project-input-recovery/verify.py
```
