# LAND NFT Minter：运行时代码重建与 GT 修订

按用户 2026-10-29 的决定，将经过历史部署绑定及关键行为核验的 Minter 重建源码用于当前 `landnft-v1 / V-1` 的 GT。参考由 revision 2 升为 revision 3、agent `source_checked`；来源继续标记 `reconstructed`，不是人工审核或原始项目 Solidity。单条重建准入不回写任何历史实验。

重建文件为 [files/Minter.readable.sol](files/Minter.readable.sol)，事务成功后登记到 `datasets/test_cases/landnft-v1/buggy/Minter.readable.sol`。原文件由事务保存于 `before/`。本轮保持分类、V-1 身份、原始 NFT 源码及 fixed 原样。

## 历史实现绑定

- 链：BSC，chain id 56；Minter：`0x2e599883715D2f92468Fa5ae3F9aab4E930E3aC7`。
- [创建交易](https://bscscan.com/tx/0x10722c975d67e05ebfc8551f5f874ebfae26ecea8aecb91b85544389b7fd8446) 在区块 26,226,516 成功部署该 Minter。创建输入的 bytes `[147:1185]` 提取出 1,038 字节运行时代码，尾部构造参数为 NFT 地址。
- 创建、最早攻击前后及公开 PoC 分叉区块查询到的 runtime 完全一致，SHA-256 为 `22ae89878782bb990dc3d3cfee1573ce54af081058d3fa5eb79945a5e2c76f73`。slot 0 为 NFT `0x1a62fe088F46561bE92BB5F6e83266289b94C154`，slot 1 数组长度为零。
- [最早攻击交易](https://bscscan.com/tx/0x8de1921ae538264917f99f8ebd567890061d39c92a8fe58f4abd108d2373a265) 在区块 28,207,867 成功；回执有 200 条 NFT 铸造日志，token IDs 624–823。公开 PoC 所引用的实际攻击交易发生在 28,208,133，分叉点是其前一区块 28,208,132。

完整请求、响应、提取脚本和哈希见 [acquisition/acquisition_provenance.json](acquisition/acquisition_provenance.json)。历史 code/storage 来自归档 RPC；latest 的本地 Ethereum Keccak 与响应 `codeHash` 字段一致，不宣称独立验证了历史状态根。

## 重建覆盖

| 原始路径 | 可读重建及检查 |
| --- | --- |
| 创建代码 | `constructor(address)` 写入 slot 0；原创建输入也在本地 EVM 执行，核对返回 runtime 和初始目标。 |
| `0x8b7584a2` | 读取 slot 0 地址。原函数名未知，以 fallback 保留原选择器。 |
| `0xb810fb43` | `addressList(uint256)`；slot 1 长度、元素存储读取、160-bit 地址掩码及越界空回滚。 |
| `0xe467f7e0` | `mint(address[],uint256[])`；两数组等长、逐项配对参数、向固定 NFT 的 `mint(address,uint256)` 调用。 |
| 异常路径 | 空/短/未知 calldata、非零 value、无代码目标、下游错误原样传播与整批状态回滚。 |

反汇编见 [analysis/runtime-opcodes.txt](analysis/runtime-opcodes.txt) 和 [analysis/creation-opcodes.txt](analysis/creation-opcodes.txt)。runtime 的可执行部分包含一次 `EXTCODESIZE` 和一次 `CALL`，没有 `CALLER`、`ORIGIN`、`SSTORE` 或 `DELEGATECALL` 指令。运行时没有设置目标、填充数组或管理角色的其他入口。旧版中缺失的构造初始化已补齐，显式重复代码长度检查由 Solidity 高层调用生成的检查替代。

重建保持简单的 Solidity 数据类型和调用结构，不把 Dedaub 的临时内存变量直接当作真实参数。EVM 对照确认 NFT 接收的是分别配对的 recipient 与 amount。

## 行为验证与评估范围

[validation/run_differential.cjs](validation/run_differential.cjs) 使用 solc 0.8.19 与 `@ethereumjs/vm 7.2.1`，对原始 runtime 和重建编译产物运行本地测试。**30 项通过，14 对运行时行为比较、零差异。** 包括无发行权限的外部调用者、下游识别 Minter 为 msg.sender、两项批量参数、错误数据逐字节传播以及失败后的状态回滚。详见 [differential-results.json](validation/differential-results.json) 和 [复现说明](validation/README.md)。

`addressList` 的非空测试使用合成存储验证读取语义；不表示观察到真实非空业务状态。测试没有证明全部畸形 ABI、gas、历史 BSC 分叉规则或源码身份等价，也未执行完整历史 PoC。编译产物与原始 runtime 的字节不同，当前 GT 依据的是绑定历史实现的关键语义和实际攻击证据。

参考保留供应量、暂停及下游 miner 角色条件。检测输入只有重建 Solidity 和原始 NFT 源码；报告、交易、差分结果及本说明作为评估证据。新实验可明确纳入重建样本，也可按来源单独报告；不能把它表述为原始源码恢复。

## 保存与验证

使用统一 `revise-reconstructed-source` 事务，封存父 manifest、原/新源码哈希、runtime 绑定、用户决定、新参考和证据；校验或写入失败时回滚。`integrity.json` 绑定此次输入，`applied.json` 记录实际集成，`checks.json` 和 `reader-checks.json` 记录后续验证结果。

本轮不调用 LLM 检测器或 Judge，不部署、不发链上交易、不发布网站。
