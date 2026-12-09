# LaunchZone / SwapX 实现补充调查

复核日期：2026-10-21。候选：`DeFiHackLabsCVEs/bsc@0x0ccee62efec983f3ec4bad3247153009fb483551#entry-01`。

## 用户确认的样本范围决定

2026-10-21：**已剔除出访问控制 GroundTruth，状态为 `excluded`，不赋予 Pattern 标签。** 用户明确系统检测的是 Solidity 源码，不检测字节码上的漏洞。当前仅有代理转发层源码，实际漏洞实现缺少原始 Solidity，因此不作为本次源码检测正样本。

本决定针对检测输入覆盖范围，不否定历史漏洞或已核对的资金事件。以下调查、PoC、字节码与部分反编译作为事件追溯材料保留，不充当漏洞实现源码。网站剔除记录与输入保存在 [exclusion-review-input.json](exclusion-review-input.json)；冻结数据集、原始 ground truth 和 baseline 均未修改。

## 调查结果

**尚未找到 `0x6D8981847Eb3cc2234179d0F0e72F6b6b2421a01` 的项目原始 Solidity 或可验证的完整源码。** 本次补充的是链上运行字节码、完整反汇编、明确标记为不完整的反编译结果、两份公开 PoC，以及历史攻击交易与回执。反编译文本不是项目原始源码，也不是可编译或字节码等价的源码重建。

原始实现源码缺失不妨碍核对这条具体攻击路径的资金行为。公开 PoC、历史成功交易的 Transfer/Approval 日志，以及原始调查者的分析共同支持：**攻击者直接调用实现层的 `0x4f1f05bc` 入口，指定另一个账户作为付款人，借该账户授予实现合约的 allowance，未经其同意执行兑换。LaunchZone 攻击中，兑换输出仍归受害者，攻击者通过后续跨池交易获利。**

这里不能把“公开 swap”或使用普通 `call` 单独认定为漏洞，也不能把路径描述成“把受害者的兑换输出直接发给攻击者”。

## 身份与证据层次

| 对象 | 地址或证据 | 本次核实范围 |
|---|---|---|
| 冻结候选 | `0x0ccee62efec983f3ec4bad3247153009fb483551` | 本地 `SwapXProxy` 源码，通过 `swapXImpl.call(data)` 转发。 |
| 实际 PoC 调用目标 | `0x6D8981847Eb3cc2234179d0F0e72F6b6b2421a01` | 两份原始 PoC 均直接调用此实现；没有通过候选代理。 |
| LaunchZone 受害者 | `0xdad254728A37D1E80C21AFae688C64d0383cc307` | 公开 calldata 中的第五个参数；回执显示其 LZ 被出售，BUSD 输出回到该地址。 |
| 攻击合约 | `0x1C2B102f22c08694EEe5B1f45E7973b6EACA3e92` | 历史交易的直接目标，区别于受害者。 |
| 历史攻击交易 | `0xaee8ef10ac816834cd7026ec34f35bdde568191fe2fa67724fcf2739e48c3cae` | 已从 BNB Chain 公共 RPC 取得交易回执，状态 `0x1`，区块 `26024420`。 |
| 当前实现字节码 | `runtime-latest.hex` | 17452 字节，含 `0x4f1f05bc` 分派入口及 ERC20 `transferFrom` 选择器；不是历史状态查询结果。 |
| 完整源码 | 未取得 | Sourcify 返回 404；BscScan 本环境访问受限；仓库和 IPFS 查找未取得原始实现。 |

Verichains 的原始调查将此实现与候选 SwapXProxy 关联。本次未独立恢复攻击时代理配置，也未取得攻击前实现字节码，不能声称完成了两者的历史配置证明或当前/历史字节码相等证明。

## 公开 PoC 与参数核对

保存的原始文件：

- [LaunchZone_exp.sol](LaunchZone_exp.sol)：[上游文件](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2023-02/LaunchZone_exp.sol)。直接对 `swapXImp` 执行低层调用；分叉区块是攻击前一块。
- [SwapX_exp.sol](SwapX_exp.sol)：[上游文件](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2023-02/SwapX_exp.sol)。同一实现的另一攻击实例，显式构造 `path, amount, minimumReturn, distribution, victim` 参数；用于核对 calldata 布局，不将其 DND 利用细节混写成 LaunchZone 的 LZ 利用。

LaunchZone payload 可按 `address[], uint256, uint256, uint256[], address` 布局解码；这只是等宽 ABI 解码方式，不能据此恢复原始数组元素类型或函数签名。原始函数名、参数名及分配数组的完整语义仍未知。分析中使用的 `payer`、`minimumReturn` 等名称是语义标签。

解码结果保存在 [decoded-launchzone-payload.json](decoded-launchzone-payload.json)：

- selector：`0x4f1f05bc`。
- path：LZ `0x3B78458981eB7260d1f781cb8be2CaAC7027DbE2` → BUSD `0xe9e7CEA3DedcA5984780Bafc599bD69ADd087D56`。
- 输入数量：`9886961355188035733617076` 原始单位。
- 最小输出参数：`0`。
- 第五个地址参数：受害者 `0xdad254728A37D1E80C21AFae688C64d0383cc307`，同时出现在资金来源及输出接收日志中。

PoC 是攻击路径的代码证据。本次没有运行该 fork 测试，不能将下述链上日志核对写成“本地复现成功”。

## 历史交易资金路径

原始数据保存在 [attack-transaction-rpc.json](attack-transaction-rpc.json)、[attack-receipt-rpc.json](attack-receipt-rpc.json)，解码事件在 [decoded-attack-events.json](decoded-attack-events.json)。

1. LZ `Transfer`，日志索引 `0x171`：受害者 → Biswap Pair `0xDb821BB482cfDae5D3B1A48EeaD8d2F74678D593`，数量 `9886961355188035733617076`。与公开 payload 的输入数量完全相同。
2. LZ `Approval`，日志索引 `0x173`：owner 为受害者，spender 为实现地址 `0x6D898184…`，记录扣款后的额度。结合 PoC 的 allowance 前提与原始调查，支持实现身份使用了受害者授权。
3. BUSD `Transfer`，日志索引 `0x174`：同一 Biswap Pair → 受害者，数量 `6978443256059505388`。因此第一段是替受害者低价卖币，收益没有直接发给攻击者。
4. 随后攻击合约向 Biswap Pair 输入 `50 * 10^18` BUSD，获得 LZ，再将 LZ 在 PancakeSwap 换成 BUSD。最终回执记录攻击合约从 Pancake Pair 获得 `87911041488100790619279` BUSD。

以上是成功历史回执中的资产事件，不是完整内部调用轨迹。公共 RPC 的 `debug_traceTransaction` 不可用，因此本次没有用独立调用轨迹穷尽证明每一内部调用的执行顺序。具体低层入口及其 payer 语义由公开 PoC和原始研究补充支持。

## 根因与修复边界

实现提供带有外部指定付款人的兑换入口，并可以用自身 spender 身份消耗该付款人的既有 allowance。**既有 allowance 只证明实现有代币层扣款额度，不证明任意第三方有权决定本次兑换的资产、数量、路径、最小输出和时机。** 这条历史路径没有维持二者之间的授权边界。

在 LaunchZone 的具体利用中，攻击者直接调用实现，payload 最小输出为零，驱动受害者将 LZ 卖入 Biswap，再利用池间价格差交易。即使兑换输出仍归受害者，未经授权替其决定资产兑换依然是实质性资产处置。

修复需要按设计建立完整调用授权：

- 若实现只应由受信入口调用，则认证该入口，并由入口把真实用户与完整兑换指令绑定；仅限制一个可任意转发未校验 payer 的代理仍不足够。
- 若实现允许用户或代执行者直接调用，则付款人应为合法调用者，或验证付款人对完整兑换指令的有效授权，包括数量、路径、接收者、滑点、有效期与重放保护。
- 单纯把最小输出从零改成任意正数不能证明受害者同意交易；机械替换 `call` 为 `delegatecall` 也不是经本次核实的修复方案。

本调查用于事件追溯；最终样本剔除依据见本文开头的用户范围决定。

## 字节码与反编译的限制

- 当前 runtime SHA-256：`9e22478a0779549854d3004042a2947cdecabc466c16ab92c030b8f7bd0e59f3`。
- CBOR 标记编译器为 Solidity `0.6.7`，元数据 CID 为 `QmXyRpFdkoFdsJvPWddue7Lg6LKqNBBVGtMezdwnKWL1Er`；CID 已从字节码解析，但未取回对应元数据或源码。
- [runtime-disassembly.txt](runtime-disassembly.txt) 是当前字节码的完整反汇编，不等于完整语义恢复。
- [selector-4f1f05bc.partial.panoramix.txt](selector-4f1f05bc.partial.panoramix.txt) 使用 `panoramix-decompiler==0.4`，达到符号节点限制，存在中止分支。没有完整恢复负责 DEX 分派与转账的路径，不能据此独立声称“已审完全部鉴权”。
- [payload-specialized.panoramix.txt](payload-specialized.panoramix.txt) 固定公开 payload 的可确定 calldata 读取及零 msg.value，但保留符号化的循环偏移、caller 和外部响应，仍存在运行时跳转未恢复。它是辅助符号分析，不是完整反编译或 EVM 重放。
- [inspect_payload.py](inspect_payload.py) 保存辅助分析过程。可通过 `uv run --no-project --with panoramix-decompiler==0.4 python docs/analysis/2026-10-21-launchzone-implementation/inspect_payload.py` 重做；依赖缓存与网络环境可能影响安装。
- 攻击前历史代码查询分别返回 archive token 要求、missing trie node 或 unknown state；错误响应已保存。当前字节码不能无条件标成攻击时字节码。

## 一手来源与完整性

- [DeFiHackLabs LaunchZone PoC](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2023-02/LaunchZone_exp.sol)。
- [DeFiHackLabs SwapX PoC](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2023-02/SwapX_exp.sol)。
- [Verichains 原始事件分析，2023-02-28](https://blog.verichains.io/p/analyzing-the-lz-token-hack)：当时报告实现未验证，并基于字节码分析指出任意指定付款人调用 transferFrom 的问题；同时关联上述代理与实现。
- [攻击交易](https://bscscan.com/tx/0xaee8ef10ac816834cd7026ec34f35bdde568191fe2fa67724fcf2739e48c3cae)。

抓取来源、失败查询和证据边界见 [provenance.json](provenance.json)。全部本地材料的 SHA-256 见 [sha256-manifest.json](sha256-manifest.json)。
