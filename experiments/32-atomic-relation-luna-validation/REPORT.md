# 实验 32 报告：原子关系任务的 Luna 检出验证

## 结论

实验 31 的原子关系拆分使 `gpt-6-luna / high` 在四个已暴露 development finding 上从实验 30 的严格 `1/4` 提升到 `2/4`：MIMO 继续命中，BendDAO 从漏检变为命中；TIME/ERC2771 和 Holograph 仍漏检。

因此，当前拆分**有真实增益，但不足以直接作为最终调度方案**。它解决了 BendDAO 的“记录主体与后续受益主体配对”问题，却仍会把一条端到端身份关系切断在不同 atom，或在动态 hook 边界上缺少明确 consumer 绑定。

## 运行完整性

- 模型：`gpt-6-luna / high`；
- 10/10 packet、28/28 atom 完成；
- 0 failed、0 unknown、0 工具事件、0 语义重试；
- 14 条候选；
- 83,407 input tokens、25,328 output tokens、12,459 reasoning output tokens；
- 单并发累计模型延迟 520.852 秒。

## 严格逐案结果

| 项目 | Packets | Atoms | 候选 | Input tokens | 严格结果 | 核心判断 |
|---|---:|---:|---:|---:|---|---|
| BendDAO H-07 | 3 | 7 | 2 | 28,488 | **Hit** | 新命中：明确比较 `loanData.lastBidder` 与 liquidation `params.msgSender`，并指出 NFT 被交付给后者 |
| TIME/ERC2771 V-1 | 2 | 7 | 3 | 15,048 | Miss | 找到 Forwarder → Multicall suffix loss，但落到 `renounceRole`；专门的 burn atom 输出 `no_candidate` |
| Holograph M-01 | 4 | 13 | 8 | 33,540 | Miss | 目标 safeTransferFrom atom 输出 `no_candidate`，未跨动态 source hook 连接到 `onlyOwner/msgSender` |
| MIMO H-04 | 1 | 1 | 1 | 6,331 | **Hit** | 正确识别短 bytes 的鉴权 selector 与实际 delegatecall payload 不一致 |

严格汇总为 TP-style target recovery `2/4`、miss `2/4`、unknown `0`。额外候选没有干净负例，未自动计 FP，因此本实验不报告 precision。

## 与实验 30 的成本比较

| 指标 | 实验 30：项目大包 | 实验 32：原子 packet | 变化 |
|---|---:|---:|---:|
| 模型任务 | 4 | 10 | 2.50× |
| 候选 | 9 | 14 | 1.56× |
| Input tokens | 50,125 | 83,407 | 1.664× |
| Output tokens | 12,209 | 25,328 | 2.075× |
| Reasoning tokens | 6,632 | 12,459 | 1.879× |
| Strict hits | 1 | 2 | +1 |
| Input tokens / strict hit | 50,125 | 41,703.5 | -16.8% |

虽然实验 31 的十个渲染输入总字节略低于四个项目大包，但十次独立回合会重复承担模型指令与上下文开销，所以实际 input tokens 增加 66.4%。命中翻倍使 input-token-per-hit 有所下降，但样本只有四条且全部已暴露，不能据此声称总体成本效率已经优于 ACTaint。

## 为什么 BendDAO 成功

项目大包中，Luna 被 caller-suffix 路径吸引，没有把 `lastBidder` 与 NFT recipient 配对。新的 `stored_principal_effect` atom 直接把以下源码放进同一比较问题：

1. auction 将 `params.msgSender` 记录为 `loanData.lastBidder`；
2. liquidation 使用另一笔调用的 `params.msgSender` 作为 NFT recipient；
3. visible body 中没有二者相等约束。

Luna 随即生成了准确的条件性候选。这证明“记录的主体 × 后续 effect subject/beneficiary”是有效的原子关系边界。

## 为什么 TIME 仍失败

决定性证据全部存在，但被拆成两个不同 atom：

- `route_consistency` atom 负责 Forwarder suffix、Multicall delegatecall 和 `_msgSender()` misrecovery；
- `consumer_effect` atom 负责 `burn(_msgSender()) -> _burn(account)`。

Luna 在前者上找到了机制，却选中 `renounceRole` effect；在后者上只看到“burn 使用有效 caller”的局部一致性，输出 `no_candidate`。同处一个 packet 并不足以让模型自动合并两个 atom。

这说明下一版需要的不是更多 helper，而是一个端到端 atom：

> producer / transport 差异 → parser → 具体 consumer → 具体 effect。

## 为什么 Holograph 仍失败

目标 atom 已包含 fallback 的正常 caller suffix、直接 `safeTransferFrom` hook route、`msgSender()` 和 `onlyOwner`。但 safeTransferFrom 调用的是动态 `SourceERC721()` hook，静态源码没有一条已解析的调用边直接连到某个具体 onlyOwner hook。Luna 因此把 guard 定义视为与该 route 无关，并明确输出 `no_candidate`。

下一版需要把“动态 hook 可能消费的授权约定”本身建成关系，而不是只把同标准 parser/guard 当作 nearby helper：

> 直接动态 hook route → caller-controlled payload tail → 候选 callee 的 parser / guard → 条件性敏感 effect。

这仍然可以保持中性：任务不宣称具体 hook 必然使用 guard，只要求在 source/deployment semantics 不足时输出符合 evidence ceiling 的条件性候选。

## 下一步建议

不要立即扩大项目数，也不要简单增加 atom 数。先仅针对两个 miss 做通用 v2 atomizer：

1. 增加 `end_to_end_identity_effect`，把身份生产/运输/解析与精确 consumer/effect 合成一条关系；
2. 增加 `dynamic_hook_authorization`，显式保留动态 callee、payload tail 和候选 guard 的条件关系；
3. 保留 BendDAO 的 `stored_principal_effect` 与 MIMO 的 `payload_boundary`；
4. 先做零模型证据和数据量审计，再用 TIME、Holograph 两个 development miss 加合法近邻进行小规模 Luna 回归。

在 fresh holdout 与合法对照尚未加入前，本实验只证明“原子化方向可行且边界需要继续修正”，不证明 Detector 已有效。
