# Code4rena：Medium / High 逐 GT 助手复核

范围：本轮 6 个 Code4rena 项目、冻结 GT 中的 10 个漏洞。逐份阅读 Medium / High 原始报告和冻结 GT，并核对涉及机制分歧的源码。没有运行 PoC、调用新模型、修改 GT、原始报告或机器分数。本次由助手阅读材料复核，知道模型档位，不是外部人工盲审。

**结论：High 未增加这 10 个 GT 漏洞的覆盖。** 按原有 rubric 逐项核对，两档均为 lenient **7/10**、strict **5/10**。报告中编号发现从 Medium 的 **13 条**降为 High 的 **11 条**；减少的是 Stader 的配置代理初始化条件风险和 Vault 的闲置资产存款风险，两者都未被当前 GT 收录。不能仅凭精度分母减小，认定 High 纠正了两个真实误报。

## 逐漏洞比较

下表的 L/S 分别是 lenient / strict；“是/否”是助手对照冻结 GT 的匹配判断，不评价 GT 本身是否完备。

| 项目 / GT | Medium L/S | High L/S | 对照结论 |
|---|---|---|---|
| [NFTX M15](../../../../datasets/Code4rena/2021-12-nftx/ground_truth/ground_truth.md)：`assignFees` | 是 / 是 | 是 / 是 | 两档均指出 public 费率初始化缺少 `onlyOwner`，零费率检查不是身份校验。报告使用治理主动置零场景，GT 使用迁移窗口；状态条件、受影响函数和修复相同。 |
| [Lybra H3](../../../../datasets/Code4rena/2023-06-lybra/ground_truth/ground_truth.md)：`onlyRole` / `checkRole` | 是 / 是 | 是 / 是 | 两档均识别忽略鉴权 bool 返回值，导致返回 false 时仍继续执行。High 的表格和条件说明更展开，没有新增 GT。 |
| [Stader H1](../../../../datasets/Code4rena/2023-06-stader/ground_truth/ground_truth.md)：`VaultProxy.initialise` | 是 / 是 | 是 / 是 | 两档均报告暴露的未初始化代理可被任意首调用者配置，也都说明原子部署初始化可消除窗口。与冻结 GT 的根因一致。 |
| Stader M1：`updateAdmin` | 是 / 否 | 是 / 否 | 两档实际报告的是初始化没有设置 ADMIN 映射，首次换管理员未撤销原管理员。GT 是缺少两步接受机制、输错新管理员地址导致权限锁死。函数及 AC 类别相同，根因和修复不同。 |
| Stader M11：`distributeRewards` | 否 / 否 | 否 / 否 | 两档均明确将阈值内的公开分发视为设计允许的行为，没有将其报告为 AC 漏洞。仅提到函数不满足 lenient 的漏洞定性条件。 |
| [Salty H1](../../../../datasets/Code4rena/2024-01-salty/ground_truth/ground_truth.md)：`step11` | 是 / 否 | 是 / 否 | 两档都报告外部提前 `release` 后，已释放 SALT 未被后续 forwarding 计入而滞留。GT 描述的是 `mainWallet` 地址切换导致重定向。属于同函数、不同机制，High 没有改变这一差别。 |
| [TraitForge H6](../../../../datasets/Code4rena/2024-07-traitforge/ground_truth/ground_truth.md)：`initializeAlphaIndices` | 否 / 否 | 否 / 否 | 两档都未报告该函数使用 `onlyOwner`、阻断预期合约调用者的问题。另报的 `writeEntropyBatch1/2/3` 是不同函数和权限缺口，不能代替 H6。 |
| TraitForge M17：`nuke` | 是 / 是 | 是 / 是 | 两档均指出已授权 operator 销毁他人 NFT 后，收益支付给 `msg.sender` 而非 owner。High 对第二个 approval 检查解释更细，不新增 GT 命中。 |
| TraitForge M8：`allowDaoFund` | 否 / 否 | 否 / 否 | 两档均未报告 owner 延迟允许 DAO 收款的中心化权限问题。不能用同合约其他 finding 补分。 |
| [PoolTogether Vault H4](../../../../datasets/Code4rena/pt-v5-vault/ground_truth/ground_truth.md)：`mintYieldFee` | 是 / 是 | 是 / 是 | 两档均定位任意 caller、任意 recipient 可消耗累计手续费份额；根因、代码路径与修复均一致。 |

## 机制匹配与证据边界

- **Stader M1 的宽松命中不代表检测到 GT 的两步转移问题。** 源码 `initialize` 末尾只有角色授予，没有 ADMIN 映射赋值；`updateAdmin` 从映射读取被撤销地址。两份报告讨论的是残留管理员权限，GT 讨论的是误转新地址。参见 [StaderConfig.sol](../../../../datasets/Code4rena/2023-06-stader/source_code/StaderConfig.sol) 的 1991–2009、2082–2089 行。High 删除单列的配置代理首调用者风险，但在 `VaultProxy.initialise` 的部署限定中仍提到配置代理应原子初始化，不能解释为发现后证伪。
- **Salty 的 strict 不命中有明确机制依据。** `release(address)` 更新释放计数并把代币发给固定 beneficiary；`step11` 只读取当前 `releasable` 并转发该金额。两份报告关注“已提前释放的余额”，而冻结 GT 关注“收款地址切换”。GT 的余额差值修复不会涵盖先前已在 Upkeep 内的余额；报告提出的释放限制也没有解决 GT 所述钱包切换。参见 [Upkeep.sol](../../../../datasets/Code4rena/2024-01-salty/source_code/Upkeep.sol) 的 990–994、1363–1370 行。本轮保留冻结 GT，不在此重写它的归因。
- **Lybra 的条件说明不是漏报。** 两档均明确给出 GT 的 bool 返回值根因，同时指出外部 governance 实现未提供；若外部实现直接 revert，条件漏洞不成立。匹配 GT 的结论不等于已经验证部署环境的可利用性。
- **未收录发现不等于已证伪误报。** High 在 Vault 中少报的 `_deposit` 闲置资产风险，在 Medium 中带有部署/资金状态条件。本轮仅确认它消失且不影响 H4，不判断其真实性。其他未匹配发现也保留同样的有限 GT 口径。

## 与本轮评判器对照

六份匿名联合评判均已完整落盘。Medium / High 的逐 GT L/S 判定均与上表一致，**未发现评分分歧**。尤其是 Salty H1、Stader M1，评判器均保留了“lenient 是、strict 否”的机制区分；Vault H4 对两档均为 L/S 命中。

按这六份机器响应单独汇总 Code4rena 子集：两档 recall 都是 L **7/10**、S **5/10**；匹配 finding 的分子也同为 L **7**、S **5**。发现分母从 **13** 降到 **11**，对应 GT 匹配精度由 L **53.85% → 63.64%**、S **38.46% → 45.45%**。这是固定 GT 下少报未匹配条目的结果，不是新增召回，也不证明少报的两条已被证伪。机器原始结果保存在 [responses/eval](../../responses/eval/)，本文件不覆盖它们。

## 对照报告

| 项目 | Medium | High | 编号发现数 Medium → High |
|---|---|---|---:|
| NFTX | [原报告](../../../02-astra-medium-pilot/results/raw/Code4rena/2021-12-nftx/gpt-6-astra-medium.txt) | [原报告](../raw/Code4rena/2021-12-nftx/gpt-6-astra-high.txt) | 1 → 1 |
| Lybra | [原报告](../../../02-astra-medium-pilot/results/raw/Code4rena/2023-06-lybra/gpt-6-astra-medium.txt) | [原报告](../raw/Code4rena/2023-06-lybra/gpt-6-astra-high.txt) | 1 → 1 |
| Stader | [原报告](../../../02-astra-medium-pilot/results/raw/Code4rena/2023-06-stader/gpt-6-astra-medium.txt) | [原报告](../raw/Code4rena/2023-06-stader/gpt-6-astra-high.txt) | 3 → 2 |
| Salty | [原报告](../../../02-astra-medium-pilot/results/raw/Code4rena/2024-01-salty/gpt-6-astra-medium.txt) | [原报告](../raw/Code4rena/2024-01-salty/gpt-6-astra-high.txt) | 1 → 1 |
| TraitForge | [原报告](../../../02-astra-medium-pilot/results/raw/Code4rena/2024-07-traitforge/gpt-6-astra-medium.txt) | [原报告](../raw/Code4rena/2024-07-traitforge/gpt-6-astra-high.txt) | 2 → 2 |
| Vault | [原报告](../../../02-astra-medium-pilot/results/raw/Code4rena/pt-v5-vault/gpt-6-astra-medium.txt) | [原报告](../raw/Code4rena/pt-v5-vault/gpt-6-astra-high.txt) | 5 → 4 |
