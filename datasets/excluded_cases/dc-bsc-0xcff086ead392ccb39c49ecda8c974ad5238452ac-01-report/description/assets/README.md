# Carrot Pool：相关授权路径还原

本目录保存 Pool `0x6863b549bf730863157318df4496eD111aDFA64f` 的**相关路径语义还原**，以及原始字节码、研究者原图、编译输出和可重复的限定差分验证。未找到 Pool 原始 Solidity；还原文件不是项目原码、不是完整 Pool，也不作为可部署替代品。

## 1. functionCall 的原始源码在哪里

`pool.functionCall(data)` 属于 **Carrot 调用端**的 `Address` 库扩展调用。它不是 Pool 自己提供的某个 `functionCall` 函数。本地冻结源码已经包含完整实现，本目录按原字节复制为 `evidence/CarrotToken.original.sol`，行号保持不变。

- L1400–1403：`initPool()` 由 `onlyOwner` 一次性设置目标地址。
- L1405–1407：公开 `transReward(bytes)`，将 caller 提供的 calldata 交给固定 Pool。
- L1122–1123：`Address.functionCall()` 进入 `functionCallWithValue(target, data, 0, ...)`。
- L1165–1174：检查自身余额，再执行普通 `target.call{value: value}(data)`。
- L1232–1247、L1268–1279：EVM 调用失败则传播 revert；成功且返回数据为空时确认目标有代码，否则返回原始 bytes。

这些工具检查不限制上游调用者，不过滤 selector 或参数，也不解释 ABI 返回值中的 bool 是否为 true。`transReward` 自身忽略返回 bytes。Pool 看见的 `msg.sender` 是 Carrot。

## 2. Pool 侧还原范围

`PoolOwner.reconstructed.sol` 仅实现以下观察到的路径：

- `0xbf699b4b`：未知原函数名的 owner 更新入口，使用 fallback 保留原选择器。
- `0x8da5cb5b`：`owner()`，返回 slot 5 低 160 位。
- 空 calldata 的 payable 接收路径。

其余非空 selector、原构造函数、其他资金业务及初始授权登记均未还原。在本重建文件里，范围外 selector 会 revert；原 Pool 还支持其他 selector。字段名和内部函数名均为分析命名，不能用来声称恢复了原 ABI。`uint8` 用来表达观察到的低字节行为，不确认原作者使用了这一声明类型。

owner 更新路径保持以下关系：

1. 解码参数前拒绝非零 `msg.value`；要求至少一个完整地址 word，地址高 96 位必须为零，允许尾随 calldata。
2. 先读取**当前 owner**。若其 `EXTCODESIZE > 0`，将 slot 3 低字节置 1；本路径不会自动清零。
3. 标志非零：只允许当前 owner。标志为零：允许当前 owner，或 slot 1 映射中当前 caller 对应值的低字节非零。
4. 更新 slot 5 的低 160 位并保留高位。没有额外的零地址限制，也没有 owner 变更事件。
5. 未授权调用即使已经尝试置位，也会因后续 revert 回滚，不能将临时 SSTORE 当作已提交状态。

这与标准 OpenZeppelin `transferOwnership(address)` 有不同条件。`transferOwnership(address)` 的 selector 为 `0xf2fde38b`，`migrateStake(address)` 为 `0xe7165f4e`，均不等于 `0xbf699b4b`；原始函数名继续记为未知。

## 3. 字节码证据

`evidence/pinned-runtime-rpc.json` 将公开 RPC 返回固定在 chain 56、区块 **129059018**，区块哈希 `0xe96915d7b93fe39c5b900e8e1c2aded1cb3b236bdd306ed3db98db987c579f27`。Pool runtime 为 **8587 bytes**，SHA-256 `1cdcecf0d21895d5ff808355a41fabfc9dd45dec0634c6acdda71bf44650adb3`。

| 运行时代码位置 | 观察到的行为 |
| --- | --- |
| `0x003f–0x0049` | 将 `0xbf699b4b` 分发到 `0x01c7` |
| `0x01c7–0x01ef` | nonpayable 包装、参数解码和跳入正文 |
| `0x1c9b–0x1cc7`、`0x2110–0x2126` | 参数长度与地址高位校验 |
| `0x18b7–0x18f7`、`0x1c0f–0x1c31` | 读取 slot 5 当前 owner，检查其代码长度 |
| `0x18f8–0x1918` | 将 slot 3 低字节置 1，保留其余位 |
| `0x1919–0x198c` | 标志非零时要求 caller 等于 owner |
| `0x198d–0x1a3b` | 标志为零时检查 owner 或 slot 1 映射授权 |
| `0x1a3c–0x1a7f` | 掩码更新 slot 5 的 owner 地址 |
| `0x11d1–0x11fa` | owner getter |

映射键为 `keccak256(abi.encode(caller, uint256(1)))`，仅低字节决定是否获准。完整重点反汇编保存在 `evidence/carrot-pool-focused-opcodes.txt`。2022 年原研究者的图中也展示了相同的控制结构；图及原帖 JSON 位于 evidence 目录。

当前字节码不能替代 2022 年历史状态证明。尝试读取 PoC 前置区块 22055611 的 code/storage 时，公开节点返回 `missing trie node`，原始响应一并保留。未声称独立重跑原攻击。

## 4. 编译与限定差分结果

- 使用已缓存的 solc `0.8.25+commit.b61c2a91`，目标 EVM 为 Berlin。编译零错误、零警告，storageLayout 核实 slot 1、3、5。
- 还原 runtime 为 **1097 bytes**；其与原 Pool 的完整字节码不相同，也不作相同声明。
- 对双方真实 runtime 执行同一批 **71 项**限定场景，比较成功/回退、返回字节、最终完整存储和已提交的存储变化，**71 项一致、零差异**。
- 覆盖 48 项 owner/标志/caller/新 owner 矩阵、11 项 ABI/value/getter/接收入口场景、7 项 packed storage/低字节/尾随数据边界，以及 5 步粘滞模式连续调用。

验证执行的是字节码指令，而非用还原判断式代替执行。但解释器是自制、不计 gas 的 EVM 子集，未实现指令会硬失败；双方共用同一解释器。因此结果属于限定行为一致性证据，**不等于生产 EVM 独立验证、全合约等价证明或历史交易重放**。外部代码长度和初始状态为显式提供的合成场景。

完整输入、双方指令访问位置、SLOAD/SSTORE、回退及存储结果见 `runtime-differential.json`。编译输入/输出分别为 `compiler-input.json`、`compiler-output.json`。

## 5. 重复运行

以下命令只读原始 runtime 并写本目录的验证产物，不发交易：

```sh
node docs/analysis/2026-10-22-carrot-pool-reconstruction/scripts/compile-reconstruction.cjs
node docs/analysis/2026-10-22-carrot-pool-reconstruction/scripts/compare-runtimes.cjs
```

默认使用本机已存在的 `/private/tmp/benddao-solc/node_modules/solc` 和 `js-sha3`。在其他环境，可分别用 `CARROT_SOLC_MODULE`、`CARROT_KECCAK_MODULE` 指向安装路径；需保留已记录的编译器版本与设置。项目依赖、冻结数据、网站描述和分类均未改动。

## 6. 原始公开来源

- [Pool 的 BscScan 合约页](https://bscscan.com/address/0x6863b549bf730863157318df4496eD111aDFA64f#code)：本次浏览显示源码未验证；Exact Similar Contracts 无匹配。
- [SunSec 原帖](https://x.com/1nf0s3cpt/status/1580116116151889920)：两张图为复现轨迹和反编译结果，非原始 Solidity。
- [owner 更新反编译原图](https://pbs.twimg.com/media/Fe2yOL9akAEyRnv.jpg?name=orig)
- [成功复现轨迹原图](https://pbs.twimg.com/media/Fe2yDJBaYAAGJHM.jpg?name=orig)
- [BlockSec 原帖](https://x.com/BlockSecTeam/status/1579908411235237888)：Carrot 转发入口分析。
- [DeFiHackLabs 原始 PoC](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2022-10/Carrot_exp.sol)
