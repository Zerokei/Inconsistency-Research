# 实验 41 接续

实验已完成，v1 输入、四个模型回合、Oracle、裁决与报告均冻结。不要修改或重跑本实验。

最终状态：

- 4/4 `gpt-6-luna / high` 回合有效，0 工具事件、0 语义重试；
- IR 输入 token 比 source 少 7.81%；
- source 10/20、IR 8/20；
- IR 的三个核心缺陷是 guard 阻断语义、低级调用 caller 语义、return payload 压缩；
- 既有 5 组机械 fidelity tests 在运行前通过，但事后证明覆盖不足，已在表示审计中记录。

若继续，应另开实验 42（或当时下一个未占用编号）实现 `authorization-program-ir-v2`。先做 20/20 frozen source-to-IR witness gate，不调用模型；v2 不得覆盖本实验的 builder、输入、请求或结果。

只读核验：

```sh
uv run --offline pytest -q experiments/41-authorization-ir-comprehension/tests
uv run --offline python experiments/41-authorization-ir-comprehension/tools/evaluate.py
```
