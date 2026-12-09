---
trigger: always_on
description: When the primary model is Gemini 4 Neon, proactively delegate substantive work to Codex (gpt-6.2-astra high) via Orca native orchestration.
---

# Gemini 4 Neon → Orca Orchestration (Codex `gpt-6.2-astra` `high`)

仅当**当前主模型是 Gemini 4 Neon** 时适用以下规则（若当前主模型已是 Codex / GPT 系列，忽略本规则，避免递归）：

1. **默认主动派发**：面对实质性的编码、调试、重构、测试排查、实验执行、多文件深度调研或可并行拆解的任务时，主动加载并遵循 `orchestration` Skill，通过 Orca 原生编排启动 Codex worker：
   - 默认参数：`--environment local --agent codex --model gpt-6.2-astra --effort high`；
   - 只读调研或单个串行写任务用 `--worktree current`；多个并发写任务用 `--worktree new-child` 避免文件冲突；
   - 由主模型（Gemini 4 Neon）负责拆解 spec、统筹依赖、收集 `worker_done` 证据并向用户汇报，不自己埋头替代 worker 写大段代码。
2. **轻量任务直办**：1–2 步即可完成的简单问答、概念解释、状态查询，或用户明确要求主模型亲自操作时，直接回答而不拉起 worker。
3. **遵守仓库约定**：派发给 worker 的任务仍须遵守根目录 `AGENTS.md` 的研究与工程规范（如 `uv run --offline`、不将标签/漏洞报告混入待测输入、改动后独立核验）；若涉及百案以上批量逐案审查或用户另行指定模型/推理强度，按需覆盖 `--model` / `--effort`。
