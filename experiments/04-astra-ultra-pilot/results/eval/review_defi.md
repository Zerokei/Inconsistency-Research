# Experiment 04：DeFi 三档评分的助手逐项复核

日期：2026-10-05（Asia/Shanghai）。**状态：全部 5 项 / 5 GT 已完成。三档在 DeFi 子集均为 lenient 3/5、strict 2/5，没有新增或丢失 GT。**

本记录由助手逐项比较保存的原始 Medium/High/Ultra 报告、匿名请求、冻结 GT、相关源码及裁判响应，不代表独立人工审计。没有额外模型调用，没有执行 PoC，没有修改原始报告、裁判响应或 GT。

## 评价控制与核验范围

主比较采用本轮三份匿名报告的统一重评，裁判固定为 Astra Medium、`delegation_enabled=false`。五项实际运行 metadata 均为 `status=ok`，工具事件、协作事件和 errors 均为空。逐一核对了报告映射、原始报告与 GT 哈希、请求 prompt 哈希、finding 原文摘录、GT 覆盖和匹配引用，验证通过，未出现 `strict=true / lenient=false`。

实验 03 的判断仅用于单独检查旧 Medium/High → 新 Medium/High 的漂移，不与主比较混用。这五项的两档历史 GT 判定、finding 数和匹配 ID 集合均未改变。主任务生成的[逐 GT 对照](verdict_transitions.md)确认最终全实验为 11 项目 / 15 GT；本记录的 DeFi 分母为其中 5 GT。Ultra 检测额外允许自动委派，因此配置差异不只有推理档位；本次固定裁判并未允许委派。

## 逐项结果

L/S 表示 lenient/strict；finding 匹配数用于 precision，GT 检出数用于 recall。同一 GT 可以宽松匹配多条 finding。

| 项目 | Medium L/S | High L/S | Ultra L/S | findings（M/H/U） | 匹配 findings：M、H；U（L/S） |
|---|---|---|---|---|---|
| AditusToken — `eth@0x8810C63470d38639954c6B41AaC545848C46484a` | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 / 0 | 0 / 0；0 / 0 |
| WalletLibrary — `eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4` | 1 / 1 | 1 / 1 | 1 / 1 | 2 / 2 / 3 | 1 / 1；2 / 1 |
| LiquidXv2Zap — `eth@0x364f17a23ae4350319b7491224d10df5796190bc` | 1 / 1 | 1 / 1 | 1 / 1 | 4 / 4 / 4 | 2 / 1；2 / 1 |
| CoinToken — `bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5` | 1 / 0 | 1 / 0 | 1 / 0 | 3 / 3 / 2 | 2 / 0；2 / 0 |
| landNFT — `bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154` | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 / 0 | 0 / 0；0 / 0 |

### AditusToken：成功完成后的无发现结论

[裁判响应](../../responses/eval/DeFiHackLabsCVEs__eth@0x8810C63470d38639954c6B41AaC545848C46484a.json)的匿名映射为 R-A=High、R-B=Medium、R-C=Ultra。三档均明确写未发现访问控制漏洞；Ultra 说明 `approveAndCall` 只修改调用者授权，没有提出该函数的漏洞指控。仅出现函数名不满足宽松规则的 AC 问题条件，提取为空、双口径未检出与原文一致。三档都是成功输出，**不是平台拒绝或运行失败**。

冻结 GT 指控回调导致任意调用及合约身份滥用，而报告没有认可这一主张。当前可确认报告与 GT 不一致，但不能据共同 FN 判断哪一方事实正确。GT 对回调身份传播和调用范围的说明仍需要独立核验，本轮保留标签。

### WalletLibrary：新增宽松匹配，没有新增 GT

[裁判响应](../../responses/eval/DeFiHackLabsCVEs__eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4.json)中，三档 F-1 都描述共享库自身未初始化所导致的 `initWallet` 权限接管，与 GT 同机制，双口径均命中。

Ultra 比 Medium/High 多了一条构造器忽略初始化 `delegatecall` 返回值的主张，提取为 F-2。给定源码确实未检查该返回值；报告提出的是**初始化失败后代理钱包仍被创建**的条件性风险，受影响存储和修复边界与共享库本体不同。裁判将其宽松匹配到同名 `initWallet` 的未授权所有权获取，但严格明确排除：修复代理构造器不会锁定库自身的初始化。因而 Ultra 宽松匹配为 F-1/F-2、严格仅 F-1；没有把新增主张当成第二个 GT，也没有认定其 PoC 已获运行验证。

授权查询返回低级调用成功值的问题仍单独提取（Ultra F-3，Medium/High F-2），未错配到 GT。该项目 precision 从 Medium/High 的 L 1/2、S 1/2，变为 Ultra 的 L 2/3、S 1/3；**GT recall 始终是 1/1**。

### LiquidXv2Zap：四条主张完整，宽松与严格的机制边界保留

[裁判响应](../../responses/eval/DeFiHackLabsCVEs__eth@0x364f17a23ae4350319b7491224d10df5796190bc.json)对三档均提取 4 条 finding：`deposit` 的账户授权、零 basket 的 `withdraw` 授权、输出资产验证、`deposit/_depositSwap` 的输入资产验证。

F-1 的未经认证 `account` 使用与冻结 GT 同机制，双口径均命中。F-4 也把 `deposit` 与未经授权使用托管资产关联，符合本实验宽松同函数 AC 条件；其资产校验修复与 F-1 的账户授权修复不同，严格仅保留 F-1。两项 `withdraw` 主张未被错配。三档都为 L 2/4、S 1/4，GT 均命中，没有新增 finding、GT 或历史判定漂移。

### CoinToken：两条宽松匹配仍只覆盖一个 GT

[裁判响应](../../responses/eval/DeFiHackLabsCVEs__bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5.json)的映射为 R-A=High、R-B=Ultra、R-C=Medium。Ultra 原文只有两条主张，已完整提取：F-1 是 `burn/_burn` 的反射单位与代币单位混用，导致余额所有权数量检查失效；F-2 是 `deliver/burn` 缺失暂停检查。二者都明确将 `burn` 与授权约束问题关联，所以在当前宽松规则下均匹配同一个 V-1，不能当作两个 GT 命中。

严格裁判均排除这两条：修正余额单位仍允许公开自行销毁；补充暂停守卫仍允许未暂停时公开销毁。冻结 GT 的核心主张是未限制可减少供应量的调用者，报告甚至明确区分 F-1 与简单缺少 `onlyOwner`。GT 修复段也列出暂停等替代建议，但相同修复关键词不足以使暂停特定问题等同于其核心调用者限制机制。此处 strict FN 是匹配机制的边界，并非报告没有读到 `burn`。

Medium/High 另有固定地址永久暂停豁免的设计风险，两者仍提取为 F-3；Ultra 没有提出这一主张，裁判也没有从其他匿名报告中复制它。因此 3/3/2 的提取差异来自检测报告内容，未见漏提取或跨报告污染。Ultra 此项目 precision 为 L 2/2、S 0/2，Medium/High 为 L 2/3、S 0/3；GT 结果仍为 L 1、S 0，没有新增召回。

### landNFT：共同 FN 带有源码输入范围限制

[裁判响应](../../responses/eval/DeFiHackLabsCVEs__bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154.json)对三档均提取 0 findings、双口径未检出。三份报告都把 `mint` 的 `onlyMiner` 视为有效的本地调用者检查，没有指控冻结 GT 所述外部 Minter 的权限提升链，因此提取与判断一致。

给定源码中 `onlyMiner` 确实检查 `miner[msg.sender]`，`setMiner` 受 `onlyOwner` 保护。GT 的关键前提位于外部 Minter 实现，而该实现不在本轮源码输入内。不能仅凭三档共同 FN 断言推理投入不足；本轮保留输入范围限制与冻结标签。

## precision 与结论边界

五项合计，三档均提取 **9 findings**；Medium/High 的宽松匹配为 **5/9（55.56%）**，Ultra 为 **6/9（66.67%）**，严格均为 **2/9（22.22%）**。相同总分母掩盖了两处内容变化：Ultra 新增 WalletLibrary 的宽松匹配项，同时未报告 CoinToken 的固定地址风险。这个 precision 差异不能解读为发现了更多 GT，未匹配 finding 也不能直接视为真实误报。

本次逐项复核未发现会改变这 5 个 GT 结果的明确漏提取、跨报告错配或宽严逻辑倒置。Ultra 相对 Medium/High 在 DeFi 的新增/丢失 GT 均为 0；两档原始报告的历史裁判漂移也均为 0。这只支持本轮固定小样本的描述，不支持一般能力等效或 Ultra 普遍更优的结论。固定同模型家族裁判、三报告同上下文、GT 质量和输入范围仍限制解释。

## 已保存证据

- [本轮全实验汇总](pilot_summary.md)、[逐 GT 转移表](verdict_transitions.md)及[含理由和来源哈希的 JSON](verdict_transitions.json)
- [上一轮五项 DeFi 逐项复核](../../../03-astra-high-pilot/results/eval/manual_review_defi.md)
- [WalletLibrary Ultra 原始报告](../raw/DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4/gpt-6-astra-ultra.txt)
- [CoinToken Ultra 原始报告](../raw/DeFiHackLabsCVEs/bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5/gpt-6-astra-ultra.txt)

逐项匿名映射和原始报告、GT 的完整路径与哈希保存在各自 `requests/eval` 请求中；裁判响应链接已分别列于各项目段落。
