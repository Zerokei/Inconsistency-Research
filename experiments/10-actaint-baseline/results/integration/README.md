# 单 case 集成检查

当前定向检查共 10 项通过：

| 有效日志 | 检查范围 |
| --- | --- |
| `input-tests-v2.stderr.txt` | 4 项：协议源码选择、excluded 拒绝、公开复现入口拒绝、URL 密钥拒绝 |
| `transport-tests-v2.stderr.txt` | 3 项：原 API 两阶段 payload、请求上限、截断响应失败保留 |
| `codex-transport-tests-v2.stderr.txt` | 3 项：CLI 内容映射和已知启动提示、文件桥接 usage、真实工具事件拒绝 |

这些测试的模型输出全部为本地合成响应，不消耗额度。先前同名无 `v2` 的结果保留，`verification.json` 是接入 CLI 前的零调用检查快照。`codex-config-validation.txt` 是未成功执行配置验证时留下的空 stdout，不作为验证通过的证据。

实际模型试跑为 `runs/20261029T085326Z-detect-807382`，此前失败尝试 `runs/20261029T085130Z-detect-bcf649` 保留。检测结果、人工匹配和当前核验见各运行说明及 `verification-subscription-pilot.json`。真实试跑使用 3 个 CLI 任务；内部 HTTP 尝试数不可观测，不与合成测试的请求数混算。

新增 LLM Judge 的 20 项离线检查通过，日志为 `llm-judge-v2-tests.stderr.txt`。覆盖已知根因匹配与重复计数、未匹配项的严重危害初筛、GT 与初筛输入隔离、原文与源码引用校验、判断失败及预算限制、真实冻结输入准备、合成 CLI 回答的完整结果/复核队列链路、人工复核另存版本。其模型回答全部为测试合成内容，没有真实 judge 推理；当前真实检测仍使用原人工裁决。Judge 代码、提示词、输入及检查哈希见 `llm-judge-v2-verification.json`。

当前为 v3：匹配决定改为 matched/not_matched 二选一；支持同一核心授权缺陷的简短描述，不要求完整影响链。20 项检查仍通过，日志另存 `llm-judge-v3-tests.stderr.txt`，核验记录为 `llm-judge-v3-verification.json`。原有“不确定匹配会暂缓筛查”用例替换为“第三种匹配决定被拒绝并保留为格式错误”；模型调用失败仍不算普通 FN。v2 协议、提示词、代码输入快照及日志保持冻结，没有新增真实模型调用。

最新为 v4：完整复用旧 STRICT_JUDGE_PROMPT 原文，末尾追加 JSON 接口适配；恢复完整报告 + finding + GT 输入。23 项检查通过，日志为 `llm-judge-v4-tests.stderr.txt`，来源与原文一致性、完整报告证据及历史快照核验见 `llm-judge-v4-verification.json`。已准备 v4 离线输入，尚未调用真实 Judge；旧版本输入、提示词和日志不覆盖。

当前最新为 v5：strict 主指标 + lenient 辅助指标，分别完整复用旧原文、独立新会话。40 项检查通过，最终日志 `llm-judge-v5-tests-final.stderr.txt`、核验记录 `llm-judge-v5-verification.json`；首轮 v5 日志另存保留。新增双向分歧及不同 finding 集合队列、源码人工匹配复核、原始/有效分数并存、重分类防重复计数、人工确认示例导出与冻结，以及导出拒绝覆盖检查。人工改变原先一致结论后的有效分歧同样保留，并标注来源。最新 v5 输入包已生成，早期包保留；默认示例库为空，未启动真实模型裁决。旧输入、提示词、协议、结果和哈希保持冻结。
