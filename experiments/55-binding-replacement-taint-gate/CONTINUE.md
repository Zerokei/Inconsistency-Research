# 接续

实验 55 已完成，冻结 gate 未通过。历史实验 51、53、54 及实验 55 的模型输入、Prompt、请求和原始结果保持只读。

恢复顺序：

1. 阅读 `REPORT.md` 和 `evaluation/evaluation-v1.json`；
2. 用 `tools/build_inputs.py --check` 复核十条统一 Claim 与 Task；
3. 用 `tools/adjudicate_existing_v1_1.py --check` 复核三条日志裁决；
4. 用 `tools/build_run_inventory.py --check` 复核全部请求及原始运行文件哈希；
5. 用 `tools/evaluate.py --check` 重现 gate 结果；该命令因 gate=fail 预期返回退出码 1；
6. 运行 `uv run --offline pytest -q experiments/55-binding-replacement-taint-gate/tests/test_experiment55.py`。

最终结果为目标机制与方向 2/5、完整确认 0/5、合法对照 5/5、零误报、验证记录 8/10。下一实验应先表达 target path 与 policy witness path 的区别，并扩展通用 effect closure；不要直接把当前 Taint 扩到实验 54 的全部 184 条候选。
