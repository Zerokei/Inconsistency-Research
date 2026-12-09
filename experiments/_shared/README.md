# 共用实验代码

- `src/detection/`：输入构建、模型执行和批量流程。
- 已有归档入口可通过 `src.detection.task_builder` 加入模拟查询对应的目标源码和继承实现。传入 `--registry`、`--case`、`--tasks` 和 `--task-id`。默认读取该案例唯一的 `description/assets/audit-fixtures/*.json`，同案有多个模拟场景时可用 `--fixture` 指定案例相对路径。标准输出是单入口中性任务 JSON，标准错误输出组包记录；没有适用绑定时返回原任务。[实际输入与复测](../105-bound-implementation-task-builder/REPORT.md)
- `src/eval/`：评分及聚合。
- `src/artifacts.py`、`src/checkpoint.py`：历史路径兼容、请求保存和只读核验。
- `src/prompts/`：多实验共用的版本化模板；实验 05 专用规则恢复提示词实际保存在其 prompts/ 下。
- `graphs/`：无损图编码和 Solidity AST 事实提取，保留原实现字节。
- `tests/`：共用模块测试与固定样例。Astra 专用测试位于实验 02 的 tests/。

以上目录是共享代码和测试的唯一正式位置。历史核验需要的旧路径视图由 `verify.py` 在临时目录构造；仓库根不保留 `src`、`tests` 兼容链接。实验 01 专用统计与报告程序的正式位置是 `experiments/01-baseline/code/analysis/`。

共享 Python 模块从仓库根目录以 `PYTHONPATH=experiments/_shared uv run --offline python -m src.<module>` 调用；测试执行 `uv run --offline pytest -q`。专用实现应留在其所属实验；确实由多个实验复用的实现再放入此处。

<a id="taint-budget"></a>

## Detector 终审输出预算

各 Detector 为新一轮 Taint 构建自己的 Responses 请求后，统一从 [taint_budget.py](src/detection/taint_budget.py) 取输出上限，目前为每次 20,000 tokens，包含推理和最终答复。静态分析及仅接收 `questions/state` 的 Decider 继续使用各自接口。

批量运行时，把 `MAX_OUTPUT_TOKENS` 写入新实验的 manifest。对每份已组装的请求调用 `prepare_request(body)`，将返回字节的 SHA-256 与任务一起冻结。发送或复用回执前对原字节调用 `check_request(body, expected_sha256)`。这样即使从旧批次继承 4,000 的设置，发出的新请求也使用统一预算，旧回执按各自的请求哈希核验。

单个入口可以通过以下命令冻结。标准输出保存请求体，标准错误输出它的 SHA-256。

```sh
PYTHONPATH=experiments/_shared uv run --offline python -m src.detection.taint_budget prepare < family-request.json > request.json
```

在相同模块下，`check --sha256 DIGEST < request.json` 只读核验。新模型评测使用 `submit --journal RUN_DIR/receipts --sha256 DIGEST < request.json`，其中 DIGEST 取自本次 manifest。该入口沿用实验 200 的按请求加锁和写回执机制。服务端若返回 `incomplete`，日志保留原始原因，重复执行同一任务会读回已有结果。
