# 实验60：Atomic Binding Replacement Detector v1

本实验把实验57–59的三条 Atomic Binding Replacement lane 统一冻结为 Detector v1。统一版对每个项目同时运行全部 lane，输出同一种 Claim v2 和 Candidate v1；GT、报告、fixed source 和案例标签不进入 Detector 输入。

冻结结果：

- 7个 IR 分析单元全部经过3条 lane；
- 产生1,120条未截断候选：principal 1,100、effect-subject 16、ambient-origin 4；
- 已知development目标8/8仍在候选集，投影12/12条登记记录；
- 实验57–59历史结果可归一为8/8目标confirmed、8/8合法对照refuted、0误报；
- 本实验模型调用0，历史回放不等于一次新的统一E2E运行；
- Vader的principal lane产生867条候选并触发软告警，但没有删减尾部。

完整定义见 [DETECTOR-V1.md](DETECTOR-V1.md)，结果边界见 [REPORT.md](REPORT.md)。

只读复核：

```bash
uv run --offline python experiments/60-atomic-binding-replacement-detector-v1/tools/build_candidates.py --check
uv run --offline python experiments/60-atomic-binding-replacement-detector-v1/tools/evaluate_development.py --check
uv run --offline python experiments/60-atomic-binding-replacement-detector-v1/tools/replay_history.py --check
uv run --offline pytest -q experiments/60-atomic-binding-replacement-detector-v1/tests
```

这些命令不会调用模型。
