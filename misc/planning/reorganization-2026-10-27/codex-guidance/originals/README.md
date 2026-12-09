# 智能合约代码不一致研究

本仓库研究智能合约授权约束与代码实现之间的不一致。目录按数据集、实验和辅助材料划分：

| 板块 | 内容 | 入口 |
|---|---|---|
| 数据集 | 冻结原始语料、整理后的分类数据、源码补充和复核证据 | [datasets/](datasets/README.md) |
| 实验 | 共享运行基础设施、实验协议、输入、请求响应、结果和评估 | [experiments/](experiments/README.md) |
| 杂项 | 文献、研究写作、规划历史、环境和迁移记录 | [misc/](misc/README.md) |

## 当前实验使用的数据

新实验应从 `datasets/curated/` 的分类数据集及其登记的来源、纳入状态和证据中构建输入；不要把原始语料目录直接当作当前实验样本集。分类、疑难和剔除是不同状态，`classified` 本身不等于已经独立验证为正例，其他状态也不能自动解释成干净负例。实验必须记录实际使用的数据版本、样本选择及输入快照。

默认输入读取器见 `PYTHONPATH=experiments/_shared uv run --offline python -m src.detection.curated`（默认选取 `classified`；审计全部状态可加 `--all-statuses`）。每个新实验的 manifest 应记录所用 registry 的 SHA-256、稳定样本身份、状态筛选，以及实际输入源码的 SHA-256，确保样本选择可复核。

实验 01–09 是历史实验，保持各自已经保存的输入和结果不变；本次目录调整不重跑、不改写其历史输入。实验 09 的只读核验入口见[实验索引](experiments/README.md)。论文大纲见[研究写作材料](misc/writing/research-outline.md)。

## 运行与核验

所有 Python 命令使用 `uv run`。在仓库根目录执行：

```sh
uv sync --locked
uv run --offline python experiments/_shared/verify.py
uv run --offline pytest -q
```

统一核验默认检查已保存 checkpoint 和实验 05–09；可用 `--experiment 05` 等参数单独选择。核验器只在临时目录构造旧实验所需的文件视图，不恢复根目录兼容入口，不调用模型。环境配置见[环境说明](misc/environment/README.md)，整理记录见[migration guide](misc/planning/reorganization-2026-10-27/README.md)。

## 维护约定

- 原始数据在 [`datasets/raw/`](datasets/raw/README.md) 冻结保存，原记录、日期和目录内容按来源保留。
- 当前整理后的分类数据在 [`datasets/curated/`](datasets/curated/README.md) 维护；新报告及复核证据归入 `datasets/curated/evidence/`。
- 实验专用实现、提示词和测试随实验保存；共享运行、评估和完整性代码位于 `experiments/_shared/`。
- 共享 Python 包与测试的正式位置是 `experiments/_shared/src/` 和 `experiments/_shared/tests/`；新材料应写入上表中的正式位置。仓库根只保留 `datasets/`、`experiments/`、`misc/` 和配置文件。
- 旧独立仓库历史及原始文档的保存和恢复方式见[迁移记录](misc/planning/reorganization-2026-10-27/README.md)与[嵌套仓库登记](misc/planning/reorganization-2026-10-27/NESTED-REPOSITORIES.md)。
