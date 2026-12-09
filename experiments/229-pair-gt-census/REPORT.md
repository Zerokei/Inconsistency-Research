# 从全库 GT 反查权限差异函数对

对 registry_version 247 的 117 个纳入案例、191 条登记 finding、171 个去重根因逐项复核，优先处理 Scanner 当前未命中的 55 项。选定版覆盖 116 项，实验 228 的四个根因都在其余 55 项中。把 228 的已验证结果叠加作对照，余集为 51 项。该并集仅用于本次分析。

## 判定口径

1. 确认登记 A 与一个独立的业务入口 B。两条路径在同一实例上写同类持久记录，成员可不同，但对象、键与被保护主体须可对齐。同一个无键配置槽也可构成单例对象，单列其与现版语法的差别。对外部写须说明接收者、实现及主体如何保持一致。
2. 指出 B 自己生效的授权条件，允许展开其同一业务上下文内的 modifier、继承 hook 或 helper。从下游另一个调用者的身份取证不能直接充作 B 的前置义务。将条件投影到 A 的对应业务分支须能修复登记的权限缺口，同时保留有源码依据的合法操作。
3. `strict` 满足上述条件，`adjacent` 有关联证据但需要改变定义或补证，`no_evidence` 在本轮材料中缺乏合格的对应。弱关系有多个时，归类只表示当前最强证据。按 228 的报告门槛允许有证据的政策推断，分别说明所依赖的前提。
4. 将确认的语义目标与 205 的完整队列、207 对指定谓词的独立裁决和 228 的真实回执比对。找不到所需 A/B/谓词的为静态漏筛；已入队但未报的另按入口记录。超出 196/202 冻结语法的目标标明需扩展，不将其说成既有实现应当能够解析。全库分母以根因为单位，两个 yAxis 配置争议维持原裁决。

这是 GT 知情的回顾。三名 gpt-6.2-sol 研究助手按固定序号各查 57 个根因，沿用历史复核作导航，主审复核新增项、与历史层级的分歧和替代方向。标签和来源只用于范围评估。本次不运行模型终审，不用人工确认目标推算新项目精度。

## 根因与漏筛

| 样本 | 有同记录、可迁移谓词的参照 | 有相邻机制或待补证 | 未取得参照证据 | 根因数 |
|---|---:|---:|---:|---:|
| Scanner 选定版已覆盖 | 12 | 90 | 14 | 116 |
| Scanner 选定版未覆盖 | 6 | 44 | 5 | 55 |
| 合计 | 18 | 134 | 19 | 171 |
| 叠加 228 后仍未覆盖 | **2** | 44 | 5 | **51** |

八项以业务对象的键对齐，十项为无键状态。八项中 228 实报四项，另两个已由其他 Scanner 家族覆盖，两个仍在余集。若范围扩至可迁移的单例槽检查，共有 18 项与 228 的四项实报对应，余下 14 项中 12 项已由选定版覆盖。#2 是阶段门槛，若也要求 P 直接表示主体、代理或对象资格，则 18 项变为 17 项，余集里的两项相同。134 项相邻案例中有不少需要明显改变业务假设，不能据此估计任一扩展的覆盖率。

| 对齐方式 | GT | 受保护对象及谓词 |
|---|---|---|
| 按键，228 已报告 | #7 Centrifuge、#89 INIT、#97 Maia、#171 yAxis | 领取额度持有人、订单仓位归属、策略 token 准入、策略所属 vault 准入 |
| 按键，Scanner 其他线已覆盖 | #53 Land、#76 ReaperVaultV2 | 同一 NFT 的实际 owner 与代办人；同一份额余额在代办赎回时的 allowance |
| 按键，Scanner 与 228 都未覆盖 | **#82 Ethena、#94 LensHandles** | 转移、赎回或授新权时，状态限制应查询哪个持有人 |
| 单例，已有其他线覆盖 | #22、#38、#48、#54、#61、#73、#111、#112、#140 | 同一角色、费率或配置槽有两个写入口，其中一个要求现任 admin、owner 或 DAO。多个案例重复同一种所有权重设 |
| 单例，治理阶段，已有其他线覆盖 | #2 Backd | 发行时间线只能在治理启动后推进。可参照的是 B 的启动标志，公开维护入口继续允许任意 caller |

与实验 153 更正后的 16 个历史参照相比，本轮新增 #76、#82、#94，另把 #101 移入相邻组。#101 的两个 VirtualAccount 入口均可代表账户发起外部调用，两个目标和方法均由入参指定，无法静态绑定到同一具体账本。#39 的两项 token 指针和 rate/startTime 虽同属一个配置 struct，也没有共同的业务键或同一配置槽。这两个边界防止把任意外调或打包布局当成同一权限义务。[实验 153](../153-pair-level3-census/REPORT.md) · [主审裁决](adjudications.json)

## 两个新增语义 FN

| GT | A 的业务路径 | B 的生产参照 | 可迁移条件及适用范围 |
|---|---|---|---|
| #82 Ethena M-01 | `withdraw/redeem → _withdraw` 冻结检查查询 caller、receiver，随后扣减 `_balances[_owner]` | `transferFrom → _transfer` 扣减 `_balances[from]`，普通转出的 hook 对实际 from 查同一冻结角色 | 在会支付底层资产的提款路径补查 `_owner`。正常代提和独立的管理员销毁分开处理。已核验固定版直接添加该条件。[提款](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3479) · [转出](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3493) · [固定版](../../datasets/test_cases/ethena-m1/fixed/StakedUSDe.sol#L233) |
| #94 LensHandles M-08 | `approve` 在授予非零地址时查询 `Guardian(msg.sender)`，获准 operator 可以代表 owner 执行。写入 `_tokenApprovals[tokenId]` | `transferFrom → _transfer` 核实 `ownerOf(tokenId) == from`，实际 hook 查询 `Guardian(from)`，同时清除上述槽 | 按 GT 的 Guardian 持有人保护政策，在新增授权分支查询 `ownerOf(tokenId)`，保留现有 caller 检查及撤销授权例外。该项由 buggy 源码与 GT 支持。[授权](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L3087) · [核实 from 并清槽](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L2812) · [持有人检查](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L3214) |

在 205 的 17 对全量队列中，连这两个项目的候选都没有。已由 207 核对为正确谓词的八对来自四个原开发根因，228 各报告了至少一个入口。故 #82/#94 消失在终审前。同时，Centrifuge 的 deposit、yAxis 的 removeStrategy 都有正确候选而未在 228 报告，这属于另一种**入口级** FN。[完整队列](../205-all-pair-review/queue.json) · [逐对适用性](../207-pair-taint/judgments.json) · [终审记录](../228-pair-reportability/results.json)

196 本地规则要求可识别的正向准入查询或归属比较，且依赖入口直接写记录。202 补充了同一持久接收者上的受限跨合约形式。两例新增目标涉及同一合约继承树内的写入、虚分派 hook 以及负向角色检查，Lens 还需要识别 `delete` 和 `ownerOf(tokenId)` 派生的主体。要验证的差异可以写成：先由业务写确定实际持有人 h，再比较同一限制 P 在 B 上是否作用于 h，以及 A 的对应分支是否只检查了可能与 h 不同的主体。没有通过消融实验逐项归因于某个语法节点。[196 的匹配规则](../196-guarded-write-pairs/protocol.md) · [202 的跨合约规则](../202-intercontract-guarded-writes/protocol.md)

## 另外可研究的三种关系

| 候选关系 | 可复核的 GT | 低成本筛选依据及需要排除的情形 |
|---|---|---|
| 同一业务方法的对象键来自谁 | #123 Spartan M-03 尚未覆盖。单笔传 `msg.sender`，批量传外部可选的 `member`，最终进入同一个金库领取方法 | 要求同一接收者、方法、参数位置和业务效果。一侧的键固定到 caller，一侧可独立选择。还需确认第三方改变了本人的领取时机或权重；合法 keeper 或保留既有权益的代办不能直接算阳性。[两个入口](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L631) |
| 资格依赖的身份维度在使用时消失 | #49 Bridge、#102 Maia H-02、#1 Axelar M-06 均未覆盖。分别是链对粒度的登记更新了 token 全局提款角色；验证来源链后的账户选择只按地址；同址分支绕开逐链来源验证 | 从同一授权决定的登记、消费或并列成功分支，比较 `(domain, identity)` 与 `identity` 在何处被使用。#49、#102 适合先试有存储证据的形态。#1 需要额外比较提前返回。按设计跨域共享的身份需保留为正常对照。[Bridge 角色登记](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L1278) · [Bridge 提款](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L1475) · [Maia 账户键](../../datasets/test_cases/maia-2023-09-h2/buggy/RootPort.sol#L2836) · [Axelar 分支](../../datasets/test_cases/axelar-m6/buggy/RemoteAddressValidator.sol#L429) |
| 代存入口改写既有仓位的提款资格 | #110 Munchables H-01 未覆盖；#124 Spartan 的第三方重锁已由其他家族覆盖 | 写端允许第三方指定受益人，更新受益人已有仓位的时间戳，读端用该字段限制其提款。按笔建立独立锁期且未影响既有可提款金额，是正常对照。此类可读写两个不同入口，提款侧无需提供供复制的授权谓词。[Munchables 写](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2814) · [Munchables 读](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2842) · [Spartan 写](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2508) · [Spartan 读](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L2583) |

另有 #93 Lens FollowNFT。独立 unfollow 路径与 Hub 的暂停门槛是明显的回查线索，但当前 buggy 快照缺少导入实现以验证完整调用链，暂停是否应覆盖 NFT 自主操作亦有政策前提。单列补证有助于区别语法漏筛、归档不足与设计歧义。[分片记录](middle.json) · [主审记录](adjudications.json)

## 材料与复核

[固定清单及输入哈希](manifest.json) · [171 项与 Scanner 映射](cohort.json) · [第 1–57 项](first.json) · [第 58–114 项](middle.json) · [第 115–171 项](last.json) · [主审裁决](adjudications.json) · [统计](summary.json)。分片按清单序号分配，GT ID 保留已有编号。每条含 A、B、P、storage、源码锚点、判定原因和替代方向，证据不足时相应字段可空。复核程序使用 203 的压缩注册表校验输入及登记源码哈希，核对全部 191 条 finding 的身份、171 个根因分片、行号和队列，并重算统计。

```sh
uv run --offline python experiments/229-pair-gt-census/verify.py
```
