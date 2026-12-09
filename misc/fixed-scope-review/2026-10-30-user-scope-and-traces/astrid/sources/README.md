# Astrid 链上实现源码包

本目录保存 Sourcify v2 返回的原始 JSON 响应，以及按合约地址展开的 Solidity 源码和 `metadata.json`。原始响应包含完整 compiler input；`source-manifest.json` 记录每份源码的 SHA-256、字节数、编译器版本、Sourcify match 类型和验证时间。

所有列出的地址都在攻击区块 `18448168` 的 EIP-1967 slot 或 victim proxy getter 中定位；对相同 proxy implementation 的 mapping 读取也在该区块执行。Sourcify 的 `runtimeMatch` 与 `creationMatch` 均为 `exact_match`。Sourcify 的验证时间晚于部署时间，表示这些字节码在随后被验证并精确匹配，不表示合约在验证日才部署。

| 地址 | 攻击时角色 |
|---|---|
| `0x4d5b4b9ccf52bbcfe7b71b3038d8577293779e0c` | AstridProtocol 实现 |
| `0x0e71a63a94ce1792c4cd13a5003258c1bcab61d1` | Astrid Delegator 实现 |
| `0x39f3e1a8cfb38e750732d1e99c76979f91574ccb` | 三个 Astrid RestakedETH receipt proxy 共用实现 |
| `0x5d25eef8cfedaa47d31fe2346726de1c21e342fb` | EigenLayer StrategyManager 实现 |
| `0xf97e97649da958d290e84e6d571c32f4b7f475e4` | EigenLayer DelegationManager 实现 |
| `0xef31c292801f24f16479dd83197f1e6aebb8d6d8` | EigenLayer Slasher 实现 |
| `0xdfda04f980be6a64e3607c95ca26012ab9aa46d3` | Astrid 配置的三种 Strategy 共用实现 |
| `0xa9f08c2df8e09b32eefa85f5ec459c040248b06c` | 数据集登记的另一份 AstridProtocol 源码地址，非 victim proxy |

攻击时需要补充的四份 EigenLayer 标准 JSON compiler inputs 单独保存在 `../eigenlayer-compiler-inputs/`：StrategyManager、DelegationManager、Slasher 和共同 strategy implementation。目录有各输入的地址、字节数、SHA-256 与 Sourcify 状态清单。AstridProtocol 的 `0xa9f08…` / `0x4d5b…` 漏洞实现源码只留在本次溯源证据目录，不属于 fixed 输入，也不应复制进 `fixed/`。
