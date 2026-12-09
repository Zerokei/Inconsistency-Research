# 实验 29 续接说明

## 当前状态

- 六个 `gpt-6-luna / high` 主回合全部有效完成；
- 工具事件 0、语义重试 0、预留重试 0；
- `source_only` 与 `query_augmented` 名义结果均为 2 hit / 1 miss；
- 事后证据校准均为 2 hit / 1 unknown；
- 查询增强的 input tokens 为源码组的 2.08×，候选与 GT hit 增量均为 0；
- Holograph M-01 暴露实验 28 的 caller-context 证据闭包缺口和本实验冻结 oracle 的方向错误；冻结原件均保留，修正另存。

## 有效入口

- [完整报告](REPORT.md)
- [确定性汇总](results/summary-v1.json)
- [逐案人工裁决](evaluation/adjudication-v1.json)
- [事后证据与 oracle 审计](evaluation/postrun-audit-v1.json)
- [冻结运行配置](config/run-v1.json)
- [冻结前运行清单](evaluation/run-freeze-v1.json)
- [只读核验](tools/verify_saved_results.py)

## 下一步

不要直接扩大模型样本。新实验应先实现通用 caller-context authorization closure，至少连接身份追加/编码、身份解析/消费、继承 guard、显式调用路径与合法 fallback sibling；同时把 evidence evaluator 改为检查具体必要关系和源码 span。Holograph M-01 只能作为已暴露 development 回归，不得作为 fresh holdout。

