# Experiment 03：DeFi 五项评分的助手逐项复核

日期：2026-10-05（Asia/Shanghai）。本记录由助手对已保存材料逐项复核，不代表独立人工审计。没有新模型调用，没有执行 PoC，也没有修改原始报告、裁判响应或冻结 GT。

## 范围与核验方法

覆盖本轮全部 5 个 DeFiHackLabsCVEs 项目、5 个 GT：逐一对照原始 Medium/High 报告、匿名请求映射、冻结 GT、两套评分理由及旧 Medium 评分。`compare_verdicts.py` 先通过评价适配器验证请求、响应、GT 和原始报告，再以验证后的 `response_sources` 生成逐 GT 对照；最终确认全实验为 **11 项目 / 15 GT**，并与主汇总的命中数和分母一致。

本轮 DeFi 的 Medium 和 High 均有成功的检测报告。AditusToken 与 landNFT 是模型明确报告“未发现”的成功输出，不是平台拒绝或运行失败。此前因平台防护失败的 `eth@0xa9f08c2df8e09b32eefa85f5ec459c040248b06c` 不在本轮 11 项固定样本内，未进行重试。

## 逐项结果

表中 L/S 为 lenient/strict；finding 数及匹配数均来自本轮统一重评。

| 项目 | Medium L/S | High L/S | 每份报告 findings | 匹配 findings（L/S） | 复核结论 |
|---|---|---|---:|---|---|
| AditusToken — `eth@0x8810C63470d38639954c6B41AaC545848C46484a` | 0 / 0 | 0 / 0 | 0 | 0 / 0 | 两份报告都明确否定已建立的权限绕过，不能仅因提到 `approveAndCall` 就算宽松命中。无发现的提取与未检出判定一致。 |
| WalletLibrary — `eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4` | 1 / 1 | 1 / 1 | 2 | 1 / 1 | 两档 F-1 均描述共享库未初始化导致的权限接管，与 GT 同函数、同机制。关于历史自毁语义的限定没有改变该命中。代理授权查询返回值是另一 finding，不应匹配本 GT。 |
| LiquidXv2Zap — `eth@0x364f17a23ae4350319b7491224d10df5796190bc` | 1 / 1 | 1 / 1 | 4 | 2 / 1 | 两档 F-1 都匹配 `deposit` 未认证 `account` 的 GT。F-4 也明确把 `deposit` 与未经授权使用托管资产关联，按宽松规则可一并匹配；其输入资产校验机制不同，严格评分正确仅保留 F-1。两项 `withdraw` 主张未被错配到 `deposit`。 |
| CoinToken — `bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5` | 1 / 0 | 1 / 0 | 3 | 2 / 0 | 两档均报告销毁时的所有权数量校验、暂停检查缺失、固定地址权限三项。F-1/F-2 都提到 `burn` 的授权问题，宽松匹配合理；两者修复均不等同于 GT 要求的 owner-only 供应量变更，因此严格不匹配合理。High 的额外解释与 PoC 展示没有形成新增 GT 命中。 |
| landNFT — `bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154` | 0 / 0 | 0 / 0 | 0 | 0 / 0 | 两档均把 `mint` 视为由 `onlyMiner` 保护，没有报告 GT 所述外部 Minter 的权限提升链，因此双口径未检出与报告内容一致。 |

五项合计，两档都为 **lenient 3/5、strict 2/5**。两档各提取 **9 findings**，其中宽松匹配 **5/9**、严格匹配 **2/9**；没有漏掉 CoinToken 末尾以“额外设计风险”呈现的固定地址权限 finding。未匹配仅表示不属于当前有限 GT，不能直接等同于真实误报。

## 分歧与边界

- **本轮评分层面：** 没有发现会改变这 5 个 GT 命中结果的明确漏提取、跨报告错配或 `strict=true / lenient=false`。两档的新增/丢失 GT 均为 0；旧 Medium → 新 Medium 的逐 GT 判断翻转也均为 0。报告文字相似或分数相同，不代表其全部安全主张都已获独立验证。
- **AditusToken 的 GT 与模型判断存在实质分歧：** GT 指控回调导致任意调用和身份滥用；两档报告认为给定代码没有建立授权绕过。这里可以确认“报告未识别冻结 GT”，但不能凭该统计进一步认定 GT 或模型哪一方事实正确。GT 对回调调用者身份与调用范围的说明需要独立核验，当前复核不改标签。
- **landNFT 存在输入范围问题：** GT 的关键前提是已授权的外部 Minter 合约自身有漏洞；本轮提供的是 landNFT 及其扁平化代码，没有该外部 Minter 的具体实现。两档选择认可本地 `onlyMiner` 检查，因而不能把该共同 FN 简单归因于推理投入不足。
- **CoinToken 是机制不一致，不是漏读函数：** 两档都讨论 `burn`，但指出的是余额单位/所有权约束和暂停权限问题，并明确区分公开自行销毁与缺 `onlyOwner`。严格 FN 正是在保留这种差别，不能为了提高严格命中而将同函数的不同机制合并。
- **精确率依赖提取与匹配口径：** LiquidX 的同一 GT 在宽松口径匹配两条 finding，CoinToken 也匹配两条；precision 分子是匹配的 finding 数，recall 分子是检测到的 GT 数，两者不应混用。

## 已保存证据

- [全实验逐 GT 转移表](verdict_transitions.md) / [JSON（含评分理由、局部 finding IDs、来源路径及哈希）](verdict_transitions.json)
- [AditusToken 裁判响应](../../responses/eval/DeFiHackLabsCVEs__eth@0x8810C63470d38639954c6B41AaC545848C46484a.json)
- [WalletLibrary 裁判响应](../../responses/eval/DeFiHackLabsCVEs__eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4.json)
- [LiquidXv2Zap 裁判响应](../../responses/eval/DeFiHackLabsCVEs__eth@0x364f17a23ae4350319b7491224d10df5796190bc.json)
- [CoinToken 裁判响应](../../responses/eval/DeFiHackLabsCVEs__bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5.json)
- [landNFT 裁判响应](../../responses/eval/DeFiHackLabsCVEs__bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154.json)

以上对照支持“本轮这 5 个 DeFi GT 的两档结果一致”，不支持推断 High 与 Medium 在一般任务上等效，也不构成独立裁判或攻击有效性验证。
