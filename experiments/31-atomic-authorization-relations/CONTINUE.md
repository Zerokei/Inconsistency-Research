# 实验 31 接续

## 当前状态

零模型拆分与证据审计已完成，不存在运行中的任务。

- v1 失败基线：180 atoms / 47 packets；
- v2 推荐结果：28 atoms / 10 packets；
- 登记 buggy 源码规模已固定复算：BendDAO 6,733 行、TIME 1,333 行、Holograph 17,231 行、MIMO 697 行；
- 四个 development relation：单 atom 4/4，单 packet 4/4；
- 生产输入隔离违规 0，超限 packet 0，模型调用 0；
- Luna 尚未授权或运行。

## 后续状态

用户已同意运行，结果保存在[实验 32](../32-atomic-relation-luna-validation/REPORT.md)：10/10 packet 完成，严格结果从实验 30 的 1/4 提升至 2/4，但 input tokens 为 1.664×。本实验静态结果保持冻结，不回写。

## 离线复核

```sh
uv run --offline python experiments/31-atomic-authorization-relations/tools/evaluate_v2.py
uv run --offline python experiments/31-atomic-authorization-relations/tools/measure_projects.py
uv run --offline pytest -q experiments/31-atomic-authorization-relations/tests
```
