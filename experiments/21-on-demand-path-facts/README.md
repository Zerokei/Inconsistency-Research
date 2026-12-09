# 实验 21：候选路径事实恢复与按需补图

状态：已完成；冻结的 v1 主验收未通过。完整结论见 [REPORT.md](REPORT.md)，研究协议见 [design/protocol.md](design/protocol.md)。

实验 20 负责“优先检查哪些公开入口”，本实验负责下一层：“候选入口进入预算后，能否稳定恢复 caller、地址主体候选、guard、effect、参数绑定和跨函数/跨文件调用帧”。生产侧不读取 GT、报告、分类或预期授权政策；GT 只由独立 evaluator 使用。本实验没有调用模型，没有判断漏洞，也没有测量 Detector precision/recall。

冻结 v1 在 117 案、1,143 个 Top-10 候选上生成了 direct / authorization / boundary 共 3,429 个结构化视图，全部通过 Schema、哈希、引用闭合和信息隔离核验；入口 caller 为 1,143/1,143，开发集双跑 771/771 个视图逐字节一致。

82 案上下文中立验证中，实验 20 的正确候选分别在 Top-1 / Top-5 / Top-10 覆盖 32 / 55 / 71 案。对 Top-10 已覆盖的 71 案，adaptive 视图保留 806/943 项路径事实（85.47%），低于预注册的 90%；跨边界覆盖 594/695（85.47%），达到 85% 门槛。若所有候选一律使用 boundary，覆盖也只有 825/943（87.49%），说明主要问题不是自适应档位，而是候选 capsule 本身不能充当完整的按需事实存储。

adaptive 视图总量为 113,390,591 B，相比输入 candidate lane 的 820,656,908 B 减少 86.18%；验证集每候选字节比中位数为 8.47%。

主要入口：

- `config/validation-freeze-v1.json`：验证前冻结的规则、门槛和哈希；
- `results/full-v1/run-index.json`：117 案、1,143 候选、3,429 视图的索引；
- `evaluation/acceptance-v1.json`：机器可读的最终验收结论；
- `evaluation/context-neutral-validation-v1.json`：82 案主验证逐案矩阵；
- `evaluation/validation-gap-audit-v1.json`：候选排序、档位选择与 boundary 缺口拆分；
- `evaluation/boundary-gap-diagnosis-v1.json`：boundary 缺口的冻结后诊断；
- `tools/verify_saved_results.py`：只读复核入口。

