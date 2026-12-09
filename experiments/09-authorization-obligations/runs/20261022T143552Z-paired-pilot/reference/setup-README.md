# 权限证明义务：独立建模与检测研究

目标是在可说明的权限规则下检出真实漏洞，并减少误报。B1–B7 是起始假设，
分类和模型允许根据检测结果迭代，不预设必须保留七类。

本目录依据 2026-10-22 的用户授权独立建立。用户在
`vulnerability-atlas/content/classification.json` 中维护的分类继续作为独立的
人工参考；研究定义、试分类、范围判断和评估结论均单独保存。

## 当前状态

- 保存当前人工分类 v150 的逐字快照及来源哈希：153 条记录，118 条已分类、
  4 条疑难、31 条剔除。这些状态是参考事实，不自动作为本研究的正负标签。
- 保存第一版证明义务定义、边界约定与已知覆盖限制。
- 建立已知目标的开发种子案例，包含直接失效、因果传播、范围争议及策略未决。
- 保存检测评估协议，明确误报审查、样本泄漏、项目级划分及结果完整保留要求。
- 尚未进行本实验的独立检测调用；当前没有新的 precision、recall 或 FP 改善数字。

## 文件入口

| 文件 | 用途 |
|---|---|
| `manifest.json` | 实验身份、参考版本、状态及运行入口 |
| `AGENTS.md` | 用户分类隔离约束和后续研究规则 |
| `CONTINUE.md` | 当前检查点及下一步 |
| `reference/classification.v150.json` | 用户分类的不可变参考快照 |
| `reference/provenance.json` | 快照来源、哈希及受保护参考文件清单 |
| `model/v1/obligations.json` | 机器可读的候选义务与归因约定 |
| `docs/model-v1.md` | 形式定义、B2/B3/B6 边界及条件覆盖论证 |
| `docs/evaluation-protocol-v1.md` | 检测效果与误报评估方法 |
| `evaluation/seed-cases-v1.json` | 独立研究试分类；非检测输出 |
| `results/isolation-check.json` | 建立检查点时的完整性和参考未变核验 |
| `tools/verify.py` | 离线、只读的结构和哈希校验 |

## 隔离与复核

在仓库根目录运行：

```sh
uv run --offline python experiments/09-authorization-obligations/tools/verify.py
```

这条命令验证保存快照、候选定义和种子案例关联，不要求当前网站永远停留在
旧版本。需要核对本次操作前后的人工参考是否一致时，另运行：

```sh
uv run --offline python experiments/09-authorization-obligations/tools/verify.py --check-live-reference
```

后者只比较当前参考文件与创建快照时的哈希。未来用户合法更新分类后，它会
报告差异；差异不能被研究脚本自动覆盖或解释为研究有权接管人工标签。

## 迭代原则

先恢复有依据的授权规则，再判断可达违例，最后选择研究标签。每条候选都应
记录必要前提、允许的例外、反证和不确定性。检测不能只凭公开函数、外部恶意
合约、资产损失或两个入口条件不同就报告漏洞。

后续版本按 `model/v2/`、新的评估记录和 `results/<run-id>/` 增量保存。
已经用于一次测量的定义、输入、提示词和原始输出保留原样。模型改进需与检测
基线在可比条件下验证；不能通过重命名标签、剔除难例或把未知候选算作 FP
制造指标改善。
