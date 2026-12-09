# Astrid 交易追踪复核

## 范围与结论

- 数据集案例：`dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report`，Ethereum mainnet。
- 攻击交易：[`0x8af9b5fb3e2e3df8659ffb2e0f0c1f4c90d5a80f4f6fccef143b823ce673fb60`](https://etherscan.io/tx/0x8af9b5fb3e2e3df8659ffb2e0f0c1f4c90d5a80f4f6fccef143b823ce673fb60)，block `18448168`，2023-10-28 10:41:35 UTC。DeFiHackLabs PoC [Astrid_exp.sol](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2023-10/Astrid_exp.sol) fork 到 block `18448167`，并直接指定受害协议 proxy `0xbAa87546cF87b5De1b0b52353A86792D40b8BA70`。
- 这笔攻击把现存在 Astrid proxy 的 stETH、rETH、cbETH 转给攻击者；攻击输入用三只攻击者自建伪 token 冒充 Astrid receipt token。交易页索引显示攻击者 EOA `0x792ec27874e1f614e757a1ae49d00ef5b2c73959` 调用攻击合约 `0xb2e855411f67378c08f47401eacff37461e16188`，同笔创建 `0x09f2544778001407ba1dff71fa22c37f77abb186`、`0x18d06dbf8e0926110c9202136a78c3ae151461db`、`0xe26d01d3c0167d668a74276b18d9af89e84cd910` 三个伪 token。Astrid proxy 发出 `WithdrawalClaimed`，并向攻击者发送约 `64.1760 stETH`、`39.1658 rETH`、`20.0004 cbETH`；随后同交易经 Curve/Uniswap 兑换，攻击者收到约 `127.7975 ETH`。这些事实说明攻击通过 Astrid 的提取/claim 路径直接取走持仓。
- 攻击者伪造 token 的 `stakedTokenAddress()` 和兑换数值；链上攻击交易本身没有给出 Astrid 的 EigenLayer manager、strategy、Delegator 或 RestakedETH 地址。攻击依赖 proxy 上已有可提取 LST 余额，没有经过 EigenLayer 取款流程。故不能把同一个 block 中 EigenLayer 的公共合约地址直接认定为 Astrid 实际绑定对象。

## 地址和版本归属

| 项目 | 地址 / 版本 | 证据状态 |
|---|---|---|
| Astrid 受害 proxy | `0xbAa87546cF87b5De1b0b52353A86792D40b8BA70` | PoC 指定；攻击交易的 `WithdrawalClaimed` 和 LST 转账涉及该地址 |
| 攻击时 victim proxy 实现 | `0x4D5B4B9Ccf52bBcFE7B71b3038D8577293779E0C` | archive RPC 在攻击 block `18448168` 读取 EIP-1967 slot，返回该 implementation 地址；Sourcify exact-match source/metadata 已保存 |
| 数据集登记地址 `0xa9f08…b06c` | `0xa9f08c2df8e09b32eefa85f5ec459c040248b06c` | 这是另一份已验证的 AstridProtocol 源码地址，不是受害 proxy。latest EIP-1967 implementation slot 为零，且其 verified bytecode 不是代理运行时代码；不可把它称为受害 proxy，也不能默认其代码就是攻击时的实现 |
| Astrid 攻击合约 | `0xb2e855411f67378c08f47401eacff37461e16188` | Etherscan 交易页显示由本笔 tx 创建 |
| 伪 receipt token | `0x09f254…bb186`、`0x18d06…461db`、`0xe26d…cd910` | Etherscan 显示本笔 tx 创建；PoC 对应 stETH/rETH/cbETH 的循环部署顺序 |
| 实际资产 | stETH `0xae7ab96520de3a18e5e111b5eaab095312d7fe84`；rETH `0xae78736cd615f374d3085123a210448e74fc6393`；cbETH `0xbe9895146f7af43049ca1c1ae358b0541ea49704` | PoC 与交易事件/转账 |
| 当前审阅 fixed 项目 | `astridfinance/astrid-contracts@2d02ccc4ed362b69cb7787b34b020cf59d023e86` | 项目源码中的修复版本；该提交日期为攻击后，不据此声称它曾部署到受害 proxy |
| Astrid EigenLayer StrategyManager | `0x858646372CC42E1A627fcE94aa7A7033e7CF075A`，实现 `0x5d25eef8cfedaa47d31fe2346726de1c21e342fb` | 攻击区块 victim getter 及 EIP-1967 slot；实现源码 exact-match 已保存 |
| EigenLayer DelegationManager / Slasher | `0x39053D51B77DC0d36036Fc1fCc8Cb819df8Ef37A` / `0xD92145c07f8Ed1D392c1B88017934E301CC1c3Cd`；实现分别为 `0xf97e97649da958d290e84e6d571c32f4b7f475e4` / `0xef31c292801f24f16479dd83197f1e6aebb8d6d8` | 攻击区块 StrategyManager `delegation()`、`slasher()` getter 及对应 EIP-1967 slots；源码 exact-match 已保存 |
| Astrid Delegator proxies | `0x620d03738c7cfac634ffcb7d27357b96b95b2bf1`、`0x4e172548a4d4024270892299ee176dbc33178aac`；共同实现 `0x0e71a63a94ce1792c4cd13a5003258c1bcab61d1` | 攻击区块读取 `delegatorsLength()==2`、两个数组项、各 `astridProtocolAddress()==victim proxy` 和 EIP-1967 slot；实现源码 exact-match 已保存 |
| Astrid RestakedETH receipts | stETH `0xd36306a5d6bfde4f57b5159c6518d93f171fe755`；rETH `0x37cfc2e83665d49364670dfea6d2dd4cb1215f22`；cbETH `0xe38149abc673a117abeb8af7d1ff3d0d1aa5af15`；共同实现 `0x39f3e1a8cfb38e750732d1e99c76979f91574ccb` | 攻击区块 `stakedTokens(token)` getter 和三个 EIP-1967 slot；实现源码 exact-match 已保存 |
| Astrid EigenLayer strategies | stETH `0x93c4b944D05dfe6df7645A86cd2206016c51564D`；rETH `0x1BeE69b7dFFfA4E2d53C2a2Df135C388AD25dCD2`；cbETH `0x54945180dB7943c0ed0FEE7EdaB2Bd24620256bc`；共同实现 `0xdfda04f980be6a64e3607c95ca26012ab9aa46d3` | 攻击区块 mapping getter 和三个 EIP-1967 slot；实现源码 exact-match 已保存 |

上述 EigenLayer addresses 是当前合约地址，但 Astrid 的 manager、delegation、slasher 和 strategy 绑定现已由攻击区块 getter 与 EIP-1967 slot 直接确认，不再只是候选。可对照 EigenLayer [官方源码仓库部署表](https://github.com/Layr-Labs/eigenlayer-contracts)；本记录中的历史 implementation 版本来自攻击区块 slot 和 Sourcify exact-match input。

## fixed 代码审查关联

- `AstridProtocol.sol` 的 `withdraw` 先从 receipt token 读取 underlying，再核对 `stakedTokens[underlying].whitelisted` 及 `restakedTokenAddress == input`；处理提款和 `claim` 再次核对 receipt 与登记关系。修补点在所审阅的项目 Solidity 源码内，不依赖 EigenLayer 实现或生产客户端代码。
- 攻击时 implementation `0x4D5B…79E0C` 的 Sourcify exact-match 源码已实际下载。其 `withdraw` 只验证 token 有代码、余额和 allowance，没有检查白名单；`_processWithdrawals` 和 `claim` 信任 request token 自报的底层资产及兑换率。
- 登记源码 `0xa9f08…` 的 Sourcify exact-match 源码已实际下载。它的 `withdraw` 已检查 token 自报 underlying 对应的 `whitelisted`，但没有要求 `stakedTokenMapping.restakedTokenAddress == _restakedTokenAddress`；`_processWithdrawals` 和 `claim` 也未做该身份绑定。fixed 版在提款登记、处理及领取环节重验 receipt 身份，修复了这个更窄的身份映射缺口；对攻击时版本而言，至少也会阻断其任意伪 token 提款。
- 以上七类链上实现（AstridProtocol、Delegator、RestakedETH、StrategyManager、DelegationManager、Slasher 和共同 strategy implementation）的 Sourcify exact-match response、完整 compiler input/source map 与逐文件 SHA-256 清单均落盘于 `sources/`。implementation 地址有攻击区块 storage-slot 证据，不以当前地址表推断。
- 每个 address 的来源文件数、逐文件字节数/SHA-256/`splitlines()` 行数、编译器版本及对应 RPC response/id 见 [source-chain-map.json](source-chain-map.json)；八个地址共有 200 份源文件。缺失的历史原始请求体由 curl 参数逐字段复原并明确标为 reconstructed，配对关系见 [rpc-attack-block-request-reconstruction.json](rpc-attack-block-request-reconstruction.json)。
- 针对 fixed context 需要补齐的只有四个 EigenLayer compiler inputs（StrategyManager、DelegationManager、Slasher、Strategy），保存在 `eigenlayer-compiler-inputs/`；不把攻击实现 `0x4D5B…79E0C` 或登记候选 `0xa9f08…` 作为 fixed 代码。
- 攻击区块两个 Delegator 和三个 RestakedETH proxies 的历史实现源码分别与现有 fixed `Delegator.sol`、`RestakedETH.sol` 完全字节一致（SHA-256 分别 `9d4df33c49bbd02034f1da956a1cd0bc89bfa5538500e1febb15a068c80ae3b9` 和 `4c801673f57f0dca15a6a138ae1020ead6e06c1f918945157d01678bcbd6f153`）；没有额外权限变化，也无需重复拷入 fixed。比较记录在 [delegator-restakedeth-fixed-source-comparison.json](delegator-restakedeth-fixed-source-comparison.json)。
- `Delegator.sol` 通过 `ASTRID_ROLE` 限制 AstridProtocol 对委托合约的控制；初始化/更新时将该角色给协议 proxy。
- `RestakedETH.sol` 的 `mint`、`burn` 都要求 `MINTER_ROLE`。其中 `burn(from, amount)` 可销毁指定账户余额，是受信任角色拥有的强权限。token 初始化只给治理 DEFAULT_ADMIN/PAUSER/UPGRADER；源码没有硬编码 minter 地址。该能力属于部署权限设计，不是本案伪造 receipt token 的利用路径，也不影响对 fixed 输入验证的判断。

## 结论与证据边界

地址与实现版本现已按攻击区块定位。攻击交易本身仍只证明伪 receipt-token 提现/领取，不证明任何 EigenLayer 权限被滥用；本案访问控制/输入身份问题是 AstridProtocol 不认证 caller-supplied receipt token。Manager、strategy、delegator 和 receipt 地址及历史实现仅用于给源码审阅补齐执行上下文，不构成独立漏洞结论。具体 `MINTER_ROLE` 授权地址无需为了判断这条输入验证修复而额外假设；该权限作为源码中的信任能力单独理解。

按 archive RPC 保存了攻击交易原始 receipt、攻击区块代理 EIP-1967 slots、manager/delegator/mapping getter 及外部协议实现 slots 的原始 request/response。攻击区块实现信息均来自 state query，不依赖 `Upgraded` 日志；公开节点不允许宽区间 `eth_getLogs` 查询，但这不影响这里读取的准确历史 storage/getter 状态。所有原始响应文件和来源已列在同目录。
