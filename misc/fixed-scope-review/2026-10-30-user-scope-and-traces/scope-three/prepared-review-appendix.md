# 对 prepared-scope 和其余两案的复核意见

## Connext、SafeMoon、RabbitHole 的结论措辞

三个 `prepared-scope/*.json` 的 `authorization_review.status = no_additional_issue_found` 可以接受，前提是把它解释为“按本轮限定范围、针对已复核授权路径未发现额外问题”，而不是全面安全证明。最新用户假设足以解除历史生产状态的阻塞：Connext 的客户端校验按合理行为处理；SafeMoon、RabbitHole 按独立项目正常初始化和正确角色配置处理。

结论并非只重复原修复判断。Connext 已有固定版本主合约、依赖和调用链上下文，且验证记录覆盖 addLiquidity/addLiquidityFor 的付款人与记账主体、approved router/asset 检查；按用户边界，无须继续把 off-chain 签名策略列为权限缺口。SafeMoon 的固定完整实现没有外部任意 `from` burn，普通 `transferFrom` 检查 allowance，owner/proxy-admin 入口属于受信任配置路径。RabbitHole 的 Receipt/Tickets 两种 mint 接口及批量 mint 共用有效 `onlyMinter`，Factory 的领取入口校验签名、单地址和总量限制；owner 控制 minter 的配置已由用户授权按正常项目配置假设处理。

建议 prepared 文件里统一用“在已复核的固定源码授权路径及上述假设下，未发现额外权限问题”。现有历史 `verification.results` 中“客户端/生产绑定仍未证实”等句子是旧轮次的事实记录，可以保留，但应避免让最终 `summary` 或当前 `authorization_review` 看起来仍受这些事实阻塞。SafeMoon/RabbitHole 对正常初始化的假设应继续明确写出，因为它是源码入口公开、但可在标准原子部署中安全配置的边界条件。

## PoolTogether (`pooltogether-prize-m6`)

这里存在真实的固定版本调用者源码缺口，不只是没证明部署历史。选定 fixed commit 的源码树没有准确版本的 Vault/DrawManager 实现；未找到的代码会决定协议里哪些合约能以自身地址调用 PrizePool，以及对 claim 参数如何校验。不能用相邻版本或最新 Vault 代替。

原 M-06 的根因和修复本身不需要 caller：当前 [PrizePool.sol](/Users/chritch/CodeLibrary/Inconsistency-Research/datasets/test_cases/pooltogether-prize-m6/fixed/PrizePool.sol:294) 的 `setDrawManager` 验证 `msg.sender == deployer` 并只允许首次赋值；`:283-288` 的 `onlyDrawManager` 保护管理操作，`:333-339` 的 reserve 提款受其保护。部署参数、谁是 deployer、drawManager 是否正确提供，属于新项目配置或特定实例部署事实；按正常配置假设可以不阻塞源码层面的 M-06 修复结论。

仍然真实待判断的集成授权点是 `claimPrize`：`:403-410` 对外开放，`msg.sender` 被用作 vault 命名空间（`:421-431`），而 `_prizeRecipient`、`_fee`、`_feeRecipient` 来自调用参数（`:407-409`、`:445-469`）。目前缺准确版本 Vault/claimer caller，因而不能确认它是否约束调用身份、收款人和 fee recipient，或是否刻意允许 permissionless 提交。现有 PrizePool 自身校验赢家、fee 不超过 prize size、并按 caller vault 记录 claim；现有材料没有证明可绕过这些校验的具体攻击交易。因此应把此项写成“缺 caller，尚不能确认集成授权边界”，不要写成已发现漏洞，也不要说 M-06 setter 仍可被抢占。

用户可以按这个具体设计问题决定是否要继续卡住整体授权结论：**claimPrize 是否应只由真实 Vault/claimer 代表用户提交，并由调用者验证 prize recipient/fee recipient？** 如果协议预期任何人都能代为提交，则补入准确版本 caller 后再核对参数约束；如果本轮只审 M-06 的 fixed setter，则无需把缺失 caller 当成该修复的阻塞项。

## yAxis (`yaxis-m13`)

此案当前 caller/callee 与固定版本策略、Vault、Manager、Converter 代码都已补齐。剩余的部署角色、实际 Vault→Controller 映射、外部地址/版本，是特定实例的链上绑定证明；在“按项目源码和合理角色模型审查”时可以从源码结论阻塞项中移出。

但还留有一个具体、caller-independent 的权限政策点：[Controller.setCap](/Users/chritch/CodeLibrary/Inconsistency-Research/datasets/test_cases/yaxis-m13/fixed/Controller.f745a360.sol:242) 受 `onlyStrategist` 和 `onlyStrategy(_strategy)` 限制（`:248-252`；角色在 `:654-656`、策略 allowlist 在 `:662-664`），却没有检查 `_vault == _vaultStrategies[_strategy]`。当策略余额高于新 cap 时，该函数从策略提取差额并转给调用者提供的 `_vault`（`:253-271`）。因此，若多个 Vault 共用 Controller，strategist 可以把一个已允许策略的资产差额转到另一个 Vault；代码中是否有意赋予 strategist 这种跨 Vault 调度权，不能由缺少生产交易来回答。

这不是普通用户绕过 strategist 的已证实攻击，也不应因为 `setCap` 缺归属检查就自动记作漏洞。需要用户确认的准确问题是：**全局 strategist 是否被信任可以跨 Vault 改 cap 并把策略提取资产转给任意 Vault；还是 `setCap` 应像按 Vault 管理的策略那样限制目标 Vault 为该策略登记的 Vault？** 如果前者是协议政策，授权边界可接受；如果后者才是意图，则应继续把缺少绑定检查保留为源码授权问题。

## 给用户的待判断清单

| 案例 | 真正剩余的判断 | 仅属历史/实例证明、可在合理假设下排除 |
|---|---|---|
| PoolTogether | 准确版本 Vault/claimer 的缺失使 `claimPrize` 调用身份和 recipient/fee 参数约束无法闭合；当前没有已证实攻击路径。 | 谁部署 PrizePool、具体 drawManager 地址和实例交易。原 `setDrawManager` 修复已由源码直接验证。 |
| yAxis | `setCap` 是否允许全局 strategist 跨 Vault 路由策略提取资金；这是实际源码能力加授权政策选择。 | 特定生产 strategist、Manager、Vault、Strategy/Converter 地址及历史角色变更。 |

从用户需要回答的问题看，PoolTogether 是“是否需要把真实 Vault/claimer caller 纳入审查范围”，yAxis 是“strategist 是否可被信任跨 Vault 管理资产”。两者性质不同；前者缺少准确 caller 源码，后者完整源码已在，只欠权限政策边界。
