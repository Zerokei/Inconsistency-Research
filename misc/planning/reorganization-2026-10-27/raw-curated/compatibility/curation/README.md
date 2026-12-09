# 数据整理与复核

本目录保存漏洞分类工作台，以及支持样本来源、源码身份、分类、纳入／剔除决定的逐案材料。

- `vulnerability-atlas/` 保留独立 Git 历史，承载分类定义、用户决定、来源登记、报告、网页与维护工具。修改时遵循其 AGENTS.md。历史备份和恢复方法见[仓库登记](../../misc/planning/reorganization-2026-10-27/NESTED-REPOSITORIES.md)。
- `evidence/<case-directory>/` 保存从 `docs/analysis/` 原样迁入的 53 组逐案材料。新证据与版本化报告也保存在这里，记录稳定案例身份、metadata 来源和实际审阅的源码路径。
- 根目录 `vulnerability-atlas` 和旧 `docs/analysis/<case-directory>` 是兼容链接，继续支持历史引用，不是另一份分类库或证据。

冻结语料继续保留在 `datasets/Code4rena/`、`datasets/DeFiHackLabsCVEs/` 和 `datasets/metadata/`。本目录中的新判断不直接覆盖这些输入。实验 09 的独立研究裁决也不回写用户分类。

工作台维护工具通过 `tools/repository_paths.py` 定位外层研究仓库，支持正式路径和旧兼容路径。迁移只调整工具的目录发现逻辑；分类、网页内容、生成文件和冻结源码均未变化。实验 09 用过的原版工具另行保留，用于历史核验。
