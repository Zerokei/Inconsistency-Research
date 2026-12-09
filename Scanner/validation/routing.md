# A1 与 B3 冻结分流和终审核验

使用登记源码、本地 solc-js 和 Z3，调用 Scanner 的正常命令行重建证据包。核验器对每份历史请求重建原始序列化字节，核对请求与回执 SHA-256，然后在临时缓存中用相同的 Scanner 审阅入口离线回放。核验期间模型请求为 0。仓库根目录运行以下命令。加 `--samples` 只编译表中的八个入口，并对各阶段精确匹配及最终状态设断言。

```sh
repo="$PWD"
cd Scanner
UV_CACHE_DIR=/private/tmp/pair-uv uv run --offline python validation/routing.py "$repo" \
  --output /private/tmp/scanner-routing.json --workers 4
```

## 实际源码样例

| 家族 | 源码入口 | 核对的位置 | 离线分流与终审 |
|---|---|---|---|
| A1 | Spartan `SynthVault.depositForMember` [L2495](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2495) | 父入口 L2490，终审引用包含 L2497、L2507、L2575 | `concern` → `confirmed` |
| A1 | NFTX `NFTXVaultUpgradeable.mintTo` [L2128](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L2128) | 父入口 L2121 | `out_of_scope` → `filtered_decider` |
| B3 | Holograph `HolographOperator.init` [L6576](../../datasets/test_cases/holograph-m1/buggy/ERC721H.sol#L6576) | 解码 L6578、固定槽写入 L6588、读取 L7441、外调 L7175 和 L7225 | `concern` → `confirmed` |
| B3 | Centrifuge `InvestmentManager.file` [L369](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L369) | L369 的 `auth` 门槛，L370–371 的配置写入 | `concern` → `refuted` |
| B3 | NFTX `NFTXVaultFactoryUpgradeable.__NFTXVaultFactory_init` [L3349](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3349) | 配置写入 L3450，由本地 SMT 核对 | SMT 直送 → `confirmed` |
| B3 | NFTX `NFTXVaultFactoryUpgradeable.setFeeDistributor` [L3447](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3447) | L1838 的 owner modifier | `filtered_owner` |
| B3 | Spartan `Dao.setVaultAddresses` [L472](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L472) | 配置写入 L473 和 L474 | `compliant` → `filtered_decider` |
| B3 | GymVaultsBank `initialize` [L106](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L106) | 按登记的 Standard JSON 用 14 个源码文件同时编译，依据领取路径对配置地址的调用 | `concern` → `confirmed` |

## 冻结范围与证据边界

| 家族 | 精确静态入口 | 精确分流请求 | 精确终审请求 | Scanner 离线终态 |
|---|---:|---:|---:|---|
| A1 | 136/136，覆盖 167 个登记出现位置 | 136/136 | 21/40 | 96 分流排除，4 确认，15 排除，2 未决，19 缺当次请求的回执 |
| B3 | 172/172，按源文件和生产实例区分 | 86/86 | 41/41 | 69 owner 证明排除，8 初始化归并，54 分流排除，39 确认，1 排除，1 未决 |

- A1 使用 registry 247 的 208/209/211，冻结 136 份分流和 40 份终审。211 有 17 份终审预算为 4,000，旧协议采用不同的源码摘录。Vader 实例绑定和 Phoenix 历史执行证据属于独立的历史输入。`repayForMember` 提高到 16,000 后仍沿用旧证据包。核验器将这些请求按档案中登记的原参数重建，Scanner 本次终审只使用当次源码与 16,000 预算。
- B3 使用 registry 237 的 204/206/197，冻结 172 个源文件与生产实例绑定的入口、86 份分流及 41 份终审。95 份 SMT 检查与档案完全一致，含 9 份直送终审。单文件兼容路径遵循 204 的字段顺序，多文件按 206 的编译输入恢复文档及引用。多文件输出的 `document_line_map` 可以把模型引用的连续行号还原为源码文件与文件内行号。
- 混合 Solidity 版本的 A1 案例按每个已登记编译器分别扫描相同项目目录，再核对同一文件的输出。B3 按冻结范围显式选入的抽象宿主也计入 172 个入口。
- 输出 JSON 记录真实入口、静态证据与路径、逐阶段 SHA-256、缓存命中和缺口。结果用于核对移植工程与冻结开发样本。
