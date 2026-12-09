# 杂项材料

这里集中放置不属于单项实验或冻结漏洞数据集的研究支持材料。

- [`literature/`](literature/README.md)：论文、检索结果和阅读站点。
- [`environment/`](environment/README.md)：Codex Cloud 环境说明与仓库安装脚本。
- [`planning/history/`](planning/history/)：历史接续说明与重构计划。
- [`planning/reorganization-2026-10-27/`](planning/reorganization-2026-10-27/)：本次仓库重组前的清单和迁移记录。
- [`writing/research-outline.md`](writing/research-outline.md)：重组前的研究大纲副本。
- [`dataset-workbench/`](dataset-workbench/README.md)：数据集维护、HTML 站点构建、验证及本地预览工具。
- [`planning/datasets-flat-2026-10-29/`](planning/datasets-flat-2026-10-29/README.md)：案例扁平迁移的文件清单、字段去向及完整性核对。
- `archives/datasets-before-flat-20261029.tar.gz`：旧数据布局的冻结原件，仅供溯源和临时历史核验；不作为第二套日常维护数据。
- [冻结产物归档与恢复](archives/frozen-artifacts-2026-12-09/README.md)：查找已压缩的历史运行产物，按冻结清单恢复原路径。

共享研究代码位于 [`experiments/_shared/`](../experiments/_shared/README.md)；实验专用脚本和结果归各自 `experiments/<编号>/`。仓库根只保留 `datasets/`、`experiments/`、`misc/` 和配置文件；历史兼容视图只由核验器在临时目录构造。
