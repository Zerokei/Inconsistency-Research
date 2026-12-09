# 案例数据集扁平迁移

日期：2026-10-29。当前维护入口为 `datasets/test_cases/`、`datasets/excluded_cases/`、`datasets/ac_categories.json` 和 `datasets/manifest.json`。`datasets/raw/` 与 `datasets/curated/` 已退出活动布局，不保留兼容链接。

共 170 个案例：原有 153 个稳定 case ID 加上 17 个缺源码事件。120 个测试案例、50 个排除案例，疑难数为 0。17 个事件按用户确认的“缺少漏洞实现原始 Solidity”理由排除；原始链、地址、日期和来源记录保留。

## 内容去向

| 原内容 | 新位置 |
|---|---|
| 案例身份、原始元数据、候选关联、合并及地址/编号更正 | 各案 `description/case.json` 的通用元数据与 `source_records` |
| 分类定义与手工案例关联、逐标签摘要 | `datasets/ac_categories.json`，分类英文名称为第一层；`_retired` 保存取消分类的历史信息 |
| 分类摘要、完整归类或排除理由、背景、角色、漏洞步骤和修复建议 | 各案 `description/index.html` |
| 逐行源码注释、操作对照表、修复代码示例、来源和复核历史 | 同一 `index.html`，保留可校验的语义记录及代码行锚点 |
| 已登记实验输入源码 | 各案 `buggy/`，保留原字节、哈希、来源性质及输入顺序 |
| 必要研究图片、PoC、来源核验和附件 | 各案 `description/assets/`，manifest 记录哈希与字节数 |
| 将来的修复版本 | `fixed/`，当前仅预留；不把修复建议当作已核验负例 |
| 网页和维护工具 | `misc/dataset-workbench/` |
| 旧网页预览、批次工作流、未进入当前输入的原始文件及旧工具 | 冻结归档，供溯源与历史核验；不构成第二套日常维护数据 |

## 冻结与历史核验

主归档 `misc/archives/datasets-before-flat-20261029.tar.gz` 保存重构前工作树中的 3543 个文件，SHA-256 为 `c5a5d564d6fb1d59356563a63058ca877432a0a62bb30881083d4f70897ba0b9`。逐文件清单见 [before-files.json](before-files.json)，归档内所有文件的字节核对见 [archive-verification.json](archive-verification.json)。

部分历史实验保护的数据站点文件在迁移快照中缺失或被后续整理更新；符合原始保护清单 SHA-256 的 626 个文件从仓库 Git 对象补存为 `misc/archives/datasets-historical-protected-20261029.tar.gz`。逐文件来源提交、Git 路径、大小和哈希记录在 `historical-protected-files.json`。历史校验只在临时旧布局中按登记哈希恢复这些字节，不覆盖当前数据集，也不改变实验结果。

旧版本 registry、分类和实验请求/响应/裁决保持原样。核验器仅在临时目录恢复历史视图；普通新实验从 `datasets/manifest.json` 的固定快照取样。

## 完整性核对

- [final-verification.json](final-verification.json)：最终 manifest 哈希及验证结果。161 项测试通过；checkpoint、05、06、07、08、09 六组历史核验通过，模型调用数为 0。
- [preservation-verification.json](preservation-verification.json)：新案例与冻结原件逐字段对照，包括完整分析、144 条独立分类理由、503 段源码、1180 条注释、159 个候选来源、33 个对照表、139 条确认、122 条复核历史及 7 张研究图片。
- [file-mapping.json](file-mapping.json)：登记源码和附件的原路径、目标位置与哈希。
- [migration-report.json](migration-report.json)：170 案迁移统计和附件映射结果。
- [raw-metadata-coverage.json](raw-metadata-coverage.json)：Code4rena 原始 86 行、DeFi 原始 94 行的案例覆盖。
- [unassigned-evidence.json](unassigned-evidence.json)：未能映射的显式证据引用，应为空。
- [archive-only-evidence.json](archive-only-evidence.json)：仅保留于冻结归档的旧网页快照与预览缓存。

保真核对可重复执行，读取冻结归档而不依赖已删除的旧目录：

```sh
uv run --offline python misc/planning/datasets-flat-2026-10-29/verify-preservation.py
uv run --offline python misc/dataset-workbench/workbench.py validate
uv run --offline pytest -q
uv run --offline python experiments/_shared/verify.py
```

153 个原有案例的中性检测输入须与迁移前逐字节相同。17 个缺源码案例可以读取元数据，但输入构造必须拒绝。分类、证据、来源性质和详情正文不得混入待测输入。当前 HTML 与元数据是维护源，网页 `dist/` 只作可重建输出。
