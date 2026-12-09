# Seal Finance / Farm（CVE-2021-3006）重新复核

日期：2026-10-22。已补齐源码、规范和历史交易证据；未修改冻结数据、网页或分类，未执行攻击 EVM 复现。

结论：**地址定位争议已解决，真实套利发生在关联的 Farm；“breed 公开所以缺少调用权限”这一根因说法不受项目规范支持。** 官方攻击前白皮书明确允许任何人触发 rebase。按本研究的访问控制 GroundTruth 范围，建议撤回对本条“缺少 onlyOwner”的定性，剔除出访问控制 GroundTruth，保留经济机制套利资料。最终分类决定等待用户确认。

## 1. 实际合约和依赖关系

| 对象 | 地址 | 已核验的实际身份 |
|---|---|---|
| 当前候选 | `0x89CCE324dE3F212B39d090375b3732A19EC54d30` | SealVoteToken，ABI 没有 breed |
| 原披露代表交易涉及的 SNX Farm | `0x5d39C4e27d9eaa421ADb37D8860c9ece771671e2` | Farm，ABI 包含 breed |
| 对应 SEAL/SNX 池 | `0x2ABf1CF836B321B8e77Ba1C937b6de2536c4e87e` | Farm 构造参数中的 cSeal |
| SEAL 代币 | `0x33c2DA7Fd5B125E629B3950f3c38d7f721D7B30D` | Seal，mint 检查 isMinter |

SealVoteToken 构造时保存五组 LP/Farm 地址；balanceOf() 只读取这些 Farm 的持仓及池资产计算投票权，没有转发 breed 的路径。代表 SNX Farm 正是五个配置项之一，其构造参数中的 SEAL、LP、SNX 地址与配置和历史交易吻合。

已保存候选、五个 Farm 及 SEAL 代币的七份完整验证记录与编译源码，见 [deployment-summary.json](deployment-summary.json) 和 [sources](sources/)。五个 Farm 的完整声明一致，并与冻结源码中的 Farm 声明相同。不能在候选 SealVoteToken 地址上直接复现 breed，应定位到实际 Farm。

用于后续网页的完整补充源码保存在：

- [SNX Farm.sol](../../../vulnerability-atlas/content/supplemental-source/seal-farm/5d39c4e2/Farm.sol)，410 行。
- [SealVoteToken.sol](../../../vulnerability-atlas/content/supplemental-source/seal-farm/89cce324/SealVoteToken.sol)。
- [Seal.sol](../../../vulnerability-atlas/content/supplemental-source/seal-farm/33c2da7f/Seal.sol)。

这些记录的验证 match 允许 CBOR 元数据变换，不表述为原始元数据逐字节一致。原始响应、编译输入、metadata、ABI 和源文件哈希均保留。

## 2. 公开触发是明确设计

官方仓库的白皮书第3页写明：

> Anyone can trigger the rebase by sending a transaction to the contract.

该版本来自2020-10-08的提交 `32358cfa97d5f8d17e2d807c29fd2fc9e8301458`，早于攻击。固定提交、当前仓库文件及另一官方资产副本字节相同；已视觉核对第3、4、6页。

来源：[固定提交的白皮书](https://github.com/sealfinance/seal.finance/blob/32358cfa97d5f8d17e2d807c29fd2fc9e8301458/doc/whitepaper.pdf#page=3)。本地文件：[whitepaper-pinned.pdf](spec/whitepaper-pinned.pdf)。页图：[第3页](spec/whitepaper-page-3.png)。规范来源记录：[spec-provenance.json](spec/spec-provenance.json)。

第3页同时描述增发、加流动性和向奖励合约分配 LP 的流程，第6页强调依赖参与者提交交易持续触发。该证据足以推翻冻结报告中“敏感操作所以设计上应该由管理员调用”的猜测，但不能单凭白皮书的 APY 目标推导出完整的价格或经济安全不变量。

BlockSec 将原事件归因为缺少访问控制，这是披露方的定性；本次按项目自身规范和完整机制重新判断。未发现项目方将该公开功能改为管理员专属的补丁证据。

## 3. 真实套利机制与交易证据

原披露代表交易：[0xddcbc6…1ad5b](https://etherscan.io/tx/0xddcbc6f146ce81dd2c0104d02c24b75605defa0cbbbca9adfcbae038ba61ad5b)，区块11369794。交易日志141–157显示：

1. 攻击合约向 SEAL/SNX 池卖入约1084.100364 SEAL，取得约2787.854467 SNX，改变池中的余额和价格。
2. Farm 完成与 breed 源码一致的事件序列：两次各铸造约13.081445 SEAL至池，期间交换、归还约10.203608 SNX，再给 Farm 铸造 LP。
3. 攻击合约把同额 SNX 换回，取得约1100.233159 SEAL；该池往返交易的净增加约16.132795 SEAL，尚未扣除 gas 和资金成本。

事件中 Farm 作为 Swap/Mint 的 sender，SEAL 的新币均进入固定池地址，LP 进入 Farm；攻击者通过前后交易取得收益，并非直接把铸币接收者改成自己。

breed（实际 Farm.sol L392–409）读取当前池余额，以 `newSeal = sealPairAmount * spawnRate / 1e18` 计算每次铸币量，并依据同一组余额交换和补充流动性。攻击者可先通过交易改变这个基数，再选择时机触发公开操作。

已用整数运算精确核对两次攻击者交换、Farm 交换、两次铸币及最终池余额，均与日志一致。根据铸币和当时池余额得到与事件一致的 spawnRate；这不是历史 storage 的直接读取。在保持这一费率的无前置交易算术对照中，每次本应铸造约4.000966 SEAL，前置交易使两次铸币合计额外增加约18.160958 SEAL。

详见 [snx-attack-events.json](snx-attack-events.json)、[snx-arithmetic-verification.json](snx-arithmetic-verification.json)。该对照不是 EVM 重放，也不代表整笔交易所有池的净利润。来源：[BlockSec 原始分析](https://blocksec.com/blog/security-incident-on-seal-finance)。

## 4. 对访问控制定性的判断

- 公开调用 breed 符合明确规范，没有恢复出“只有管理员或 keeper 才能触发”的授权要求。
- Seal.mint() 已检查调用者的 minter 身份，setMinter 受 onlyOwner 保护。Farm 按既有发行机制铸币，不能据此称为任意调用者取得无约束 mint 权限。
- breed 没有用户传入的接收者或金额，后续接收地址固定；真实收益来自围绕公开操作的市场交易。不能只凭资产损失就归入 Unauthorized Asset Disposition。
- 问题需要从公开 rebase 使用的即时市场状态、发行数量及价值分配机制讨论。限制调用者可能破坏明确的公开维护功能，也不等于已经修复全部经济套利风险。
- Economic Input Manipulation 在方向上接近，但现有定义不应机械覆盖任何即时池价操纵。当前足以得出的结论是撤回“漏了调用权限”的访问控制根因；不自动追加其他 Pattern。

因此建议按研究根因范围剔除本条访问控制 GroundTruth，同时保留真实套利及规范冲突的证据。该建议不是宣称攻击未发生、所有经济行为都安全或 CVE 已被撤销。

## 5. 原冻结描述中需要纠正的内容

- 漏洞函数实际位于 Farm，不是 SealVoteToken 本身。
- 原始交易证据是套利；没有依据将“操纵治理投票”写成该历史攻击的已证实后果。
- 原披露给出了收益数据，不能表述为没有明确损失或收益数字。
- `today += 1` 是逐日补进度，落后数日时可以在同日补多次；“每天只能调用一次”不准确。补发是否应受不同约束须另行分析，不能将它擅自加入本次已证实攻击的根因。
- 原攻击发生于2020年，披露和CVE时间不应直接作为攻击日期。

复核脚本：[verify_evidence.py](verify_evidence.py)。来源与限制：[provenance.json](provenance.json)。冻结文件哈希已核对保持不变。网页及正式分类等待用户下一步决定。
