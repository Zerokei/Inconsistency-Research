# B2 鉴权地址写入核验

按实验 86 的请求和回执指纹核对源码位置、证据包和裁决。

从仓库根目录运行，使用 `--samples` 可快速核对表中样例及预期终态。

```sh
repo="$PWD"
cd Scanner
UV_CACHE_DIR=/private/tmp/pair-uv uv run --offline python validation/role.py "$repo" \
  --output /private/tmp/scanner-role.json
```

| 家族 | 源码入口 | 防御性证据 | 冻结回放 |
|---|---|---|---|
| B2 | Aurora `Owned.setOwner` [L31](../../datasets/test_cases/dc-eth-0xcdcfc0f66c522fd086a1b725ea3c0eeb9f9e8814-01-report/buggy/MainContractFlattened.sol#L31) | owner 写入与其后 `onlyOwner` 的读用相关 | `confirmed` |
| B2 | NFTX `NFTXVaultUpgradeable.setManager` [L2115](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L2115) | L2116 执行 `onlyPrivileged` 后才写入，声明见 [L2488](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L2488) | `excluded` |
| B2 | OpenLeverage `RewardVault.initialize` [L54](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy/RewardVault.sol#L54) | L56 写入、同案 `Adminable` [L23](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy/MainContractFlattened.sol#L23) 条件、入口文件 L178 效果按原始顺序提交 | `confirmed` |

| 家族 | 冻结位置 | 当前请求精确匹配 | 精确回放终态 |
|---|---:|---:|---|
| B2 | 46/46，包含 43 个主位置与 3 个版本别名 | 43/43 | 31 确认，2 排除，5 未决，5 截断 |

B2 的证据引用按写入、鉴权条件、保护效果的首次发现顺序组装。输出保留静态位置、原请求 SHA-256、回执状态、引用差异及终态。

B2 在单源码与原登记同案例组合上精确重建 41/43 份请求。Behodler `setDAO` 和 MIMO `initialize` 分别在显式提供冻结的两份修订后重建完全一致的任务。合并编译失败时，语法视图只通过显式导入和同版本唯一的类型化同名声明连接已选源码，保留语法回退标记。
