# Code4rena：Medium / High / Ultra 助手逐项复核

**六个项目、10 个冻结 GT 已全部复核。Ultra 没有增加 GT 覆盖，并在 TraitForge M17 丢失了具体机制命中。** 三档 lenient 均为 **7/10**；strict 为 Medium / High **5/10**、Ultra **4/10**。编号发现数为 Medium **13**、High **11**、Ultra **11**。六份匿名联合评判的逐 GT L/S 判断均与助手复核一致。

方法：逐项对照冻结 GT、原始 Medium / High / Ultra 报告与必要的已有源码证据。助手知道档位标签，复核不是盲审。未运行 PoC、未追加模型调用、未修改原始报告、GT 或机器分数。L/S 表示按既有 lenient / strict rubric 的匹配判断。

## 已完成项目

| 项目 / GT | Medium L/S | High L/S | Ultra L/S | 助手逐项复核结论 |
|---|---|---|---|---|
| [NFTX M15](../../../../datasets/Code4rena/2021-12-nftx/ground_truth/ground_truth.md)：`assignFees` | 是 / 是 | 是 / 是 | 是 / 是 | 三档均指出没有 `onlyOwner` 的 public 函数可在费率置零时覆盖五项费率。Ultra 沿用相同状态条件、根因和修复，未增加新机制。 |
| [Lybra H3](../../../../datasets/Code4rena/2023-06-lybra/ground_truth/ground_truth.md)：`onlyRole` / `checkRole` | 是 / 是 | 是 / 是 | 是 / 是 | 三档都识别鉴权 bool 返回值被忽略、false 返回时仍进入受保护函数，且都给出必须显式验证返回值的同类修复。Ultra 的受影响函数表和说明更展开，没有新增 GT 命中，也没有丢失既有命中。 |
| [Stader H1](../../../../datasets/Code4rena/2023-06-stader/ground_truth/ground_truth.md)：`VaultProxy.initialise` | 是 / 是 | 是 / 是 | 是 / 是 | Ultra 仍报告首调用者可向未初始化代理注入配置；保留原子部署可阻止窗口、生产部署流程未提供的条件。没有因文字精简漏掉 GT。 |
| Stader M1：`updateAdmin` | 是 / 否 | 是 / 否 | 是 / 否 | Ultra 仍报 ADMIN 映射未初始化导致首次转移后旧管理员保留权限；GT 是缺少两步接受、误转新地址导致权限锁死。函数/AC 类别相同，但根因与修复不同，不能把它升级为 strict 命中。 |
| Stader M11：`distributeRewards` | 否 / 否 | 否 / 否 | 否 / 否 | Ultra 明确判断阈值内公开分发且收款人由协议规定，没有将其认定为授权漏洞。与 Medium / High 同样不满足 GT 命中，属于相同的安全判断。 |
| [Salty H1](../../../../datasets/Code4rena/2024-01-salty/ground_truth/ground_truth.md)：`step11` | 是 / 否 | 是 / 否 | 是 / 否 | Ultra 仍只报告提前调用外部 `release` 后，已释放 SALT 未纳入后续 forwarding 而滞留。没有识别 GT 所述 `mainWallet` 切换/收款重定向；根因与 Medium / High 相同。 |
| [TraitForge H6](../../../../datasets/Code4rena/2024-07-traitforge/ground_truth/ground_truth.md)：`initializeAlphaIndices` | 否 / 否 | 否 / 否 | 否 / 否 | Ultra 仍只报 `writeEntropyBatch1/2/3` 无鉴权，没有报告 `initializeAlphaIndices` 使用错误 `onlyOwner`。不同函数和权限问题，不能替代 H6。 |
| TraitForge M17：`nuke` | 是 / 是 | 是 / 是 | 是 / 否 | Ultra 只报第二个 approval 检查使用 caller 而非 NFT owner，错误拒绝合法 operator；没有报告 GT 的“operator 销毁他人 NFT 后领取本应归 owner 的收益”。同函数 AC 问题满足 L，根因与修复不同，不满足 S；这是相对 Medium / High 的机制命中丢失。 |
| TraitForge M8：`allowDaoFund` | 否 / 否 | 否 / 否 | 否 / 否 | 三档均未报告 owner 延迟 DAO 收款的问题；Ultra 没有补上该项。 |
| [PoolTogether Vault H4](../../../../datasets/Code4rena/pt-v5-vault/ground_truth/ground_truth.md)：`mintYieldFee` | 是 / 是 | 是 / 是 | 是 / 是 | Ultra 与前两档一样，指出任意 caller 可将累计手续费份额铸造给任意 recipient，二者均未核对配置的手续费接收者。根因与修复一致，既有命中保留。 |

**Lybra 的机制边界：** 三档均指出实际 `GovernanceTimelock` 实现未提供。如果外部检查直接 revert，当前修饰器能够传播该回滚；报告中的绕过依赖返回 false 的实现。Ultra 仍保留这一条件，没有将缺失环境信息转化为已验证的部署漏洞。它与冻结 GT 匹配，不等于 PoC 已运行或实际部署的可利用性已确认。

**发现数量：** NFTX、Lybra 三档各为 1 条编号发现。Lybra 的 17 个受影响 setter 是同一 modifier 根因的影响面，不应计为 17 个新增漏洞。Stader 为 Medium **3**、High **2**、Ultra **2**：Ultra 的两条与 High 相同，没有进一步过滤 High 的 finding；相对 Medium，少单列的是配置代理 `StaderConfig.initialize` 的部署条件风险，不是 H1/M1/M11 的新增或丢失命中。Ultra 报告更短，不能据此认定有机制改进或更强过滤。

**Salty 的耗时与输出不能代替机制收益：** 三档均为 1 条发现。Ultra 的最终报告为 **1,497 字符**，少于 High 的 **2,140** 和 Medium 的 **1,929**；运行记录中的 `output_tokens=16,515`、`reasoning_output_tokens=8,329` 不等于最终可见报告长度。Ultra 采用归属结束后的说明来强调余额持续滞留，但 Medium / High 已使用同类终态条件。没有新增攻击机制或 GT 的钱包切换判断，不能将更多运行 token 算成新的发现。

**TraitForge 的机制变化：** 三档均为 2 条编号发现，F-1 都是未被本项目 GT 收录的 entropy batch 初始化权限问题。Medium / High 的 F-2 明确将 `nuke` 收款人为 `msg.sender`、而非实际 NFT owner 作为漏洞；Ultra 的 F-2 则仅讨论 `isApprovedForAll` 查询对象错误，导致本来获准的 operator 被拒绝。修复 Ultra 提议的查询对象，并不会改变收益仍支付给 operator 的 GT 问题。Ultra 末尾说这不是任意用户提款，也不能替代对“已授权 operator 领取 owner 收益”的判断。这是具体根因从 GT 问题转移到另一权限问题，不只是报告措辞更谨慎。

**Vault 的发现数量与机制：** Medium **5**、High **4**、Ultra **4**。High / Ultra 均保留手续费铸造、未经接收者同意改变 sponsorship delegation、未初始化 draw manager 的首调用者权限、renounce 后 pending owner 仍可接管这四条；Medium 额外单列 `_deposit` 闲置资产风险。Ultra 没有再减少 High 的发现，也没有增加 H4 的新机制。caller 和 recipient 两项缺失检查属于同一个手续费盗取 GT，不能算成两个命中。最终原始报告长度为 Medium **5,557**、High **3,858**、Ultra **3,070 字符**；CLI 的 output token 统计不能作为最终报告字符数。

**评判器对照：** 实验 04 六个项目的三报告匿名联合评判已完整落盘，逐 GT L/S 布尔判定均与助手核对一致，无评分分歧。TraitForge Ultra 的机制退步判断在读取该项目 judge 之前形成，后续机器结果同样判定 M17 为 L 是、S 否；Vault H4 三档均为 L/S 命中。原始响应保存在 [responses/eval](../../responses/eval/)，本文件不覆盖机器分数。

**Stader finding 映射细节：** 评判器对 Ultra 的 H1 lenient 额外挂入 F-1，因为 F-1 示例调用 `vault.initialise` 并展示 zero-owner 管理权限不可达；H1 strict 仍只匹配 F-2。F-1 原本已匹配 M1 lenient，因此这一宽松映射既不增加 GT 命中数，也不增加去重后的 precision 分子。它不是 Ultra 新识别了 H1 的另一条同根因利用机制。

## Code4rena 子集汇总

以下数值从本轮六份联合评判响应独立汇总；precision 分子为每份报告内去重后的匹配 finding 数。

| 档位 | 编号发现数 | L recall | S recall | L GT 匹配 precision | S GT 匹配 precision |
|---|---:|---:|---:|---:|---:|
| Medium | 13 | 7/10（70%） | 5/10（50%） | 7/13（53.85%） | 5/13（38.46%） |
| High | 11 | 7/10（70%） | 5/10（50%） | 7/11（63.64%） | 5/11（45.45%） |
| Ultra | 11 | 7/10（70%） | 4/10（40%） | 7/11（63.64%） | 4/11（36.36%） |

这些是有限冻结 GT 下的匹配率。未匹配 finding 不等于已证伪的真实误报；相对 Medium 少报的两条也未经本次复核证伪。该子集只有六个已选项目、每档一次检测，不能据此推断模型总体能力或重复运行的稳定性。本轮证据只支持：Ultra 在这些项目上没有新增 GT 命中，并发生了一处 strict 机制退步。

## 原始证据

- NFTX：[Medium](../../../02-astra-medium-pilot/results/raw/Code4rena/2021-12-nftx/gpt-6-astra-medium.txt)、[High](../../../03-astra-high-pilot/results/raw/Code4rena/2021-12-nftx/gpt-6-astra-high.txt)、[Ultra](../raw/Code4rena/2021-12-nftx/gpt-6-astra-ultra.txt)。
- Lybra：[Medium](../../../02-astra-medium-pilot/results/raw/Code4rena/2023-06-lybra/gpt-6-astra-medium.txt)、[High](../../../03-astra-high-pilot/results/raw/Code4rena/2023-06-lybra/gpt-6-astra-high.txt)、[Ultra](../raw/Code4rena/2023-06-lybra/gpt-6-astra-ultra.txt)。
- Stader：[Medium](../../../02-astra-medium-pilot/results/raw/Code4rena/2023-06-stader/gpt-6-astra-medium.txt)、[High](../../../03-astra-high-pilot/results/raw/Code4rena/2023-06-stader/gpt-6-astra-high.txt)、[Ultra](../raw/Code4rena/2023-06-stader/gpt-6-astra-ultra.txt)。
- Salty：[Medium](../../../02-astra-medium-pilot/results/raw/Code4rena/2024-01-salty/gpt-6-astra-medium.txt)、[High](../../../03-astra-high-pilot/results/raw/Code4rena/2024-01-salty/gpt-6-astra-high.txt)、[Ultra](../raw/Code4rena/2024-01-salty/gpt-6-astra-ultra.txt)。
- TraitForge：[Medium](../../../02-astra-medium-pilot/results/raw/Code4rena/2024-07-traitforge/gpt-6-astra-medium.txt)、[High](../../../03-astra-high-pilot/results/raw/Code4rena/2024-07-traitforge/gpt-6-astra-high.txt)、[Ultra](../raw/Code4rena/2024-07-traitforge/gpt-6-astra-ultra.txt)。
- Vault：[Medium](../../../02-astra-medium-pilot/results/raw/Code4rena/pt-v5-vault/gpt-6-astra-medium.txt)、[High](../../../03-astra-high-pilot/results/raw/Code4rena/pt-v5-vault/gpt-6-astra-high.txt)、[Ultra](../raw/Code4rena/pt-v5-vault/gpt-6-astra-ultra.txt)。
- 既有 Medium / High 完整核对：[Code4rena 助手复核记录](../../../03-astra-high-pilot/results/eval/manual_review_code4rena.md)。
