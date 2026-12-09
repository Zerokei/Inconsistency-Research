# 研究接续

更新：2026-10-27。仓库现按[数据集](datasets/README.md)、[实验](experiments/README.md)和[杂项](misc/README.md)组织。

实验 01–09 的历史输入和结果保持冻结；实验 09 的 Astra 验证补充与裁决收尾见[实验 09 接续说明](experiments/09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/CONTINUE.md)。原六小时运行未按时完成的记录仍按原样保留。下一项新实验从 10 开始，并从整理后的数据集登记中明确记录使用版本和样本。

本次仓库整理没有启动新的检测、模型调用、样本扩展或研究结论调整。先在根目录执行只读检查：

```sh
uv run --offline python experiments/_shared/verify.py
uv run --offline pytest -q
```

统一核验默认检查 checkpoint 及实验 05–09；可用 `--experiment 05` 等参数单独选择。它只在临时目录构造历史核验所需文件视图，不恢复旧根目录布局，不调用模型。跨设备配置见[环境说明](misc/environment/README.md)。原接续说明作为历史保存在[misc/planning/history/CONTINUE.before-reorganization.md](misc/planning/history/CONTINUE.before-reorganization.md)。
