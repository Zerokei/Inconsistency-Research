# Orbit Chain · EthVault：历史实现源码与攻击根因复核

复核日期：2026-10-22。仅恢复源码、保存证据并重新分析；未修改冻结数据、网站分类或线上发布。

## 结论

已获取实际历史实现的公开验证 Solidity，非反编译或手工还原。攻击前区块的代理指向 `0xc3430bc8c2c05fc6b42114bf7f82a3e2f3ee9454`，其 `getVersion()` 为 `EthVault20230511A`。

这笔 WBTC 提款中的七份签名对实际提款摘要恢复出七个不同、非零的历史 owner；历史门槛为 7，owner 总数为 10。直接查询七个地址的 `isOwner` 映射也全部为真。现有证据不支持“无效签名、签名人数不足或重复签名绕过 _validate”的归因。

异常提款获得了足额的密码学有效批准。签名如何被产生或取得仍未确定，不能仅凭这些链上数据归因为私钥泄漏，也不能把签名有效等同于签发者主观上知情同意。

## 1. 历史实现的对应关系

- Vault：`0x1bf68a9d1eaee7826b3593c20a0ca93293cb489a`。
- 分析交易：`0xe0bada18fdc56dec125c31b1636490f85ba66016318060a066ed7050ff7271f9`，WBTC 提款，回执成功。
- 实际交易区块：18908050；历史查询及模拟基准：18908049。
- 历史区块哈希：`0x51e2ae8dd02a83a2bc6d331fa1ba36efd5a4f15689accd6a0e61bc524a9efe9d`。
- 历史 `implementation()`：`0xc3430bc8c2c05fc6b42114bf7f82a3e2f3ee9454`。
- 历史 `getVersion()`：`EthVault20230511A`。
- 实现历史 runtime 长度：23556 bytes；SHA-256：`9861b5152dd002b0df698053ae9cd93441cca8f3636c08837aaba1e9c21d46e0`。

[原始历史 RPC 批量响应](evidence/historical-state-batch.json)和[初始实现查询、交易及回执](evidence/mevblocker-initial-rpc.json)均已保留。部分端点不支持历史读取或拒绝请求的响应也一并保存，最终成功查询使用 `https://rpc.mevblocker.io`。

## 2. 获取到的源码与验证

主引用文件：[EthVaultImpl.sol](source/EthVaultImpl.sol)，627 行（含末尾空行）。

Etherscan、Blockscout、Sourcify v2 三方返回的源码经换行归一化后相同，ABI 一致。公开编译设置为 Solidity `0.5.0+commit.1d4f565a`、优化开启/1 run、Byzantium。

- Etherscan 页面显示 Source Code Verified Exact Match。
- Sourcify 返回 `match`，不是 `exact_match`。其编译结果与历史 runtime 的前 23513 bytes 相同，仅最后 43 bytes 的 CBOR 元数据有差异。
- 历史 RPC 获取的实际 runtime 与验证服务返回的链上字节码逐字节一致。
- 本轮核对了验证服务的编译输出，没有独立运行本地 Solidity 编译器。

原始响应、标准 JSON 编译输入、ABI 和源间比较见 [retrieval/SOURCE_PROVENANCE.md](retrieval/SOURCE_PROVENANCE.md)、[三方比较](retrieval/c343-cross-source-checks.json)和 [Sourcify 响应](retrieval/sourcify-v2.json)。

旧冻结 `EthVault.impl.sol` 的版本为 `1028`，withdraw 是 10 参数、selector `0xb0c97919`；实际新实现是 11 参数，包含 `bytes data`，selector `0x2ac5ab1b`。此前的 ABI 不一致已定位为源码版本问题，旧实现不应作为这笔攻击的确切源码。

## 3. 实际授权检查

以 [EthVaultImpl.sol](source/EthVaultImpl.sol) 原行号为准：

| 行号 | 实际行为 |
| --- | --- |
| 474–486 | 11 参数 withdraw，与 PoC 接口一致 |
| 487–490 | 检查 bytes32s、uints 与源地址长度 |
| 492–493 | 检查 govId/目标域和认可源链 |
| 496 | 把 hub、源链、目标链、源地址、接收者、token、bytes32s、uints、data 编入 SHA-256 摘要 |
| 498–499 | 拒绝并登记已使用提款摘要 |
| 501–502 | 统计验证者，并执行 `validatorCount >= required` |
| 569–589 | ecrecover 恢复地址，只计认可 owner，按地址拒绝重复 |
| 599–607 | 检查实际 ETH/ERC20 余额并转账 |

因此，不能因为 `_validate` 辅助函数仅返回计数，就认为提款入口没有检查门槛；也不能把公开 relay 提交者与真正提供批准的 signer 混为一谈。

## 4. PoC、实际交易与七份签名

[公开 PoC 原文](audit/OrbitChain_exp.sol)的全部 11 个参数与实际攻击交易一致，实际 input 解码后重编码逐字节一致。

按第 496 行的规则重算提款摘要为：

`0x8df324c6d9450793ff2e0e75391e0b3117f55bfdd6d377974e6797ffbf7b763d`

七份签名恢复出的地址互异、非零，全部 low-s；它们既属于历史 getOwners 的十名成员，历史 isOwner 映射也全部为真。历史 required=7，所以该笔请求满足链上所设置的签名门槛。

完整字段、原始打包消息、govId、签名者地址、成员资格见 [signature-check.json](audit/signature-check.json)。离线复核脚本为 [check_signatures.py](audit/check_signatures.py)。

## 5. 历史 eth_call 验证

在攻击前区块，对实际 calldata 做只读 eth_call；没有签名或广播新交易，模拟状态变化不会提交。

| 场景 | 结果 |
| --- | --- |
| 原交易七份签名 | 成功 |
| 空签名 | 回滚 |
| 只保留一份或六份 | 回滚 |
| 同一签名者重复七次 | 回滚 |
| 七份无效签名 | 回滚 |
| 原签名、金额减少一个最小单位 | 回滚 |
| 原签名、接收者替换 | 回滚 |
| 原签名、data 替换 | 回滚 |
| 只替换提交交易的 relayer，保持已批准消息不变 | 成功 |
| 同一提款在实际攻击区块结束后再次模拟 | 回滚 |

同时直接查询七个 signer 的 isOwner 均为真；提款摘要的已使用状态从攻击前的 false 变为攻击后的 true。共 20 项查询/模拟检查均符合预期。

原始请求/响应：[historical-counterfactual-rpc.json](evidence/historical-counterfactual-rpc.json)；机器可读结论：[historical-validation.json](evidence/historical-validation.json)；复核脚本：[check_historical_calls.py](evidence/check_historical_calls.py)。

这些是公共历史 RPC 的只读模拟，不是本地 Foundry fork 测试；它们支持本笔提款和所选参数变体的结论，不构成全合约安全证明。

## 6. 根因边界及当前研究判断

可以确认的是：该笔异常 WBTC 提款携带了满足当时 7/10 门槛的七个认可地址签名，链上验证没有出现本轮所测试的空凭证、不足人数、重复计数或沿用签名篡改参数旁路。

尚不能确认的是：这些签名为何会针对异常提款出现。私钥被盗、签名服务受控、被诱导签发或其他原因，需要独立的链下证据。不能把“密码学有效”表述成“签发者知情同意”，也不能仅凭提款成功断定 Solidity 验签缺陷。

这次已解决“实际历史实现源码是否对应”的问题；事件中签名批准的来源仍是未解决部分。因此不能按数据集的 `flawed sign bypass _validate` 描述直接确认为源码权限漏洞。本次不修改候选状态或分类。

## 7. 公开来源

- [实现 Etherscan](https://etherscan.io/address/0xc3430bc8c2c05fc6b42114bf7f82a3e2f3ee9454#code)
- [实现 Blockscout 原始接口](https://eth.blockscout.com/api/v2/smart-contracts/0xc3430bc8c2c05fc6b42114bf7f82a3e2f3ee9454)
- [实现 Sourcify v2](https://sourcify.dev/server/v2/contract/1/0xc3430bc8c2c05fc6b42114bf7f82a3e2f3ee9454?fields=all)
- [实际攻击交易](https://etherscan.io/tx/0xe0bada18fdc56dec125c31b1636490f85ba66016318060a066ed7050ff7271f9)
- [DeFiHackLabs PoC](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2024-01/OrbitChain_exp.sol)
- [项目 2024-01-25 声明](https://medium.com/orbit-chain/official-statement-regarding-orbit-bridge-exploit-551928f3dc52)
- [项目 2024-02-14 恢复方案](https://medium.com/orbit-chain/orbit-bridge-exploit-asset-recovery-and-ecosystem-normalization-plan-draft-3aa7ac2a6e4a)
