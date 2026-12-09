# 权限参照函数对 · 代办操作中的持有人检查

## 原讨论中的 V2 定义

此前讨论 V1 与 V2 的区别时，候选规则写作：

```text
V2 候选 = V1 候选 ∪ {
    A、B 写同一业务记录 R[k]；
    从 R[k] 或其权属账本确定持有人 h；
    B 在对应分支检查 P(h)，A 只对 S_A 中的主体检查 P；
    A 的入口条件不能保证 h ∈ S_A
}
```

先找 A 时，从业务写入确定 h，再记录 A 在具体代办分支上用同一 P 检查过的主体集合 S_A。这里要问的是，走到该写入时，路径条件是否已经保证 h 等于某个受检主体。找到独立参照 B 后，由终审核对 B 的 P(h) 对 A 的业务分支是否适用。同一 (A, P, h) 的多个 B 合并为一项审计任务。下文的 allowance、operator 和 getter 是实验 236 识别这两个项目的手段。[原有两案复核](../../experiments/229-pair-gt-census/REPORT.md#两个新增语义-fn)

## 目标与检索顺序

以 [V1](../../experiments/235-a-first-pair-corpus/v1/RELEASE.md) 为冻结基线。扩展分支沿用“先找 A，再找 B”。注册范围为 registry_version 249。Ethena M-01 和 LensHandles M-08 是主集开发目标。本轮仅针对这两个已知正例。

设 C 为实际操作人，H 为受影响权益的持有人，P(x) 为作用于主体 x 的业务准入条件，R(k) 为具体余额或授权记录。限制角色、白名单和 Guardian 分别保留自己的策略标识、允许或拒绝方向和启用条件。

1. **独立选 A。** 从公开入口沿可解析的继承、super、内部调用与 hook 定位权益变化，向上追出 H 的来源。只保留允许 C 代表 H 操作、在这一业务分支上会扣减 H 的余额或授予对其资产的新权利、且有 P 检查却只落在其他人身上的入口。H 可以是扣款账户，也可以是按 tokenId 读取的 owner。allowance 和 operator 权限证明代办资格，和 P 分别记录。若识别到所有相关路径都有 P(H)，排除；路径或主体未解析完整时标记证据不足。
2. **为 A 检索 B。** 要求属于同一资产、同一记录种类及可对齐的业务键，并能从 B 的实际路径找到同一策略 P 对 H 生效的依据。本轮要求 B 明确查询持有人或经源码验证与持有人相等的地址。应保存两端策略条件、角色来源及影响记录的源码位置。
3. **判断可迁移性。** Taint 分别回答 A 是否缺少等价的主体限制、B 的限制是否也适用于 A 的特定业务分支。若项目只要求中介取得操作许可、允许持有人自由委托，P(C) 可以是正确实现。

## 两个开发目标的源码对照

| 样本 | A 与受影响权益 | B 与持有人检查 | 适用范围 |
|---|---|---|---|
| #82 Ethena M-01，主集 | withdraw / redeem 经 _withdraw 按 _owner 扣份额，检查完全限制角色时查询 caller、receiver | transferFrom 的正常转出路径对扣款账户 from 查同一角色 | 涉及底层资产付款的普通提款。继承 hook 对销毁有例外，需保留 to 的分支语义。固定版给提款补了 _owner 检查。 |
| #94 LensHandles M-08，主集 | approve 给非零地址授予 tokenId 的新权利，Guardian 检查查询 caller，父类允许获准 operator 代办 | transferFrom 核实 ownerOf(tokenId) == from，hook 查询 Guardian(from)，转移时清除同一 token 的审批记录 | 新增授权。撤销已有授权是源码中明确保留的操作。 |

[Ethena 提款与 hook](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3472) · [Ethena 修复](../../datasets/test_cases/ethena-m1/fixed/StakedUSDe.sol#L233) · [Lens 授权与撤销例外](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L3087) · [Lens 转移时绑定持有人](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L2812)

## 与冻结版的差异及验证口径

从 V1 归档恢复后，仅对这两个项目从源码重跑了两阶段，逐项复核与 235 的冻结输出一致。Ethena 的 StakedUSDe 有 20 个可修改状态入口，保留 0 个。LensHandles 有 10 个，保留 burn、DANGER__disableTokenGuardian 和 enableTokenGuardian，目标 approve 在第一步已经落选。两个项目最终均为 0 对。因此扩展要从全部源入口恢复委托权益效果和真实持有人，仅对旧 801 个 A 查更多 B 无法找回这两案。[冻结 A 清单](../../experiments/235-a-first-pair-corpus/results/seeds.json.gz)

验证时先保存新分支独立筛出的 A，再保存全部 B。按有向 A/B、同一 P、H 的身份来源、分支作用域评分。主集以两个根因计，Ethena 的两个入口另外计数。先用 Ethena 既有固定版和 Lens 撤权分支检验显式例外，再在这两个项目内比较与 V1 的候选重合、净新增送审对数及裁决。实验 236 已实施 A 选取。两案的新分支合计选出 3 个 A，与 V1 取并集共 6 个，真实固定版和两个合成对照均零新增。后续单独测量 B 与终审。[A 阶段实测](../../experiments/236-holder-policy-a/REPORT.md)

[实验 237](../../experiments/237-holder-policy-pairs/REPORT.md) 完成配对与两案源码复核。两项目的 3 个新 A 都找回直接参照 transferFrom。计入其他满足条件的公开入口共有 8 对，合并为 3 项待审。业务适用性对照 GT 复核，模型裁决及留出集尚未评测。

[实验 239](../../experiments/239-holder-policy-taint/REPORT.md) 的三份源码包沿用 228 提示，终审均以登记机制报警。withdraw 和 redeem 共用 Ethena M-01，approve 对应 LensHandles M-08。开发根因 2/2，纯正例单轮评测。

[实验 240 全库评测](../../experiments/240-pair-corpus-evaluation/REPORT.md) 在 113 份输入中复得此前 3 项扩展义务。按 229 的八个按键语义 GT 计 Recall 6/8、根因 Precision 6/9；每条报警的 Precision 为 7/10。

[分母复核](../../experiments/240-pair-corpus-evaluation/scope-review.md) 说明 Land 和 Reaper 的代办资格差异与持有人业务策略的区别，以及两例与 V1 规则的边界。

## V3 提案：处分既有权益时的权属与代办授权

**范围复核结论：撤回这次扩展。** 第一次扩展有一个可以跨项目复用的比较量：固定同一项业务策略 P 和同一持有人角色 H，比较两个入口分别对谁执行 P。下面的提案在 Land 上比较地址与权属账本的绑定，在 ReaperVaultV2 上比较对第三方扣款的金额授权。两案都能找到有解释力的 B，但共同写入权益账本并不能确定应比较哪项权限。现有证据不足以把这两项检查作为同一项扩展纳入。两案保留为按键语义邻例，以下记录原提案供追溯。[实验 240 范围复核](../../experiments/240-pair-corpus-evaluation/scope-review.md)

设 A、B 为独立公开入口，C 为实际操作人，R[k] 为写入前已存在的权益记录，H 为写入前的持有人，x 为操作中当作持有人使用的地址。数量型权益的 q 取实际被扣的权益单位。对象型权益按对象键 k 确定 H；按账户记账的余额以被扣账户为 H。H 的依据来自权属记录或扣账键。

```text
V3 候选 = V2 候选 ∪ {
  (A, B) |
  A 的外部入参可选择被扣减或销毁的既有权益，且该权益可能属于 C 以外的人；
  B 在可比业务分支上处分同一账本中按相同角色定位的权益；
  存在一个权属或代办条件 Q，B 的该分支在 Q 不成立时无法成功处分；
  将 B 的角色和权益单位映射到 A 后，A 存在成功处分且该 Q 不成立的路径。
}
```

Q 只取两类。权属绑定要求 x 等于该对象写入前的真实 H。代办授权要求在 C 与 H 不同时，C 具有处分该项权益的权限；证据可以是对此对象有效的 operator，或 H 对 C 授予、足以覆盖 q 的额度。保留源码认可的等价授权路径。其他角色限制、转账接收地址约束及一般金额检查均不单独构成这两类 Q。

**先找 A。** 仅凭入口和可解析的内部调用找到账本写入，记录 C、对象或扣账键、H 的来源和 q。把“声称的持有人只由外部参数互相印证”或“可能扣减第三方权益，而现有检查未建立操作者的处分权限”作为待核差异。两类满足其一即可。只因调用或主体解析失败而未知时，单列证据不足。

**再找 B。** 在同一运行实例内按账本声明与键角色查找独立入口，追踪使其处分成功所必需的实际检查，记录 B 的条件及其在 A 上的对应。若 A 的成功路径蕴含等价授权，则排除该项差异。若检索仅找到静态候选，交由 Taint 核对路径及 Q 对 A 业务分支的适用性，再依照 228 判断报告价值。多个 B 佐证同一 A 的同一条件时合并审查。

| 案例 | 独立选 A 的源码线索 | B 给出的 Q |
|---|---|---|
| #53 Land | 公开的 _burn(from, owner, id) 改写该 id 的所有权并减少 from 的持有数，from 与 owner 均源自入参 | transferFrom 在内部检查 from 等于按该 id 读出的真实所有人，并核对操作者资格。单就权属绑定已能构成一项差异。 |
| #76 ReaperVaultV2 | withdraw 和 redeem 沿内部调用销毁入参 owner 的 shares，且实际 caller 可以不同于 owner | transferFrom 扣减同一份额账本前核验持有人给 spender 的额度。映射到 A 的代办分支是 allowance(owner, caller) 足以覆盖被销毁的 shares，保留无限额度语义。 |

以上两项为人工源码对照。V3 未进入实现或评测。[两案源码与冻结范围](../../experiments/240-pair-corpus-evaluation/scope-review.md)
