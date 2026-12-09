# 仓库整理记录 · 2026-10-27

本记录保存首轮整理过程。随后按用户要求将原始语料集中到 `datasets/raw/2021-2024/`，分类库与证据合并到 `datasets/curated/`；当前布局、实验数据入口及补充核验见 [raw-curated/README.md](raw-curated/README.md)。下表中的首轮路径保留为历史兼容入口。

本次按数据集、实验、辅助材料整理整个工作树，没有启动新的检测、模型评审、网站构建或发布。

## 正式位置

| 内容 | 位置 |
|---|---|
| 冻结原始语料和元数据 | `datasets/Code4rena/`、`datasets/DeFiHackLabsCVEs/`、`datasets/metadata/`，原位置保留 |
| 分类工作台及独立历史 | `datasets/curation/vulnerability-atlas/` |
| 53 组逐案分类与来源证据 | `datasets/curation/evidence/` |
| Ethena 规则探索及原始图构建 | 实验 05、06 的 `provenance/` |
| 共用运行、评估和核验代码 | `experiments/_shared/src/` |
| 共用 AST 提取与图编码 | `experiments/_shared/graphs/` |
| Baseline 专用统计和报告程序 | `experiments/01-baseline/code/analysis/` |
| Baseline 原始设计文档 | `experiments/01-baseline/docs/design/` |
| 专用规则恢复提示词 | `experiments/05-source-rule-recovery/prompts/` |
| 共用测试和专用测试 | `experiments/_shared/tests/`、实验 02 的 `tests/` |
| 论文与检索结果、阅读站 | `misc/literature/` |
| 原研究大纲 | `misc/writing/research-outline.md` |
| 环境配置和安装脚本 | `misc/environment/` |
| 旧接续与跨实验规划 | `misc/planning/history/` |

根目录保留导航、工作约定、统一依赖配置及工具发现入口。`CLAUDE.md` 链接到 `AGENTS.md`，避免维护两份冲突的仓库布局。

## 保留原始材料

- [整理前完整清单](before.json)：56,670 个文件、1,334,245,610 字节；[简短摘要](before-summary.json)包含原仓库版本和排除的缓存目录。
- [代码移动](moves-code.json)、[数据整理](moves-datasets.json)、[辅助材料](moves-misc.json)、[测试移动](moves-tests.json)记录位置变化。代码移动记录中的后续步骤使用当时已经移动的新路径。
- [适配清单](adaptations.json)列出原文件、保存位置、现用版本的校验值及全部兼容链接。[originals/](originals/)保留路径适配前的原文件。
- 原有实验清单、输入快照、提示词正文、请求、响应、失败、裁决与结果均不因迁移而重写。
- 分类与源码证据原样移动；分类工具只调整根目录发现方式，原版工具单独保留，详见[工具适配记录](changes-atlas.json)。
- 根目录与 `docs/` 中的旧路径作为兼容链接保留，用于读取历史材料。新材料写入正式位置；这些链接不表示存在第二份数据。
- `main.py` 只有默认打印示例，原文件已归档，不再作为运行入口。

首轮的两个独立仓库没有远程地址，其 Git 历史已保存为经过离线恢复核对的 bundle 和源码补丁。后续分类库合并进 curated，由主仓库直接管理；完整旧 Git 元数据另行归档。阅读站仍独立维护，具体登记与恢复命令见 [NESTED-REPOSITORIES.md](NESTED-REPOSITORIES.md)。

## 核验

在仓库根目录执行：

```sh
uv run --offline python misc/planning/reorganization-2026-10-27/verify_layout.py
uv run --offline python -m src.checkpoint
uv run --offline pytest -q
uv run --offline python experiments/09-authorization-obligations/tools/verify_saved.py
```

布局核验只读、不调用模型或网络，检查所有原文件或明确记录的原版归档、现用适配版本、兼容路径和独立仓库备份。清单包括原先本地下载的源码；这些归档缺失时会明确报错，不能将其当作核验通过。

实验 09 的历史保护范围包含旧分类工具。新入口在临时旧布局中使用原版工具执行未改动的核验器；现用分类工具的根目录适配不会被当作历史字节。详细核验状态记录在 [validation.json](validation.json)。

原 README、CONTINUE 及设计计划包含历史设想和旧命令，其内容原样保留。日常状态和新运行入口以根 README、CONTINUE 及 experiments/README.md 为准。
