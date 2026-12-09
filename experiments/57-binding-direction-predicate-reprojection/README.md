# 实验57：Binding Direction Predicate Reprojection

本实验在不重新调用模型的前提下，完成两项用户确认的修正：

1. 将 Atomic Binding Replacement 的当前 E2E 范围明确为四个目标关系及四个配对合法近邻；Ethena M-01 与 Malt M-05 分别转交其他 Detector，均保留GT且不作为负例；
2. 将互斥单值 `risk_direction` 离线投影为两个独立方向谓词：`unauthorized_effect_reachable` 与 `authorized_effect_blocked`。

实验56的原始请求、模型输出、Oracle、评估和指标全部保持冻结。实验57只读取其哈希绑定输出，生成新的派生表示与评估。

确定性入口：

```bash
uv run --offline python experiments/57-binding-direction-predicate-reprojection/tools/project.py --check
uv run --offline python experiments/57-binding-direction-predicate-reprojection/tools/verify.py
uv run --offline pytest -q experiments/57-binding-direction-predicate-reprojection/tests
```

结果入口为 [REPORT.md](REPORT.md)。
