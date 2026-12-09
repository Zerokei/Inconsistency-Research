# 实验58：ABR-2 Effect-Subject Entitlement Detection

本实验把 Atomic Binding Replacement 从实验57的四个关系扩展到 ABR-2：BendDAO H-07 与 Vault H-04。它验证一条新的通用静态关系：敏感效果实际选择的地址主体，与同一语义域中源码导出的权益/授权主体是否发生替换。

检测输入只使用登记 buggy source、实验53 Authorization IR/Effect Catalog 与源码导出的关系；GT、报告、fixed source 和评估标签不进入候选或模型任务。16条生产候选全部进入 `gpt-6-luna / high`，未用GT进行Top-K预选；另加入每项目一条合法近邻。

主要结果：

- 旧 Detector 静态目标恢复0/2，新 effect-subject lane 为2/2；
- E2E GT关系2/2，目标效果分支2/3；
- 16条生产候选中2条 confirmed，均对应GT，没有额外 confirmed；
- 两条合法对照均 refuted，误报0/2；
- 18个模型回合全部通过核心身份、证据与方向谓词裁决，但旧式辅助枚举硬约束仅接受3/18。

详细边界、逐案结果及失败归因见 [REPORT.md](REPORT.md)。

只读复核：

```bash
uv run --offline python experiments/58-abr2-effect-subject-detection/tools/build_static.py --check
uv run --offline python experiments/58-abr2-effect-subject-detection/tools/evaluate_static.py --check
uv run --offline python experiments/58-abr2-effect-subject-detection/tools/build_inputs.py --check
uv run --offline python experiments/58-abr2-effect-subject-detection/tools/adjudicate_and_evaluate.py --check
uv run --offline pytest -q experiments/58-abr2-effect-subject-detection/tests
```

这些命令不会调用模型。
