# 实验 14 接续

状态：**已完成并冻结**。

最终表示 `authorization-path-v1` 可完整表达 26/26 个 Oracle、28 条原子命题，不需要增加协议专案字段。最终 source-only recovery 使用 `gpt-6-luna / high`、`recovery-v6`、wire v3、工具关闭、单并发和零自动语义重试。冻结后的 18 条验证各运行一次，无 retry。

严格结果：3 recovered、12 missed、3 unknown；跨边界 3/8；12 个合法对照 0 FP。Schema 表示验收和合法对照验收通过，恢复率与跨边界验收失败，整体验收失败。完整入口是 [REPORT.md](REPORT.md)。

三条 unknown 均为模型输出协议的机械失败：Malt 与 TraitForge M8 重复声明相同 source range，Rubicon frame order 不唯一递增。不得重采样、修补原始响应或回写 v1。Revert Lend 与 Basin 已通过五个路径维度，但 evidence ceiling 过度保守，仍按冻结 rubric 记 miss。

后续若继续，应另开 v2 或新实验：

1. 由确定性 normalizer 负责 evidence 去重和 frame renumbering；
2. 分离候选枚举与完整路径恢复/排序；
3. 建立与 DeFi 类型无关的授权依据强度层级；
4. 由静态层提供代理、delegatecall、callback 和参数绑定候选帧。

不得覆盖以下冻结材料：

- `evaluation/frozen/freeze-record.json`；
- `evaluation/frozen/authorization-path-v1.schema.json`；
- `evaluation/frozen/authorization-path-recovery-wire-v3.schema.json`；
- `evaluation/frozen/oracles/`；
- `prompts/recovery-v6.md`；
- `requests/*-v6.json`；
- `results/raw/*-v6/`；
- `evaluation/adjudication-v1.json` 与 `evaluation/results/scorecard-v1.json`。

只读核验：

```sh
uv run --offline python experiments/14-authorization-path-representation/tools/verify.py
uv run --offline pytest -q experiments/14-authorization-path-representation/tests
```

本实验未更新数据集、GT、分类、实验 12/13 或网页。

