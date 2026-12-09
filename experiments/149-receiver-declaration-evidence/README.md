# 实验 149 · 把接收端的声明约定交给 Taint

实验 148 的任务包含函数体，但其源码范围通常从 `function` 关键字开始。Gondi 实现上的 `@inheritdoc` 及其接口的清算角色说明、Vader 兑换函数前关于允许直接调用的注释都没有进入原任务。这些材料可在受审版本的生产源码中取得。[Gondi 接口](../../datasets/test_cases/gondi-h3/buggy/LiquidationDistributor.sol#L1562) · [Vader 兑换声明](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L667)

## 检测与复核

从源码使用本版 [build(projectId, sources, options)](build.cjs) 构建任务。它先调用实验 134 的默认 apply 流程，然后给每份送 Taint 的任务补上紧邻接收函数和所属合约的声明注释。显式 `@inheritdoc` 只在对应继承关系、同名方法和参数类型可匹配且声明唯一时沿接口取证。保留原始偏移量，中性化文件名，计入现有证据数及字符预算。再将返回的 `packets` 交给[实验 148 的单包 Taint 入口](../148-receiver-origin-authority/README.md#运行入口)。注释用于说明协议意图，裁决仍须核对实现和生产调用点。

与实验 148 的完整 32 项逐项配对。24 项请求正文改变，另 8 项完全相同，复用对应回执。提示词、来源枚举、模型、推理强度及首轮逐项输出上限均一致。首轮 10k 的任务若出现输出截断，按预登记规则仅将该项补至 20k。GT、历史裁决、修复版及原审资料只在评分时使用。[预登记清单](manifest.json) · [比较基线](../148-receiver-origin-authority/completion/results.json)

## 验证结果

| 版本（同一组 10 个家族 GT） | 有效答复 | TP | FP | Other_TP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| 142 按新边界重评 | 32/32 | 9 | 7 | 3 | 1 | 56.25% | 90% |
| 148 来源裁决，补全后 | 32/32 | 8 | 7 | 4 | 2 | 53.33% | 80% |
| 149 补入声明，相同逐项预算 | 31/32 | 9 | 3 | 3 | 1 | 75.00% | 90% |
| 149 仅补全 1 项截断 | 32/32 | 9 | 3 | 3 | 1 | 75.00% | 90% |

最终 14 个入口有确认效果，8 个证据不足，10 个排除。补全的 Spartan Router 未增加确认项。模型在 Gondi H-03 引用接口注释，确认清算通知须有清算人来源；来源类型给出获准集合，未识别到修复版的单一可配置地址。Decent M-03 正确选出适配器集合。Yield M-07 的部署与新 Join 所有权均为证据不足，没有报家族阳性。Decent M-02 是唯一 FN，判词确认调用者自筹跨链费用的公开用途，未单独确认已启用协议费的义务。[最终逐项结果](results.json) · [逐效果评审](adjudications.json) · [同预算结果](paired-results.json)

旧版 7 个 FP 中，Spartan 剩余入金、Loopring 的收款权和币种、Vader 剩余 Synth 归属、利息同步排他性及成熟度后写入 6 项未再确认为漏洞。此前已补录的 Vader 输出资产问题也只得到待证，在本轮未产生 Other_TP。最终的 3 个家族外 GT 命中分别是 NOVO 代扣额度、Vader 零入金设置 Anchor 资格（原审 H-10 的相应环节），以及另一条赎回路径的余额归属 M-17。

| 保留或新增的 FP | 复核依据 |
|---|---|
| Vader `Pools.addLiquidity` 剩余入金归属，旧报 | 份额和总账按同一余额差额增加，正常 Router 也走相同算法。项目材料未建立一笔仍受第三方权益保护的差额。 |
| Vader `Pools.sync` 基础币入账须由 Router 提交，相对 142 新增 | 入口注释允许先转入再直接同步；Router 的生产调用不能证明对该效果享有独占权。原审 H-12 对应非基础币的错配。 |
| PoolTogether `TwabController.sponsor`，相对 142 新增 | 注释写明应由 Vault 调用，而账本把直接调用者作为 vault 地址键。模型确认了注释与公开入口的差别，也承认没有证据表明其他调用者能修改真实 Vault 的状态或权益。[同版证据与原人工裁决](../127-receiver-manual-audit/CASES.md#L96) |

这是 GT 已知的开发集单次配对回放，4 个目标来自同一个 GFA 实现。本轮结果支持采用 149 的声明补全和 148 的来源裁决；尚未测量跨项目泛化。提交时的清单与运行器保存在 [submission](submission/)；离线评分随后修正了同名 Python 模块的导入路径，所有请求摘要及实际回执保持可核验。

从仓库根目录进行只读复核。构建校验逐个从登记源码重新执行产生这 32 份任务的项目，并与归档任务逐字段比较。

```sh
UV_CACHE_DIR=/private/tmp/uv-cache node experiments/149-receiver-declaration-evidence/verify-build.cjs
node --test experiments/149-receiver-declaration-evidence/build.test.cjs
uv run --offline python experiments/149-receiver-declaration-evidence/replay.py verify --complete
uv run --offline python experiments/149-receiver-declaration-evidence/replay.py score --complete | diff - experiments/149-receiver-declaration-evidence/results.json
```
