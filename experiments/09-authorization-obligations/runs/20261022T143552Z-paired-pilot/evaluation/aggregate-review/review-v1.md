# 聚合实现独立审查

状态：已完成实现修订与合成边界核验。本审查没有读取真实检测输出，也没有读取验证集结果。

审查输入限于 `tools/aggregate.py`、`protocol/scoring-v1.md` 与既有 `results/aggregation-check.json`。后续经 root 授权新增 `tools/aggregate_v2.py`；旧脚本保持原样。测试直接调用纯函数 `evaluate()`，不调用会扫描 `results/raw` 的 CLI `main()`，不在 raw 目录保存任何假模型输出。

## 结论

v2 保持已登记的统计单位和分母，修正请求身份、拆分隔离、缺省根因分组及解析状态的防错。16 个纯内存合成检查全部通过；同一组检查下，v1 通过 10 个，另外 6 个暴露了这四方面的边界问题。此结果只验证聚合实现，不代表真实样本已裁决、配对成立或检测效果改善。

| 修订项 | v1 的可复现行为 | v2 |
| --- | --- | --- |
| 重复 final request ID | 不同 input/arm 可以复用相同 request ID，后续字典覆盖或两组共用同一 artifact | 拒绝重复 ID；仍保留原有同 input/arm 不得存在多个最终抽样的检查 |
| case/request/input 拆分不一致 | target 按 case.split 计数，candidate precision 按 request.split 计数；相同 input 也可跨不同 family 的开发／验证两侧 | 对 case.source.input_id 与所有 final request 联合检查 split，拒绝任何跨侧关系 |
| null 或空根因组 | 显式 null、空串或空白串可能将不相关 finding 合成一组 | 规范化为各 finding 自己的 ID；非字符串非空值拒绝 |
| parsed 非 completed 状态 | metadata=ok、parsed=abstained 时，target 虽为 unknown，状态文字却仍是 ok | 保留实际 parsed 状态；缺解析状态明确记 parsed_status_missing |

原脚本 SHA256：`f0f5ae73d89879267222ba2e29e62aa8f955a4a9160749971fe620ae5a13e5c9`。

v2 SHA256：`7317078ef58d8effe6e5a83f4439edc5dc85dffd8863d0a321fcb4a01375d293`。

## 已核验的统计边界

- 四种配对组合的映射正确；只有 buggy 真命中且 fixed 不报告目标才算配对成功。
- 缺失请求或响应保留全计划 buggy／配对分母，不增加成功数。
- 即使有一个 `reported=False` 的 target review，运行失败或 parsed 弃答仍是 unknown，不作为修复目标的正确拒报。
- metadata=ok 仅说明运行层状态，不自动产生 `reported=False`。完成但未裁决、明确 `reported=None` 均不进入已裁决 fix 分母。
- 只有完成且存在明确 target review 的 false 结论才构成该修复目标上的 quiet 结果；这不证明整个项目无漏洞。
- 一个源输入对应多个不同目标时，可以复用请求；目标数正常增加，唯一项目／项目族及调用数不因此增加。
- 同一请求中的显式根因组机械合并；冲突裁决拒绝。未裁决 finding 保持 unresolved，不因未匹配 GT 被记作 false。
- 零分母仍为 `None`／N/A，包括无候选、无已裁决 fixed 目标，以及 buggy-only 样本的配对指标。
- 两组 buggy 与 fixed 的逐目标差值只在双方该方向均已裁决时给数值；unknown 不被转换为 false。

合成检查覆盖：四种组合、缺请求、失败、解析弃答、未裁决及显式未知、共享输入、多 finding 根因去重、去重冲突、原有 family 拆分检查、新增 case/request split 检查、新增共享 input 跨 family 拆分检查、重复请求 ID、null/空组、非法组类型、组间差值及 buggy-only。

## 解释限制与未改动项

1. 本脚本消费已冻结的资格与裁决，不能证明配对源码真实、规则成立、同名 family 已正确归并或 target review 的语义判断正确。近重复代码未共用 input ID 时，仍需要上游项目族审查。
2. 同一输入上的多个 case 必须已是不同独立目标。聚合器不会根据 case 文本自动发现重复漏洞；分母的根因唯一性仍需评估侧保证。
3. candidate precision 目前统计 final requests 内所有保存的 finding，包括非 completed artifact 中如果仍存在的 finding。这可以作为全候选层口径，但不能直接解释为已完成正式报告层的精确率；本次没有更改这个预先存在的计数范围。
4. 两组的 fix 已裁决分母可能因失败或未知而不同。报告必须同时展示全计划覆盖率和共同已裁决目标的逐项差值，不能只凭条件比例下降宣称减少误报。
5. 成本中的 `calls` 是传入 raw 字典中的请求 artifact 数，覆盖 probe／开发等已有 artifact；它不自动展开一次请求内部的传输重试。真实尝试次数、重试和失败原因需结合运行日志另报。
6. 缺省根因组被保留为独立 finding，只防止错误合并，并不保证语义去重已完成。人工或辅助评审仍须提供有依据的共同根因映射。

## 复现

```sh
UV_CACHE_DIR=/private/tmp/authorization-obligations-uv-cache uv run --offline --no-sync python experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/evaluation/aggregate-review/check_synthetic.py --output experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/evaluation/aggregate-review/synthetic-check.reproduction.v1.json
```

初次检查结果保存在同目录 `synthetic-check.v1.json`，复核保存在 `synthetic-check.recheck.v1.json`。结果采用只追加的创建方式；再次核验时须通过 `--output` 指定尚不存在的结果路径，不能覆盖既有记录。测试 fixture 只在内存构造，所有 ID 均有 synthetic 前缀，不会混入真实研究分母。
