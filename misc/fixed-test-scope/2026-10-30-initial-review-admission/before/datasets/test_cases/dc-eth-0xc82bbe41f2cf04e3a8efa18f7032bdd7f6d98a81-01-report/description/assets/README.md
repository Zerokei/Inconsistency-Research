# TIME / Forwarder：补齐 callee 后的根因复核

复核日期：2026-10-22。对应候选 `dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01`。本次保存完整 callee 与证据，未修改网站分类或冻结数据。

## 结论

这是 **TIME 下游合约中 ERC-2771 身份恢复与 multicall 的集成错误**。Forwarder 的签名、nonce 校验存在且本次签名有效；攻击者没有伪造外层 `req.from`。TIME 在 self-delegatecall 后，仍把 `msg.sender` 当作可信 Forwarder，却从被替换的子调用数据中重新读取发送者地址，因而接受了攻击者自行附加的交易池地址。

`burn(uint256)` 原本只销毁 `_msgSender()` 自己的余额。这条身份绑定因上下文失真而失效，结果成为未经交易池授权的代币销毁。不能将根因写成 Forwarder.execute 缺少 onlyOwner、签名无效，或者 burn 原本可以任意指定 from。

## 找到的 callee 与历史对应关系

| 角色 | 地址 / 证据 |
| --- | --- |
| 数据集中的 Forwarder | `0xc82BbE41f2cF04e3a8efA18F7032BDD7f6d98a81` |
| 实际接收请求并持有代币状态的 TIME minimal proxy | `0x4b0e9a7da8bab813efae92a6651019b8bd6c0a29` |
| TIME 原始 TokenERC20 实现 | `0x303A41300BAEb37A1028Af017B17B8A6edC3066a` |
| 被冒充并销毁余额的 TIME/WETH 池 | `0x760dc1e043d99394a10605b2fa08f123d60faf84` |
| 请求中经过签名认证的 from | `0xa16a5f37774309710711a8b4e83b068306b21724` |

[TIME 原始部署交易](https://etherscan.io/tx/0xa5b20b62bb05673b66aae01c2e0e4d53e96a9e767b9cc0020f41756d348e12c4) 的工厂调用参数和 `ProxyDeployed` 事件均指向上述实现；初始化参数明确将数据集中的 Forwarder 设为可信转发器。部署区块 17319333，早于攻击区块 18730463。

已保存实现的 **38 个完整 Solidity 源文件**、ABI、metadata、标准编译输入及原始网页/API 响应。TIME 页面、实现页面与 Sourcify 三份源码逐字一致；Sourcify 报告实现的 creation/runtime 均 exact_match，返回的重编译字节码与链上字节码相同且无 transformations。详见 [callee/README.md](callee/README.md)、[callee/validation.json](callee/validation.json)。未独立本地重编译，未取得攻击区块的原始 proxy runtime；历史对应依据为原始部署记录与 minimal-proxy 识别。

## 调用路径与代码依据

```text
攻击者签署自己的 ForwardRequest
  → Forwarder.execute(request, signature)
  → TIME.multicall([burn(amount) || 池地址]) || 已认证的 request.from
  → self-delegatecall(burn(amount) || 池地址)
  → ERC2771Context._msgSender() 返回池地址
  → _burn(池地址, amount)
```

1. **外层身份认证正确执行。** [Forwarder.verify/execute](../../../datasets/DeFiHackLabsCVEs/eth@0xc82BbE41f2cF04e3a8efA18F7032BDD7f6d98a81/source_code/MainContractFlattened.sol#L350) 将 from、to、value、gas、nonce 与 data 全部纳入签名哈希，要求签名恢复结果等于 from，并校验 nonce。调用下游时，在完整 req.data 末尾追加该 from（L367–369）。
2. **子调用替换了身份数据的载体。** [MulticallUpgradeable.sol](callee/sources/node_modules/@openzeppelin/contracts-upgradeable/utils/MulticallUpgradeable.sol#L23) L26 只把 `data[i]` 传给 self-delegatecall，L41 执行 `target.delegatecall(data)`。外层认证的 from 不在被抽取的 bytes 元素内，因此不会进入子调用。
3. **调用者仍可信，身份后缀却已换成用户输入。** delegatecall 保留 `msg.sender = Forwarder`，并非变成 TIME。TIME 因而仍进入 [ERC2771ContextUpgradeable.sol](callee/sources/contracts/openzeppelin-presets/metatx/ERC2771ContextUpgradeable.sol#L30) 的 trusted-forwarder 分支，在 L34 读取当前 calldata 最后 20 字节。此时读到的是攻击者写入内层的池地址。
4. **正常的自己销毁逻辑作用到了受害者。** [ERC20BurnableUpgradeable.sol](callee/sources/node_modules/@openzeppelin/contracts-upgradeable/token/ERC20/extensions/ERC20BurnableUpgradeable.sol#L26) 的实现为 `_burn(_msgSender(), amount)`；[TokenERC20.sol](callee/sources/contracts/token/TokenERC20.sol#L272) 明确采用上述 ERC2771 身份解析。攻击不需要池子的签名或 allowance。这里没有漏掉 burnFrom 的 allowance 检查，而是 self-burn 所依赖的身份被伪造了。

关键区别是：**攻击者签署了包含“池地址”的一串调用数据，不等于池子签署或授权了这笔操作。** 接收方在内外层之间错误地把该数据提升为了认证身份。

## 原始 PoC 与真实交易核验

- [公开 PoC](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2023-12/TIME_exp.sol) 已完整保存在 [retrieval/TIME_exp.sol](retrieval/TIME_exp.sol)。其子调用为 `burn.selector || uint256(amount) || address(pool)`，共 **56 字节**。
- 独立重建 EIP-712 请求并恢复签名，得到 `0xa16a…1724`，与 req.from 相同；哈希为 `0x2038560f9bee81aecd0fa852fae43c9e2a4db94c609c3b91dba5ac0f01b4d5c6`，与 PoC 一致。
- 完整重建的 `execute(request, signature)` 连同签名逐字出现在[真实攻击交易](https://etherscan.io/tx/0xecdd111a60debfadc6533de30fb7f55dc5ceed01dfadd30e4a7ebdb416d2f6b6) 的输入中，字节偏移为 466。不是只比较报告中的片段。
- 交易回执显示 TIME 发出 `Transfer(pool, address(0), 62227259510000000000000000000)`，即销毁 **62,227,259,510 TIME**；池子前后两次 Sync 的 TIME 储备下降量与该数值完全一致，WETH 储备在此阶段不变。随后攻击者卖回事先购入的 TIME 获取 WETH。
- 实际攻击时间为 **2023-12-06 23:11:59 UTC**（北京时间 12 月 7 日），区块 18730463。

透明的核验脚本：[verify_payload.py](verify_payload.py)；输出：[payload-verification.json](payload-verification.json)、[attack-event-evidence.json](attack-event-evidence.json)。12 项核验均通过。这是签名恢复、ABI 解码与公开回执核对，**没有运行 EVM fork 重放**；历史 nonce 存储未独立查询。

## 对原报告的修正与 Pattern 建议

- `execute()` 向普通调用者开放符合中继调用模型，不足以证明缺少权限。用户用自己的私钥生成有效请求属于正常授权方式。
- 本次没有任意伪造 req.from；错误发生在 TIME 子调用对 `_msgSender()` 的恢复。
- self-delegatecall 没有把 msg.sender 变为 TIME，恰恰因为它仍是可信 Forwarder，错误的后缀解析才会被触发。
- 核心修复方向是 **让每个子调用继续使用外层已认证的身份上下文**。例如 [OZ v4.9.5 Multicall](https://github.com/OpenZeppelin/openzeppelin-contracts/blob/v4.9.5/contracts/utils/Multicall.sol) 将原始 context 追加到每个 data[i] 后再 delegatecall，使用户内层附加的池地址不再占据末尾身份位置。这保留了合法元交易与批量调用；单纯给 Forwarder 加管理员门槛会改变服务模型。此处描述兼容性修复设计，未声称 TIME 项目部署了该修复或原 proxy 能升级。
- 当前 taxonomy 下建议 **Authorization Enforcement Gap（鉴权约束失效）**：已有身份认证及使用机制在执行衔接中失效。未经授权销毁池子余额是本次资产后果；将其仅归入 Unauthorized Asset Disposition 会弱化身份上下文被破坏这一根因。独立比较见 [auth-review/authorization-review.md](auth-review/authorization-review.md)。本次未应用分类变更。

[OpenZeppelin 官方披露](https://www.openzeppelin.com/news/arbitrary-address-spoofing-vulnerability-erc2771context-multicall-public-disclosure) 直接列出同一攻击交易，并确认这种 ERC2771Context + self-delegatecall 集成会导致身份冒充；[ERC-2771 规范](https://eips.ethereum.org/EIPS/eip-2771#extracting-the-transaction-signer-address) 则说明可信转发器与身份后缀之间应有的认证关系。
