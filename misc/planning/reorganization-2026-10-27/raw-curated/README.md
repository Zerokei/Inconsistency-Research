# 原始工作台 Git 历史归档

原漏洞分类工作台已迁入主研究仓库的 [`datasets/curated/`](../../../../datasets/curated/README.md)，成为当前整理后数据集的一部分。早期工作台独立 Git 仓库的 `.git` 目录原样保存在本目录的 `vulnerability-atlas.git/`；配套 bundle 与工作区补丁保存在 [`nested-repositories/`](../nested-repositories/) 并登记在 [`NESTED-REPOSITORIES.md`](../NESTED-REPOSITORIES.md)。

本目录还保留整理前的文件清单、兼容路径材料和原始文档快照，用于审计迁移与必要时恢复。它们不是当前数据集入口，也不应覆盖当前 `datasets/curated/`。

## 当前布局对应

| 整理前入口 | 当前正式位置 |
|---|---|
| `datasets/Code4rena/` | `datasets/raw/2021-2024/Code4rena/` |
| `datasets/DeFiHackLabsCVEs/` | `datasets/raw/2021-2024/DeFiHackLabsCVEs/` |
| `datasets/metadata/` | `datasets/raw/2021-2024/metadata/` |
| `datasets/curation/vulnerability-atlas/` | `datasets/curated/` |
| `datasets/curation/evidence/` | `datasets/curated/evidence/` |

旧入口曾由兼容链接提供，随后在[根目录清理](../root-cleanup/README.md)中撤下；历史路径只在核验临时目录创建。其中 `2021-2024` 是批次目录名，原始年份没有筛选或重标。运行以下只读校验可通过保存的路径映射核对迁移前文件、适配记录和 curated V1 registry：

```sh
uv run --offline python misc/planning/reorganization-2026-10-27/raw-curated/verify.py
```
