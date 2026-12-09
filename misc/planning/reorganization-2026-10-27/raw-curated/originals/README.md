# 智能合约代码不一致研究

本仓库研究智能合约授权约束与代码实现之间的不一致。研究内容按数据集、实验和辅助材料组织。

| 板块 | 内容 | 入口 |
|---|---|---|
| 数据集 | 冻结语料、漏洞分类、源码补充和样本复核证据 | [datasets/](datasets/README.md) |
| 实验 | 方法实现、提示词、输入快照、模型输出及评估 | [experiments/](experiments/README.md) |
| 辅助材料 | 论文、文献检索、阅读站、写作和环境配置 | [misc/](misc/README.md) |

## 当前研究状态

实验 01–08 已保存各轮结果。实验 09 已完成现有 Astra 输出的补充裁决与交付；原六小时运行未按时完成的记录保留。最新状态见[实验索引](experiments/README.md)及[实验 09 收尾记录](experiments/09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/CONTINUE.md)。

论文大纲和原研究计划见 [misc/writing/research-outline.md](misc/writing/research-outline.md)。

## 运行与核验

所有 Python 命令使用 `uv run`。在仓库根目录执行：

```sh
uv sync --locked
uv run --offline python -m src.checkpoint
uv run --offline pytest -q
```

第一条核验命令读取实验 01–04 的已保存结果，不调用模型。其他实验的只读核验入口见[实验索引](experiments/README.md)。跨设备配置见[环境说明](misc/environment/README.md)。

## 目录维护

- 原始语料位于 `datasets/Code4rena/`、`datasets/DeFiHackLabsCVEs/` 和 `datasets/metadata/`，保持冻结。
- 分类工作台位于 `datasets/curation/vulnerability-atlas/`；它和文献阅读站分别保留独立 Git 历史，恢复方式见[独立仓库登记](misc/planning/reorganization-2026-10-27/NESTED-REPOSITORIES.md)。
- 共用实验代码位于 `experiments/_shared/`，实验专用代码随对应实验保存。
- 根目录的 `src`、`tests`、`vulnerability-atlas`、`related_papers`、`exa-results`，以及 `docs/`、`tools/`、`sites/` 中的链接是历史兼容入口。新材料写入上表的正式位置。
- 本次迁移保留历史请求、响应、结果和冻结记录；目录映射及校验入口见[整理记录](misc/planning/reorganization-2026-10-27/README.md)。
