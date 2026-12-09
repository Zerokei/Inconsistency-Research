# 实验 12 接续

状态：开发回归已完成并冻结。`candidates-v2 + policy-v1 + detect-v10 + gpt-6-luna/high` 是自 2026-11-06 起冻结的 Quick-5 development regression baseline；严格结果为 8 TP / 0 FN / 0 unknown。该集合是已知开发集，不是盲测，8/8 不代表未知项目上的泛化能力。

冻结约束：不得覆盖现有 prompt、请求、响应、裁决、结果或哈希，也不得继续依据 Quick-5 调参后把同一集合称为独立验证。后续方法调整必须另存 prompt、候选器和运行身份版本；泛化评估应使用冻结后建立、未参与规则开发的项目与根因家族盲测集。

当前目标是让五个开发项目组中的 8 条 canonical GT 全部得到 strict 命中，同时保留已知正常行为负控。先运行 `tools/prepare.py` 生成内容寻址的中性输入，再运行两阶段 detector；每轮改动必须另存 prompt/request 版本，旧输出不可覆盖。

已知评估注意事项：TraitForge M-17 当前数据集 reference 的文字见证错误地同时给 NukeFund 单 token approval；该情况下 `getApproved(tokenId) == address(this)` 已成立。实验评估使用不改变 GT 身份的正确见证：owner 分别全局授权 operator 与 NukeFund、该 token 无单项授权，operator 调用时实现错误查询 `operator -> NukeFund` 而非 `owner -> NukeFund`。这项纠错不进入检测输入。

2026-11-06：已生成 5 个中性源码包及 5 份 policy-v1 冻结请求，8 项实验定向测试通过。`sample-01-policy-v1` 在调用模型前因宿主权限阻止 Codex app-server 初始化而失败：无 `turn.started`、无 usage、无源码外发；该失败原样保存在 `results/raw/sample-01-policy-v1/`。已实现新的不可变 `run_label` 执行身份，旧记录不会覆盖。宿主安全审查要求用户明确同意把五组登记 buggy Solidity 源码发给已登录的 Codex 服务；获得同意后从 `sample-01 --run-label host1` 继续。每个检测输入仍不含 case/finding ID、description、GT、报告、ACTaint 结果或 fixed 差异。

随后用户明确允许源码外发。`sample-01-policy-v1-host1` 使用 `gpt-6.1-sol / high` 启动，记录到 35,924 input / 7,838 output tokens，但传输重连后被完整性规则判为失败。用户进一步要求所有 LLM 漏洞检测默认使用 `gpt-6-luna`，以便与 ACTaint 的 LLM 能力对齐。因此该 Sol 任务仅保留为排除的开发/失败记录，不复用其 policy 输出，不进入主检测或评估。主请求使用新身份 `*-luna1`。

Luna 的 `sample-01-policy-v1-luna1` 与 `sample-01-detect-v1-luna1` 均成功。首轮 detector 已恢复零地址身份碰撞，却因为 `vaultOwner()` 实现不在输入中而把它放进 `rejected_hypotheses`，严格评估为 0 TP / 1 FN。该结果与裁决已冻结。`detect-v2` 增加通用规则：外部身份返回值缺少源码可见的存在性保证时，不能作为本地相等性授权安全的正面证据；若一侧确定可默认零且本地敏感效果仅依赖相等关系，应报告带明确前提的条件性候选。下一步复用成功的 policy-v1，只运行 `sample-01-detect-v2-luna1`。

`sample-01-detect-v2-luna1` 已严格命中 MIMO 的 1 条 canonical GT，两份 setter 报告去重计为 1 TP，负控成立。随后 `sample-05-detect-v2-luna1` 未命中 Connext H-01：它把 Router 对 TransactionManager 的 allowance 误当作任意外部调用者选择 Router 为付款人的授权；另报的 fulfill 签名绑定问题只保留为 unresolved extra。该首轮结果冻结为 0 TP / 1 FN。`detect-v3` 增加通用的 delegated-allowance continuity 规则，下一步只重跑 sample-05 detect。

`sample-05-detect-v3-luna1` 仍未命中 H-01，继续错误地以 token allowance 或项目未明说禁止为理由拒绝 caller-selected payer 主张；首轮额外签名问题仍为 unresolved extra。该结果同样冻结为 0 TP / 1 FN。`detect-v4` 把 token pull 关系形式化为 C（外部 caller）→S（protocol spender）→P（资产 owner/payer）→B（记账受益人），规定 allowance P→S 不能充当 P→C 授权，并列出有效委托例外。下一步仅重跑 sample-05 detect-v4。

`sample-05-detect-v4-luna1` 已严格命中 Connext H-01，正常 caller-funded deposit-for 负控成立。`sample-03-detect-v4-luna1` 则 0/2：自由 policy 清单漏掉了 NukeFund.nuke；H6 虽追踪到跨合约调用，却以 owner 可能转移为由拒绝。零模型 `candidates-v1` 从同一中性源码准确产生了 owner/allowed-caller 和 ERC721 subject mismatch 候选。`detect-v5` 将冻结候选作为导航输入，并加入这两类 wrong-principal 的通用条件性判定规则；候选无 GT/报告/案例标签，仍由 Luna 作最终成立或拒绝判断。下一步只重跑 sample-03 detect-v5。

`sample-03-detect-v5-luna1` 命中 H6，但 Luna 仍无声跳过 ERC721 候选，严格结果 1 TP / 1 FN。`detect-v6` 在结构化 schema 中加入 `candidate_reviews`，要求每个候选恰好一次 supported/rejected/unresolved；执行器校验 ID 完整集合、重复项及 supported finding 关联。下一步只重跑 sample-03 detect-v6。

`sample-03-detect-v6-luna1` 已严格命中 TraitForge 两条 GT，并完成 11 个候选的一一裁决。`sample-04-detect-v6-luna1` 对 13 个候选全做了裁决但仍 0/2：模型把展平显示名 JoinFactory 误读为唯一目标，错误排除 Wand 和 PoolRouter。`detect-v7` 明确定义 `target_with_dependency_only_sections` 为除精确依赖段外整个展平源码均属目标，并加入跨交易 CREATE2 抢占与 Router 低级调用继承 allowance 身份的通用规则。下一步只重跑 sample-04 detect-v7。

`sample-04-detect-v7-luna1` 已严格命中 Yield 两条 GT；同类 PoolFactory 与 Ladle 报告保留为 unresolved extra。`sample-02-detect-v7-luna1` 命中 Maia H-1，但漏掉 H-2：原静态 domain rule 只识别同一函数内的 address-keyed mapping，未识别 RootBridgeAgent 携带 `_srcChainId` 却调用 RootPort `fetchVirtualAccount(address)` 的跨合约 identity sink。`candidates-v2` 扩展该规则；`detect-v8` 强制区分 endpoint/source-agent 认证与其后的用户 domain 丢失。下一步只重跑 sample-02 detect-v8。

`sample-02-detect-v8-luna1` 严格命中 H-2，但 H-1 回归：模型声称 payableCall 可消耗账户预存 native 余额，忽略 `msg.value == sum(value)` 的守恒关系，同时没有给出 GT 要求的零值 ERC20/NFT 见证。该轮冻结为 1 TP / 1 FN / 1 confirmed FP。`detect-v9` 加入 value-conservation 规则，并要求 H-1 类 gate gap 使用 `msg.value=0` 的 token/NFT account-context 路径。下一步运行预算内最后一次 sample-02 detect-v9。

`sample-02-detect-v9-luna1` 已在同一输出中严格命中 Maia 两条 GT，并消除 native 误报。开发阶段八条 GT 已分别被检出，但版本不同，尚不足以证明最终 v9 无回归。为完成最终统一版本验证，模型任务预算从 20 明确扩展为 26：复用五组既有 policy-v1，仅为 sample-01/03/04/05 新增 4 次 detect-v9，另留 2 次故障余量。最终完成要求是五组 v9 裁决合计 8 TP / 0 FN / 0 unknown，负控不被错误报告。

最终 v9 统一回归发现真实回归：sample-01、02、03、05 共 6 条 canonical GT 全部命中，但 sample-04 只命中 CREATE2 Join 抢占，PoolRouter allowance 关系被漏掉。模型虽审查了 Router 任意 calldata 候选，却只检查直接声明的公开 Pool 业务函数，未继续检查 Pool 从 ERC20 父合约继承的 `transferFrom`；该轮冻结为 7 TP / 1 FN。`detect-v10` 将任意 calldata 路由的继承方法枚举、selector/目标/owner 三层授权分离设为强制子检查。为验证最终统一版本，预算从 26 扩展为 31：五组各新增一次 detect-v10，保留 2 次故障余量；policy-v1 与 source-derived candidates-v2 均复用且不调用 GT。

五组 detect-v10 统一回归已完成：8 条 canonical GT 全部 strict 命中，0 FN、0 unknown、0 confirmed FP；11 条函数级报告中，TraitForge Airdrop ownership 配置风险与 Yield Ladle 路由风险作为 2 条 unresolved extra 保留。五组负控均成立。Maia H-02 有一条冗余引用的摘录与行范围不完全一致，但其余引用完整支持调用链，保留为质量诊断而不改写历史输出。最终零模型汇总为 `results/aggregates/final-v10-luna1-complete.json`。

