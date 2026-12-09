# 实验58：ABR-2 Effect-Subject Entitlement Detection 报告

## 结论

ABR-2 在两个已知 development GT 上通过：静态候选恢复 **2/2**，端到端 GT 关系恢复 **2/2**；两条合法近邻均被正确排除，误报 **0/2**。16条无GT预选的生产候选中仅2条被 Luna 确认，且恰好分别覆盖 BendDAO H-07 与 Vault H-04，没有额外 confirmed 候选。

这个结果证明，新通道能补足旧 Binding Replacement Detector 的一个真实关系边界：旧算法只比较“同一 consumer slot 在不同调用处绑定了谁”，而这两案需要比较“敏感效果实际给了谁”与“源码中谁持有该对象的权益/配置”。它仍不是未见项目的 recall/precision，也不表示未来 Replacement 路线已经完成。

## 静态关系

通用候选条件为：

1. 存在外部可达入口；
2. 调用产生 asset movement、mint/burn、supply、transfer 等敏感效果；
3. beneficiary-like 地址槽由 caller-derived 或外部地址参数控制；
4. 同一语义域存在源码导出的 entitlement-role 地址表达式；
5. 两个表达式未被静态证明相同。

权益候选只来自两类通用 producer：typed address state，或在邻近敏感效果中使用的稳定 object-qualified beneficiary。共享对象根或共享领域词提供关系约束；不使用函数名/案例名特判，也不做Top-K。最初宽出的20条中，4条没有外部可达入口，无法形成“谁能实际行使控制权”的命题，因此按通用前置条件剔除，最终为BendDAO 8条、Vault 8条。

旧 Detector 在两个项目中产生73条 legacy claim，却没有目标关系；新通道静态恢复2/2。

## 任务与效果解析

旧 BR-1 Claim adapter 默认寻找 comparison point 返回后的最近效果。对 effect-subject 关系这不正确：受保护效果通常发生在接收地址参数的 callee 内。实验58因此用通用规则重投影 Catalog effect：优先选择当前 consumer/callsite 内，且 beneficiary/affected subject 与地址槽匹配的效果。

该规则把四个关键任务分别落到：

- BendDAO 直接转出分支：`IERC721Upgradeable.safeTransferFrom(..., to, ...)`；
- BendDAO supply 分支：`tokenData.owner = to`；
- BendDAO 合法退款：`SafeERC20Upgradeable.safeTransfer(..., to, ...)`；
- Vault 目标及合法存款：各自对应的 `_mint(receiver, shares)`。

所有16条生产候选均生成独立 Role–Capability–Effect 任务并进入模型，没有用Oracle选择目标候选。两个合法对照是：赎回时向记录的 `lastBidder` 退回托管出价；存款付款人选择不同的份额 receiver。

## E2E结果

| GT关系 | 静态恢复 | Taint结果 | 方向 | 结论 |
|---|---:|---|---|---|
| BendDAO H-07：清算效果主体 vs `loanData.lastBidder` | 2个效果分支 | 1 confirmed / 1 refuted | escape | 关系级命中 |
| Vault H-04：`_recipient` vs `_yieldFeeRecipient` | 1个效果分支 | confirmed | escape | 命中 |

BendDAO 的 supply-as-collateral 分支被正确确认：拍卖结束后没有约束 `params.msgSender == loanData.lastBidder`，当前调用者可成为 `tokenData.owner`。直接 transfer-out 分支被模型误判为“permissionless liquidator 合法取得NFT”，是本轮明确的分支级FN。因此应同时报告：GT关系2/2，但效果分支只有2/3。

Vault 被正确确认：`mintYieldFee` 无 caller 授权约束，任意调用者可以选择 `_recipient`，减少 `_yieldFeeTotalSupply` 并把份额铸给该地址；源码同时存在 owner 配置的 `_yieldFeeRecipient`，却没有将两者绑定。模型将 `unauthorized_effect_reachable` 判为 established，将 `authorized_effect_blocked` 判为 refuted。

生产候选原始分布为2 confirmed、1 conditional、13 refuted。两个 confirmed 都属于上述目标；Oracle之外候选没有自动计为干净负例，但本轮没有额外 confirmed。两个显式合法对照均为 refuted/none。

## 输出契约问题

18个模型输出均满足：

- claim/alignment/role身份原样保持；
- 必需 `audit_principal_bindings` 查询已执行；
- 源码与query引用有效；
- `confirmed` 至少有一个 established 方向谓词，其他状态没有 established 谓词。

但实验56继承的辅助枚举联动硬约束只接受3/18。例如模型可以整体 refute 某一候选，同时把 policy witness 标为 ambiguous/insufficient；或者正确确认 Vault，却把配置 witness 标为 `supports_alignment`（其语义是“配置支持预期主体”，实际上恰好支持错位结论）。这些辅助字段存在主宾歧义，不应覆盖清晰的 top-level status、独立方向谓词和文字证据。

因此实验58保留所有原始 metadata/output，不修改模型结论；离线裁决只放宽辅助枚举的硬拒绝，仍严格检查身份、证据来源与核心状态—方向一致性。核心输出18/18有效，旧辅助契约仅3/18有效。下一版应简化或重新命名这些辅助字段，而不是让它们继续作为终局硬门。

## 运行与成本

v1响应Schema缺少服务端要求的显式JSON `type`。批处理停止前有10个请求被API以400拒绝，另1个尚未开始的子进程随批次停止；均无模型输出、无tool call、无usage。失败历史原样保留。v2只修复Schema兼容性，任务、Prompt和模型不变，18个真实回合各执行一次，无语义重采样。

v2总计198次查询，3,253,058 input tokens，其中2,496,512 cached（约76.7%）；58,403 output tokens，22,395 reasoning output tokens。本轮优先验证能力上限，没有做token压缩，因此不能直接当作ACTaint成本对标结果。

## 结论边界与下一步

本轮样本仍是路线图中的已知development案例。可以确认的是：

- `effect_subject_entitlement` 是旧同slot比较之外必要且通用的第二条静态路径；
- 该路径能自动把两项新GT送入判断层；
- 当前Taint在项目级能命中两案，并正确排除两条明确合法近邻；
- BendDAO分支不一致和辅助输出契约是下一步的真实缺口。

下一步不应立刻继续扩案例。应先冻结实验58，修正Taint输出接口：以两个方向谓词和核心授权状态为主，删除或重新定义 `policy_witness_assessment` 等容易主宾混淆的硬联动；随后再进入ABR-3（Vader两种origin关系），检验同一接口能否覆盖入口/效果组合差异。
