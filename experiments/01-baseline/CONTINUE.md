# 实验 01 接续

状态：已完成。130 个审计（53 Code4rena、77 DeFiHackLabsCVEs），三个检测模型，分别按 lenient / strict 评分。配置与结论见 [manifest](manifest.json) 和 [README](README.md)。

先从仓库根目录运行 `uv run --locked python -m src.checkpoint`。它会验证后续 pilot 引用的 Baseline 证据，完整 Baseline 的统计以 `results/eval/summary.md` 为准。人工分析在 `docs/failure-analysis/`。

查看结果及开展分析不需要模型登录。原 Baseline 检测使用 OpenRouter，judge 使用配置的 OpenAI-compatible API；运行前在环境中配置所需凭据。新增检测优先使用新实验输出目录；恢复部分失败时使用 `--skip-if-ok` 保留成功输出，具体命令见 README。

本次迁移没有重新检测、重新评分或改写 Baseline 结果。下一步按研究问题分析失败模式，或为新实验建立配置。
