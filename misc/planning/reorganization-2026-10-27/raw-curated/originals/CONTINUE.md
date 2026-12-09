# 研究接续

更新：2026-10-27。仓库现按[数据集](datasets/README.md)、[实验](experiments/README.md)、[辅助材料](misc/README.md)组织。

实验 01–08 的历史结果保留。实验 09 的 Astra 验证补充与裁决收尾已另行完成；原六小时额度中断记录保持原样，不能说成原窗口内完成。下一步以[最终接续说明](experiments/09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/CONTINUE.md)和[历史基线比较](experiments/09-authorization-obligations/comparisons/20261023-historical-baselines-v1/README.md)为准。

当前没有因本次整理而启动新的检测、扩大样本或调整研究结论。新实验从编号 10 开始；改变模型、输入或评分条件时建立独立运行。

先在仓库根目录执行只读检查：

```sh
uv run --offline python -m src.checkpoint
uv run --offline pytest -q
uv run --offline python misc/planning/reorganization-2026-10-27/verify_layout.py
```

实验 05–09 的核验命令见[实验索引](experiments/README.md)。独立工作台与阅读站的历史归档及恢复方式见[仓库登记](misc/planning/reorganization-2026-10-27/NESTED-REPOSITORIES.md)。

整理前的接续说明作为历史保存在 [misc/planning/history/CONTINUE.before-reorganization.md](misc/planning/history/CONTINUE.before-reorganization.md)。本次目录迁移不改写其中的历史状态。
