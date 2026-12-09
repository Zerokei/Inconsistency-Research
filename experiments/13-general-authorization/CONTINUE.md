# 实验 13 接续

状态：正在实现并运行新的通用授权事实策略。实验 12 的 v10 已冻结，本实验不得覆盖其 prompt、请求、响应、裁决、结果或哈希。

当前开发回归目标是 Quick-5 五组中的 8 条 canonical GT。静态层不得读取 GT 或输出答案式漏洞候选；每轮模型输入只允许包含登记 buggy 源码、中性范围、通用事实和前序阶段输出。

`luna1` 的首次 CLI 启动在模型请求前因受限环境无法连接本机 app-server 而失败：事件流、输出和 usage 均为空，原始失败记录保留。`luna2` 的 policy 推理成功返回，但旧 schema 没有硬隔离顶层 effect ID 与 parser effect ID，因而在离线覆盖校验中失败。`luna3` 将 ID 绑定为枚举后，模型仍在定长数组中重复合法 ID、遗漏其他 ID，故也按失败保留。后续固定 coverage/review/operation 集合和 validation 的十项证明义务在模型输出层均改为以稳定 ID 为必填 key 的对象，解析后再确定性恢复为 canonical 数组；quote 逐字且可唯一定位时才规范化引用行号。所有历史启动均计入 CLI 总预算，原始响应和 usage 不覆盖。

`sample-02-policy-v1-luna6` 在 turn/start 前被服务端字符硬限制拒绝，已通过严格证据链解析为零模型用量；`sample-02-policy-v1-luna7` 则已出现 `turn.started`，900 秒后超时且没有 `turn.completed`，实际 token 无法恢复，必须继续按一项未知用量统计。为避免再次把 144 个 operation 全部展开，policy 使用 v3 / relational-policy-coverage-v3：所有 operation 和 effect 仍逐项短覆盖，只对可由证据支持的授权关系进行稀疏表达；hypothesis 仍独立读取完整源码与通用事实，检测面不随 policy 详情稀疏化而删除。Facts projection v4 保留稳定 ID 原文，修复了前一轮模型将 ID 映射错位的问题。当前验证提示词升级为 validation-v5：以通用方式检查关系所涉实体是否已建立、缺失/未解析状态能否与有效关系混淆，并要求按证据评估可达性；不针对特定语言结构或取值规定漏洞结论。validation-v4 的提示词、请求和结果保持为历史版本，不作为 v5 结果。

预算：经用户再次确认，`gpt-6-luna / high` 最多 22 个 CLI 任务，显式 872,000 tokens 上下文、950,000 字符和 2,800,000 UTF-8 bytes 输入软停线、单并发、零自动重试；完整当前版本回归需每组 policy、hypothesis、validation 各一次，共 15 次。`luna7` 只通过 manifest 中绑定请求哈希、seal 哈希和五项原始文件哈希的精确一次性 waiver 解除后续停机，原始 `global_stop=true` 和空 usage 不改写，也不计作零用量。任何新的用量缺失、认证失败或全局资源问题仍立即停止并保留全部记录。
