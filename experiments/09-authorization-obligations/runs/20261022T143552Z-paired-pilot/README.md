# 六小时 buggy/fix 配对试点

开始于 2026-10-22 14:35:52 UTC，截止于 20:35:52 UTC。目标原文保存在
`protocol/goal-objective.md`。本次试点尚未完成，当前产物不代表检测效果。

当前已完成数据库清点与运行环境验证；真实配对由 acquisition/ 中三个独立取证分区收集。
数据范围来自用户漏洞数据库，目标覆盖 40 个独立项目，实际规模必须以真实修复资格及
可完成的计算和裁决工作量为依据。所有数据库状态只读，不回写。

## 文件

- `reference/database-inventory.json`：153 条原始案例、项目族初步归并、来源与修复线索。
- `reference/protected-files.start.json`：2,690 个原始数据库和源码文件的开始哈希。
- `reference/classification.snapshot.json`：本轮开始时用户分类的原样快照。
- `protocol/run-plan.json`：结果开放前登记的范围、运行配置和比较口径。
- `prompts/`：两组共用的审查指令，以及实验组附加的 B1–B7 义务。
- `tools/build_input.py`：完整生产代码及导入依赖的中性输入构造；不使用漏洞行或补丁选片段。
- `tools/detect.py`：每次独立上下文、无工具的结构化检测；保留请求、事件、用量和失败。
- `results/raw/runtime-probe-001/`：合成自有计数器上的运行验证，不是正式检测样本。
- `results/builder-check.json`：输入构造的定向检查，使用单独合成夹具。

当前流程沿用实验 05 的隔离设置；CLI 的 JSONL、结构化输出和独立配置选项也对照了
[OpenAI 官方非交互运行文档](https://learn.chatgpt.com/docs/non-interactive-mode)。
本轮使用现有 ChatGPT 登录，不复制或保存凭据；不声明不可观察的每次调用美元价格。
