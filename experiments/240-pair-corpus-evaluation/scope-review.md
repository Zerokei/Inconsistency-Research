# 实验 240 · 两项 FN 的范围复核

registry_version 249。实验 229 的按键语义目标要求在同一记录上找到独立入口，并能将 B 的权限条件迁移到 A 的相关业务分支。冻结 V1 的本地分支还指定了写入位置和谓词形态，跨合约分支另有接收者和账本键约束。持有人扩展则要求 A 在同一代办分支上已经对某个主体执行同一项业务策略 P，而该主体可以与持有人不同。代办授权本身与这项业务策略分开记录。[229 的判定口径](../229-pair-gt-census/REPORT.md) · [V1 协议](../234-a-first-pair-replay/protocol.md) · [本地谓词形态](../196-guarded-write-pairs/protocol.md) · [持有人分支定义](../../misc/planning/pair-holder-policy.md)

| 案例 | 229 的按键语义目标 | 冻结 V1 的规则 | 持有人策略扩展 |
|---|---|---|---|
| #53 Land | 符合。公开的 _burn 与独立的 transferFrom 都改变同一 token 的所有权。B 从 token 账本绑定实际所有人并核对操作人资格。 | _burn 有直接按键写入，确实进入了 V1 的 A 清单。B 在内部 _checkTransfer 里比较从账本解析的 owner 与传入的 from，并检查代办资格。它不属于 V1 的记录成员与 caller 索引值绑定或共同键的一元正向准入。两条路径在同一合约内。 | 超出范围。A 的 from == owner 比较两个入口参数，既没有从 tokenId 读取所有人，也没有对其他主体检查一项独立的持有人业务策略。 |
| #76 ReaperVaultV2 | 符合。withdraw / redeem 和 transferFrom 都扣减份额持有人的余额，B 的代办额度约束可以迁移到由第三方发起的提款。 | A 经内部 _withdraw 和 _burn 间接扣减余额。B 对 owner、spender 和数量核验 allowance，随后扣减。这个双主体且与金额相关的权限不属于 V1 的两类本地正向门禁。这里沿继承树内部调用。 | 超出范围。A 缺少代办授权本身。余额和金额检查不能提供“同一业务策略在 A 查了另一个人”的证据。A 清单还标记了循环，这不影响权限形态的判断。 |

Land 的两个外围入口 burn、burnFrom 调用 _burn。原评测说明曾把这两个外围入口的筛选结果当作实际漏洞入口的结果。冻结 seeds 显示公开 _burn(address,address,uint256) 的 selected_by 为 v1，并保留 _owners[id] 和 _numNFTPerAddress[from]；其独立参照未形成。Reaper 的两个 A 均未入选。[冻结 A 清单](seeds.json.gz) · [Land 的 A](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L524) · [Land 的 B 检查](../../datasets/test_cases/dc-eth-0x50f5474724e0ee42d9a4e711ccfb275809fd6d4a-01-report/buggy/MainContractFlattened.sol#L306) · [Reaper 的 A](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2368) · [Reaper 的 B](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L1258)

## 计数

- **229 按键语义目标召回 6/8（75%）。** 240 预先选定这八项，两案属于这个问题下的 FN。
- **同八项中符合冻结规则的子集 6/6。** #7、#89、#97、#171 分别有跨合约 caller 绑定、本地归属绑定、token 准入和 vault 准入。#82、#94 有持有人业务策略受检主体错位。两案作为范围外邻例。这次事后核对描述这八项的子集，尚无独立全库窄口径召回估计。
- **Precision** 沿用 240 的六个已报告根因和三个 FP，按根因为 6/9（66.7%），按报警为 7/10（70.0%）。本次核对没有追加模型请求。[四个 V1 谓词](../235-a-first-pair-corpus/results/comparison.json) · [持有人终审](../239-holder-policy-taint/REPORT.md) · [原始计分](scores.json)
