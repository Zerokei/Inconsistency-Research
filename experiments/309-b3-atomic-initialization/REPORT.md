# B3 工厂原子初始化证明

Scanner 0.3.10 在 B3 的静态筛选阶段接入三条针对已审阅源码的创建证明。沿用实验 308 的 registry 412 修订 2、91 个项目场景和 100 份编译配置。两组独立 FP 消警，5 个家族目标和 4 个家族外 GT 均保留。[结果](results.json) · [输入及指纹](manifest.json)

| 完整项目 B3 | 0.3.9 | 0.3.10 |
|---|---:|---:|
| 家族内 TP / 目标 | 5/5 | 5/5 |
| Other_TP | 4 | 4 |
| 独立 FP | 11 | 9 |
| 家族 Precision | 31.25%（5/16） | 35.71%（5/14） |
| 独立模型审查任务 | 161 | 159 |
| 唯一 Decider 请求 | 151 | 149 |
| 唯一 Taint 请求 | 58 | 56 |

## 三条创建证明

| 入口 | 结果 | 证据范围 |
|---|---|---|
| NFTX `NFTXVaultUpgradeable.__NFTXVault_init` | 静态消警 | 工厂 `deployVault()` 创建代理后立即初始化同一地址。业务金库登记和费用分配器调用都在初始化成功后。证明适用于该审计源码中使用该实现的工厂登记金库。 |
| NFTX `XTokenUpgradeable.__XToken_init` | 静态消警 | `InventoryStaking` 对 CREATE2 返回地址立即初始化。业务操作使用同工厂、同 salt 和同创建代码派生的代理地址。共享实现自身的存储和源码审计场景中的代理存储分别取证。 |
| Rubicon `BathToken.initialize` | 保留原报警及工厂路径证据 | 代理构造器执行初始化数据，构造返回后工厂才登记地址。实现地址可配置，`adminWriteBathToken()` 还可以登记从外部传入的地址。本次源码证明只覆盖实现绑定正确的工厂创建。 |

两个 NFTX 证明限定于审计版本的规范业务实例，排除独立交易插入首设的主张。Rubicon BathPair、NFTX 三个父组件的初始化，以及其他创建或升级路径均有各自的入口和状态。[结构化证明和源码位置](../../Scanner/scanner/config/b3-atomic-creation.json) · [静态分流](../../Scanner/scanner/rules/206-pipeline.cjs) · [原始 NFTX 裁决](../303-scanner-037-full-rescan/judgments/formal-c4-nftx.json) · [原始 Rubicon 裁决](../303-scanner-037-full-rescan/judgments/formal-c4-rubicon.json)

规则采用已审阅的版本化证据。扫描时核对编译器、审计配置、全量生产与依赖源码指纹、候选中的写入位置。审计场景下覆盖全部业务实例时标为 `filtered_atomic_initialization`；只覆盖部分路径时附上 `atomic_initialization_proof`，继续原有分流。对一份 NFTX 代理依赖只追加一行注释的对照中，两个候选继续送审，证明未跨源码指纹生效。历史合约地址、升级时点和未登记的创建路径仍需实例证据。[证明绑定](../../Scanner/scanner/rules/atomic-creation.cjs)

## 复测

从相同 Solidity 源码重跑 281 个候选位置。保留任务按原请求字节比对回执与报警身份，新增模型调用 0 次。5 个家族命中为 #9、#37、#39、#45 和 #74，4 个家族外命中为 #61、#73、#111 和 #125。基线的 12 份静态覆盖不完整编译配置和 1 项待核裁决继续记录在结果中。[逐场景记录](runs/) · [复测入口](retest.py) · [评估锁](evaluation-lock.json) · [0.3.9 运行源码备份](scanner-0.3.9.zip)

在仓库根目录运行 `PYTHONHASHSEED=0 uv run --offline python experiments/309-b3-atomic-initialization/retest.py --score-only` 可只读复核计分。省略 `--score-only` 会从冻结输入重跑并重建本实验的结果。
