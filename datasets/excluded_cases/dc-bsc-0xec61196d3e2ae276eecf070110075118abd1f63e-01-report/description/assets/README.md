# GROKD 源码可用性复核（2026-10-22）

本轮找到了原始公开 PoC、接口定义、公开第三方复现 trace、代理与代币的参考源码，但没有找回漏洞实现 `0xec61196d3e2ae276eecf070110075118abd1f63e` 的原始 Solidity。未修改网站分类、冻结数据或原始报告，也没有重新执行 EVM 复现。

## 已取得的材料

| 材料 | 可证明的内容 | 不能替代的证据 |
| --- | --- | --- |
| `GROKD_exp.sol` | 原始攻击复现与接口；直接调用 `updatePool`，改写奖励参数后领取、卖出奖励 | 漏洞实现的函数体及完整源码 |
| `public-reproduction-trace.txt` | 第三方复现在攻击前区块下的代理与实现调用关系，及参数写入后的可观察效果 | 本轮独立重跑或原始攻击交易 trace |
| `UUPSProxy.reference.sol`、`sourcify-proxy.json` | EIP1967 代理的转发机制 | `updatePool` 等业务实现；Sourcify 匹配替换了 CBOR，不能称为原编译配置的 exact match |
| `GrokDToken.reference.sol` | 关联代币的公开源码副本、税费和资金流上下文 | 奖励池实现；该文件不含 `updatePool` |
| `bscscan-implementation.json` | 浏览器实际观察到实现未验证，并取得其运行字节码 | 原始 Solidity |

完整材料 URL、文件哈希、地址角色和失败边界见 `provenance.json`。

## 原始 PoC 与地址关系

[DeFiHackLabs 原始 PoC](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2024-04/GROKD_exp.sol) 中：

- L15–53 定义池接口，L23 为 `updatePool(uint256, PoolInfo)`；`PoolInfo` 的三项字段为 `startBlock`、`endBlock`、`rewardPerBlock`。
- L61、L66 指向池／代理 `0x31d3231cDa62C0b7989b488cA747245676a32D81`。
- L90–94 把开始区块设为 0、结束区块推远，并把每区块奖励设为 `48_000_000 ether`。
- L99 存入 LP，L102 改写池参数，L113 更新奖励，L119–120 领取并卖出。

[第三方公开复现 trace](https://github.com/sanbir/evm-hack-registry/blob/main/2024-04-GROKD_exp/output.txt) 的 L242–243 显示：代理的 `updatePool` 委托调用候选地址 `0xec6119…` 的实现。L218–223 的 `depositFromIDO` 路径包含实际 LP `transferFrom`，不能把它照搬成“无入金创建质押”。

原始 PoC 头部提供两笔交易链接。浏览器读取[第一笔原始交易](https://bscscan.com/tx/0x383dbb44a91687b2b9bbd8b6779957a198d114f24af662776f384569b84fc549) 显示成功，区块为 37622464，时间为 **2024-04-06 12:20:26 UTC**。冻结数据记为 2024-04-12；两者不可直接混作攻击发生时间，本轮未改写原登记日期。

## 漏洞实现源码检索

- [BscScan 实现页](https://bscscan.com/address/0xec61196d3e2ae276eecf070110075118abd1f63e#code) 在浏览器中显示未验证，仅有字节码。BSC 精确相似搜索无匹配；放宽相似搜索最高只有 Medium，不能由此取得可确认等价的源码。
- [Sourcify 实现查询](https://sourcify.dev/server/v2/contract/56/0xec61196d3e2ae276eecf070110075118abd1f63e?fields=all) 未取得验证记录。
- [BscScan 代理页](https://bscscan.com/address/0x31d3231cDa62C0b7989b488cA747245676a32D81#code) 有 `ERC1967Proxy` 源码，但只有代理转发壳。Sourcify 提供的代理参考版本与链上字节码在替换元数据后匹配，不能作为漏洞本体源码。
- Sourcify 解析的代理当前实现为 `0xcFF590B31445133E0e5D5b10db9430E535A0072d`。当前配置不能替代攻击时实现的证据。
- 实现运行字节码 CBOR 指向 IPFS CID `QmTQfwny5ewKCaCbR8z1t467sRk6c4QhzUf3C2ToDAafgy`，编译器版本标记为 0.8.25。多个网关及浏览器尝试未取回内容，遭遇 403、验证页面、超时或收费限制。这只能说明本轮未取得内容，不能断言 CID 不存在。
- Routescan 不支持本次 chain 56 端点；Blockscout 官方链目录未列出 chain 56。这些不支持不能用于证明源码不存在。

冻结 `source_code/contract.sol` 为零字节。旧 `ground_truth.md` 中的 `setPoolParams(token, rate, fee)` 已标为示意代码，不能视为实际源码；原始 PoC 指向的是奖励池 `updatePool`，不支持将漏洞具体写成修改兑换比率或手续费率。

因此，现有材料足以继续研究攻击机制，但按本项目的源码输入口径，**尚不能认定漏洞实现的原始源码已经补齐**。

## 后续样本决定（2026-10-22）

用户确认按源码检测输入范围剔除 GROKD。已通过网站规范更新入口保存 `excluded`，不赋予 Pattern 标签，并从暂缓列表转为已复核的剔除案例。PoC、第三方复现 trace 和源码可用性记录保留在本地网页，明确标注不等同于漏洞实现源码；冻结数据与历史原件未改写。

- 更新输入：`exclusion-review-input.json`。
- 保存及保留性核验：`exclusion-site-validation.json`。
- 本地案例：[GROKD](http://127.0.0.1:18765/cases/dc-bsc-0xec61196d3e2ae276eecf070110075118abd1f63e-01-report.html)。
- `provenance.json` 保留前一阶段只读调查时的状态快照；本节记录随后授权的网站更新。已保存本地，未发布。
