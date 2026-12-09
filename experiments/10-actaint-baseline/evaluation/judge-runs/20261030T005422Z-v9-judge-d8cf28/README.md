# ERCDDAToken 单 case：Judge v9 实跑

2026-10-30 按用户“执行 Judge，最多 5 次”的独立预算，使用 `gpt-6-astra`、High、Codex 订阅通道评估既有 ACTaint + Luna 检测报告。Codex CLI 为 0.165.0，实际运行 4 个任务、4 个成功完成，无自动重试、无工具调用；每任务上限 300 秒。未重新运行 detector。

检测案例：`dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report`（ERCDDAToken）。检测运行：[20261029T085326Z-detect-807382](../../../runs/20261029T085326Z-detect-807382/README.md)。当前 GT 有一条 agent `source_checked` 参考 V-1；输入和源码 SHA-256 已对照冻结检测源码核验。

| 判定项 | 结果 |
| --- | --- |
| strict | matched：报告说明公开 `owned()` 缺少访问控制，直接把 msg.sender 赋给 owner，与 GT 的授权失效和调用路径一致。 |
| lenient | matched：同一 `owned()` 函数及访问控制漏洞。 |
| 报告归一化 | 1 个独立主张 F-1。 |
| 归属 | F-1 → 已知参考 V-1，未产生额外根因。 |
| TP / FN / FP | 1 / 0 / 0。 |
| 待人工处理 | 无未匹配主张、无 strict/lenient 分歧、无重复计数冲突。 |
| 本单例 precision / known recall | 均为 1.0；状态 complete。 |

`owned()` 在 constructor 已设置 owner 后仍可由任意调用者重复执行，这与仅在部署后未初始化窗口发生的接管不同。两种匹配均识别了这一根因。GT 的 constructor 位置签名缺少两个 string 参数，但对应源码 quote 完整；这是非阻塞定位标签笔误，本次没有在观察判定后修改冻结参考。

原始结果见 [result.json](result.json)，调用及用量见 [execution.json](execution.json) 和 `calls/`。实际使用 input 24,201 tokens、output 508 tokens，共 24,709 tokens；内部 HTTP 尝试次数及底层模型快照不可独立观察，模型与 reasoning effort 按请求记录。此结果属于自动 Judge 对本份报告的判定，没有生成或导出人工校准标签，也不推算总体检测效果。

冻结输入完整保存在 `input/`，来源为 [新 prepared 包](../../judge-inputs/20261030T005247Z-v9-prepared-6a9ce4/prepared.json)。portable verify 在仓库外通过；历史 prepared 包、报告和 GT 保持原样。模型各阶段仍遵循 v9 的事实白名单：normalize 只看报告，align 只取得前序匹配 ID/报告引文，未调用额外漏洞初筛，因为本次没有未匹配根因。

本次还对当前 120 条 GT 做了 synthetic reader/source-binding/snapshot 检查，全部 ready；其中两案包含 reconstructed 源码。该检查不等于 120 个合约完成检测或编译。记录在 [reference-audit.json](../../../results/integration/20261030-judge-pilot-readiness/reference-audit.json)。
