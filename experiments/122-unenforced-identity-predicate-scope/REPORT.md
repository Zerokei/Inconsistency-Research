# 实验 122 · 限权修饰器丢弃身份谓词的 GT 范围

registry 235 的 117 个纳入案例、185 条 finding、165 个去重机制中，三个项目各有一个独立 GT 符合窄版定义。三项均在七家族尚无确认命中的 74 个机制之中，也均在②跨合约 v2 当前十项未覆盖开发目标之外。[冻结口径](manifest.json) · [逐 finding 身份和既有覆盖](../115-cross-contract-public-substep-scope/review.json) · [② v2 开发清单](../../misc/planning/cross-contract-public-substep-v2.md)

## 判据与逐项依据

入口实际应用限权 modifier，modifier 在进入函数体前显式比较调用者身份或查询其角色，并直接丢弃布尔结果。源码须支持该谓词是提交具体效果的必要条件，并可确认身份不符时效果仍能提交。以登记根因为单位，共享源码、多个受影响入口或同一 finding 中的两个合约均不重复计数。

| 机制 | 稳定身份 | 谓词与实际效果 |
|---|---|---|
| 10 | Curves · `curves-h5/H-05` | `Security.onlyOwner` 与 `onlyManager` 丢弃身份比较结果，受保护的配置或记账仍可生效。两处归同一 finding。[修饰器和配置入口](../../datasets/test_cases/curves-h5/buggy/Security.sol#L9) |
| 96 | Lybra · `lybra-h3/H3` | 两个 modifier 丢弃当前调用者的角色查询结果。治理实现仅返回布尔值，角色不足时正常返回 false，配置入口仍可写入。登记参考的角色查询上下文行号应对应 GovernanceTimelock.sol，已核对两份登记源码。[修饰器](../../datasets/test_cases/lybra-h3/buggy/Configurator.sol#L153) · [查询实现](../../datasets/test_cases/lybra-h3/buggy/GovernanceTimelock.sol#L25) · [配置入口](../../datasets/test_cases/lybra-h3/buggy/Configurator.sol#L175) |
| 118 | RabbitHole · `rabbithole-h1/H-01` | Receipt 与 Tickets 的 `onlyMinter` 都丢弃 minter 身份比较结果，铸造入口继续执行。两份合约合计一个 finding。[Receipt](../../datasets/test_cases/rabbithole-h1/buggy/RabbitHoleReceipt.sol#L2842) · [Tickets](../../datasets/test_cases/rabbithole-h1/buggy/RabbitHoleTickets.sol#L2008) |

## 归因边界

- Curves H-04 与 H-05 的登记源码字节相同。H-04 的 `setCurves` 没有应用限权 modifier，修好 H-05 中的比较也不会改变该入口的准入。RabbitHole 的首次配置 GT 同样有独立根因。[Curves H-04 入口](../../datasets/test_cases/curves-h4/buggy/FeeSplitter.sol#L1307) · [RabbitHole 的两条登记](../../datasets/test_cases/rabbithole-h1/description/assets/evaluation-reference.json)
- TSURUWrapper 的身份比较控制了分支，错误在于两个分支分别允许什么操作。Curves 源码中另一份同名 Ownable.onlyOwner 通过内部函数和 require 正确拒绝。两者均在窄版判据之外。[TSURUWrapper 的分支](../../datasets/test_cases/dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/buggy/MainContractFlattened.sol#L1842) · [Ownable 的内部检查](../../datasets/test_cases/curves-h5/buggy/Security.sol#L190)
- 在实验 115 中，②跨合约宽口径已分别解释 Curves 和 RabbitHole 的部分业务分支，本次规则直接解释修饰器失效。两次范围复核的结论不能相加计算实际覆盖。[实验 115](../115-cross-contract-public-substep-scope/REPORT.md)

## 核验与限制

按冻结清单 case_id 的 ASCII 字典序每 39 案一批，三批分别含 57、47、81 条 finding，对应 57、47、61 个去重机制，分别确认 1、0、2 项。117 份评估参考与 174 条登记源码文件记录的哈希均已核对，185 个登记身份与实验 115 的行集一致。只读复核可从 manifest 所列快照及覆盖表还原分母，用上表三个稳定身份匹配既有覆盖，再按源码链接检查被丢弃的比较是否作用于登记效果。其余 162 个登记机制未确认符合该窄版规则。

结论来自 GT 知情的源码归类。自动检出、候选规模、Precision 和独立项目上的召回均未测量。
