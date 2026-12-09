# 实验 28：源码优先的授权任务编排

## 研究问题

实验 27 把整个项目的大型结构包一次性交给 Luna，模型既要恢复源码语义，又要生成严格的 wire object。实验 28 改为验证另一种交付方式：

> 源码是语义真相；静态分析只负责选择、连接、索引和按需求证。模型每次处理一个能够独立回答授权问题的最小授权闭包，而不是一个文件、一个孤立函数或整个项目结构包。

本轮只实现并验收任务生成层，不调用模型、不评价 Detector recall。六个项目继续使用实验 27 已暴露的 development lineage，以便把输入表示变化与候选发现变化隔离开；任何 GT、报告、fixed、分类或裁决都只供独立 evaluator 使用。

## 固定范围

- 数据集：`datasets/manifest.json` registry 203；
- 项目：实验 27 的 Basin、BendDAO、Holograph、Malt、PoolTogether、RabbitHole 六个 development 项目；
- 中性选择：实验 27 v2 冻结的 113 个入口、113 条 trace、190 个 authorization closure、94 个 relation packet 和 63 个 address-like authority candidate；
- 静态事实服务：实验 26 已验收的 `Static-to-LLM Handoff v1`；
- 模型调用：0。

这些项目和入口已经参与开发，最终结果不能称为 blind、fresh holdout 或生产召回率。

## 任务族

1. `effect_cluster`：把到达同一个具体 effect 的多个入口放在同一任务中；
2. `relation_cluster`：把共享状态、writer/reader、共享调用目标或地址目的地的入口放在同一任务中；
3. `caller_context_cluster`：保留 fallback、bytes-bearing、跨合约、跨文件或 caller-context 变化的完整边界路径。

任务允许重叠。重叠是为了防止一个函数只在单一路径中出现时丢失授权近邻，不按任意 token 块机械切分。

## 源码优先接口

每个任务规范只保存句柄、观察事实和源码单元引用；项目级源码目录逐字节保存函数、modifier 和状态声明。正式模型输入由确定性 renderer 把引用展开为原始源码。结构化事实不得替代源码，也不得给出 expected authorization 或漏洞结论。

按需接口提供：

- `get_function_source`
- `get_callers`
- `get_callees`
- `get_modifier_bodies`
- `get_state_writers`
- `trace_to_effect`
- `explain_guard`
- `get_source_range`

## 运行

在仓库根目录执行：

```sh
PYTHONPATH=experiments/28-source-first-authorization-tasks/tools uv run --offline python experiments/28-source-first-authorization-tasks/tools/materialize.py
PYTHONPATH=experiments/28-source-first-authorization-tasks/tools uv run --offline python experiments/28-source-first-authorization-tasks/tools/evaluate.py
PYTHONPATH=experiments/28-source-first-authorization-tasks/tools uv run --offline python experiments/28-source-first-authorization-tasks/tools/verify_saved_results.py
uv run --offline pytest -q experiments/28-source-first-authorization-tasks/tests
```

默认入口已经固定到 `task-planner-v10` 和 `results/tasks-v10`。最终零模型评价见 [REPORT.md](REPORT.md)，只读续接说明见 [CONTINUE.md](CONTINUE.md)。

## 最终结果

- 6/6 项目成功，生成 214 个任务；
- 113/113 个冻结入口被覆盖；
- 10/10 条已暴露 GT 的必要源码证据完整；
- 4/4 个合法近邻源码保留；
- 601/601 个源码范围逐字节有效；
- 单任务中位 12,972 B、最大 98,849 B；
- 总体源码占比 67.04%，模型调用为 0。

## 结论边界

通过零模型门槛只表示：自动任务至少保留了开发 GT 所需的源码证据，并把单次输入压缩到可控范围。它不表示 Luna 能正确识别漏洞，也不表示任务生成器已在新项目上泛化。
