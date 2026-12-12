# 智能合约代码不一致研究

本仓库研究智能合约授权约束与代码实现之间的不一致。[Scanner](Scanner/README.md) 可以独立对本地 Solidity 项目运行 11 个定稿 Detector。

| 板块 | 内容 | 入口 |
|---|---|---|
| Scanner | 本地审计工具、Detector 选版和移植验收 | [使用说明](Scanner/README.md) · [逐项验收](Scanner/MIGRATION.md) |
| 数据集 | 测试案例、排除案例、合约源码、漏洞详情与手工分类 | [datasets/](datasets/README.md) |
| 实验 | 共享运行基础设施、实验协议、输入、请求响应、结果和评估 | [experiments/](experiments/README.md) |
| 杂项 | 文献、研究写作、规划历史、环境和迁移记录 | [misc/](misc/README.md) |

## 当前实验使用的数据

数据集只维护一套案例。合约源码与漏洞详情按案例登记，排除理由可在 `datasets/excluded_cases/` 或混合案例的 finding 记录中查阅。手工分类维护于 `datasets/ac_categories.json`。

[当前取样入口](datasets/cohorts/current.json)指向 registry_version 412 的[操作级越权清单（修订 4）](datasets/cohorts/overgrant-r412-v4.json)。清单纳入 92 个案例中的 110 条 finding，归并为 106 个独立根因。`included` 给出每个根因及其 finding 别名。[当前工具与 Detector 成绩](experiments/RESULTS.md) · [数据登记](datasets/manifest.json)

默认输入读取器 `PYTHONPATH=experiments/_shared uv run --offline python -m src.detection.curated` 只选择清单纳入的案例。`--all-statuses` 供查阅完整登记。每个新实验保存 manifest 快照及 SHA-256、稳定样本身份、筛选条件和实际输入源码的 SHA-256。检测输入只含源码和协议允许的中性上下文。

继续当前研究从[研究接续页](CONTINUE.md)进入。按编号查找报告、运行说明或实验 09 的最终交付，见[实验索引](experiments/README.md)。论文大纲见[研究写作材料](misc/writing/research-outline.md)。

## 运行与核验

所有 Python 命令使用 `uv run`。在仓库根目录执行：

```sh
uv sync --locked
uv run --offline python experiments/_shared/verify.py
uv run --offline pytest -q
```

统一核验默认检查已保存 checkpoint 和实验 05–09，可用 `--experiment 05` 等参数单独选择。核验器在临时目录构造旧实验所需的文件视图，全程离线。根目录 pytest 的默认范围由 [testpaths](pyproject.toml) 指定，其余实验按各自入口定向检查。环境配置见[环境说明](misc/environment/README.md)，整理记录见[迁移说明](misc/planning/reorganization-2026-10-27/README.md)。

## 维护约定

Codex 的开发约定集中在 [AGENTS.md](AGENTS.md)，[CONTINUE.md](CONTINUE.md) 只记录当前状态；目录内的 `AGENTS.md` 记录局部规则。项目技能统一放在 `.agents/skills/`，按任务加载，见 [Codex 官方技能约定](https://learn.chatgpt.com/docs/build-skills)。

| 技能 | 用途 |
|---|---|
| [ac-vuln-report](.agents/skills/ac-vuln-report/SKILL.md) | 按项目或 case ID 复核 Code4rena 案例，保存版本化报告 |
| [defi-hack-report](.agents/skills/defi-hack-report/SKILL.md) | 按链与地址或 case ID 复核 DeFiHackLabs/CVE 案例，记录来源和不确定性 |

- 测试案例和排除案例分别在 [`datasets/test_cases/`](datasets/test_cases/) 与 [`datasets/excluded_cases/`](datasets/excluded_cases/) 维护；新增说明和证据归入相应案例的 `description/`。
- 分类、构建、验证和本地预览入口在 [`misc/dataset-workbench/`](misc/dataset-workbench/README.md)。只有明确要求发布时才部署。
- 重构前的原始记录、完整材料与 V1 登记保留在冻结归档中，仅用于溯源和临时历史核验，见[数据迁移记录](misc/planning/datasets-flat-2026-10-29/README.md)。
- 实验专用实现、提示词和测试随实验保存；共享运行、评估和完整性代码位于 `experiments/_shared/`。
- 研究实验的共享 Python 包与测试位于 `experiments/_shared/src/` 和 `experiments/_shared/tests/`。独立审计工具的运行代码与测试位于 `Scanner/`。
- 旧独立仓库历史及原始文档的保存和恢复方式见[迁移记录](misc/planning/reorganization-2026-10-27/README.md)与[嵌套仓库登记](misc/planning/reorganization-2026-10-27/NESTED-REPOSITORIES.md)。
