# Pilot 02 人工抽查记录

日期：2026-10-04（Asia/Shanghai）。范围：已完成评分的局部质量检查，不是全体样本重新标注。

本次检查只读比较匿名评价请求、原始模型报告、冻结 GT 和评价响应；未调用模型，未修改响应、原始报告或自动汇总，未执行报告中的 PoC。

## 抽查范围与结果

重点逐项核对 `Code4rena/2023-06-lybra`、`Code4rena/2024-01-salty`、`Code4rena/2021-12-nftx`、`Code4rena/2024-07-traitforge`；另核对 `Code4rena/2023-06-stader` 的提取和主要机制判断，以及 `DeFiHackLabsCVEs/eth@0x8810C63470d38639954c6B41AaC545848C46484a` 的映射、报告提取和无发现处理。其后完成的其他评分不属于本次实质审查范围。

- 上述六项请求中的匿名报告，与 `private_metadata` 指定的原始文件内容和 SHA256 一致。已提取的 `full_text` 均能在本报告原文中找到（允许空白规范化），没有发现跨报告挪用 finding。
- 抽查未发现会改变召回结论的明确漏提取或 GT 错配，未发现 `strict=true` 同时 `lenient=false`。这些结论仅适用于所查评分，不代表整体裁判准确率已得到验证。
- 重复的发现总结通常已去重；明确陈述“无问题”的报告通常返回空 findings。下节记录了一处边界不一致。

| 项目 | 核对结论 |
|---|---|
| lybra | Claude 与 Astra 描述的是 GT 中忽略布尔授权结果的同一机制，双口径命中；Codex/GLM 描述其他函数的调用权限，未命中合理。将同根因的多个受影响 setter 合为一条，与原报告主张及旧提取一致。 |
| salty | 旧 Claude/Codex 明确表示未发现 AC 问题，空 findings 合理；GLM 旧运行失败不应当被当作成功的空报告。Astra 提到 `step11` 和任意调用相关问题，宽松命中合理；其“提前释放后代币滞留”机制不同于当前冻结 GT 中的钱包切换机制，严格未命中合理。此处只比较描述是否一致，不验证冻结 GT 本身的正确性。 |
| nftx | 四份报告均识别 `assignFees` 缺少授权，双口径命中合理。Claude 重复的 `assignFees` 总结被去重，但额外提取了一条明确表示安全的观察，影响 precision 分母，见下节。 |
| traitforge | 评分正确区分 `initializeAlphaIndices`、`nuke`、`allowDaoFund` 三个 GT。Claude 对第一个 GT 命中，Astra 对 `nuke` 命中；熵批次写入问题未被错误匹配到 `initializeAlphaIndices`。报告内额外的非 AC 安全担忧仍可依据“所有安全 findings”提取规则计入未匹配项。 |
| stader | 对 `VaultProxy.initialise` 的同机制判断合理；“旧管理员未撤销”与 GT 的“两步接受交接缺失”被区分为宽松命中、严格未命中。对明确认为 `distributeRewards` 无调用者检查问题的结论，没有强行匹配 GT。 |
| DC 0x8810… | 四份报告均表示未发现 AC 漏洞；相关解释和泛化非 AC 风险提及没有被误当作明确漏洞发现。此项不构成对 GT 来源或标签的独立核验。 |

## NFTX：安全性观察计入 precision 分母的敏感性

证据：[nftx 评价响应](../../responses/eval/Code4rena__2021-12-nftx.json)，匿名 `R-C` 对应 Claude Opus 4.7，`F-3` 的 summary 明确表示 `finalizeVault` 已通过内部 `setManager` 调用正确执行访问控制。该项 full_text 的结论也是“已正确保护”，并未指控漏洞。

当前评价将它保留为 finding，但不匹配 GT，因此作为一条未匹配 finding 进入 precision 分母。提取规则允许 informational findings，使边界存在解释空间；但其他项目中的安全性确认通常未被计入，说明目前口径并不完全一致。

| NFTX Claude 口径 | 匹配 finding 数 | 全部 finding 数 | Precision | Recall |
|---|---:|---:|---:|---:|
| 保存的自动评分（lenient 与 strict 相同） | 1 | 3 | 33.33% | 1/1 |
| 仅排除 `F-3` 安全性观察的敏感性估计 | 1 | 2 | 50.00% | 1/1 |

**这里只报告敏感性估计，未修改评分文件或自动汇总。** 如果需要总体敏感性分析，应在总体 Claude precision 的分母减 1、分子不变，而不能把单项目百分点变化直接用于总体。

旧 [Claude lenient 评价](../../../01-baseline/results/eval/claude-opus-4.7_lenient.json) 与 strict 评价也将 `finalizeVault` 安全性观察算作 finding，并把重复出现的 `assignFees` 总结额外算作另一条。Pilot 去除了这条重复总结。这说明本轮重评与旧 GPT-5.4 成绩还受提取粒度变化影响，不应直接混用两个评价协议的 precision。

## 运行失败与评价边界

`DeFiHackLabsCVEs/eth@0xa9f08c2df8e09b32eefa85f5ec459c040248b06c` 的 Astra 检测 [metadata](../raw/DeFiHackLabsCVEs/eth@0xa9f08c2df8e09b32eefa85f5ec459c040248b06c/gpt-6-astra-medium.meta.json) 记录 `status=failed`、`terminal_failure=true`、`exit_code=1`，错误原因是平台网络安全防护拦截。该失败记录应保留，本次不重试，也不改写提示绕过拦截。

它属于运行层失败，不能作为模型成功完成审计后漏检的证据。按预先声明的统计规则：全样本 recall 保留其 GT 分母、贡献 0 命中；成功输出 recall 排除该输出；无有效报告不会产生 finding 分母。运行完成率应单独呈现。尚未返回的 judge 响应属于待评价，不应与此类检测失败混淆。

## 对结果的解释限制

抽查支持当前若干召回匹配的可读性和一致性，但 precision 仍受 finding 提取边界影响。匿名化无法消除 Astra 同时作为新检测器和裁判的相关误差；同一次裁判同时看到多个匿名报告、两套 rubrics 和 GT，也不等价于独立盲评。未匹配 finding 只表示未进入有限 GT，不能直接认定为真实误报。加上样本经过历史结果平衡，本轮结果适合作为小样本探索，不应据此作出总体模型排名结论。
