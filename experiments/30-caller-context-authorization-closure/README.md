# 实验 30：Caller-Context Authorization Closure

> 最终状态：静态关系证据由 v1/v2 的 2/4 提升到 v3 的 4/4；4 个 `gpt-6-luna / high` source-only 回合全部有效，但严格 GT 只命中 1/4。结论是通用闭包修复有效，当前主要瓶颈已转为语义任务的关系聚焦与消费者枚举。详见 [REPORT.md](REPORT.md)。

## 研究问题

实验 29 证明 Holograph M-01 的共同漏检来自静态任务缺少身份生产者、消费者和合法 sibling path。本实验实现通用 caller-context authorization closure，回答：

1. 静态层能否从登记源码中机械恢复身份或授权数据的生产、运输、解析、使用和执行效果；
2. 关系级 evaluator 能否拒绝“只出现函数名或无关项目级信号”的伪完整任务；
3. 在零模型门槛通过后，`gpt-6-luna / high` 能否从源码优先闭包恢复条件化授权候选。

## Development 样本

- `sample-054`：尾部 caller 未在显式 hook 路径保持；
- `sample-041`：ERC2771 尾部 signer 在 self-delegatecall 中丢失；
- `sample-002`：proxy 尾部 caller 正确传递，但资产结算主体未与 bidder 绑定；
- `sample-30`：鉴权读取 selector 的 bytes 边界与实际 delegatecall bytes 不一致。

四案均已暴露，不是 fresh holdout。案例选择用于覆盖不同 caller-context 机制；生产构图不读取 finding、报告或评价要求。

## 冻结边界

- 历史实验 28/29 不回写；
- 输入只使用实验 26 的中性静态事实与登记 buggy Solidity；
- GT 和精确必要关系只由独立 evaluator 使用；
- 先通过零模型证据闭包与隔离门，再冻结模型 prompt、schema、任务和预算；
- 不通过零模型门槛时不调用模型。

## 最终产物

- `results/closures-v1..v3/`：三版机械闭包及源码输入；
- `evaluation/evidence-v1.json`：关系级证据审计，v1=2/4、v2=2/4、v3=4/4；
- `config/run-v1.json`：模型、预算、顺序与输入哈希冻结；
- `results/raw/`：4 个有效 Luna High 回合的原始事件、输出与元数据；
- `evaluation/adjudication-v1.json`：严格逐案裁决；
- `results/summary-v1.json`：可离线重算的汇总。

离线复核：

```sh
uv run --offline python experiments/30-caller-context-authorization-closure/tools/evaluate_evidence.py
uv run --offline python experiments/30-caller-context-authorization-closure/tools/evaluate_model.py
uv run --offline pytest -q experiments/30-caller-context-authorization-closure/tests
```

