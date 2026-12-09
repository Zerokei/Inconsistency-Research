# 实验 46 接续

实验已经完成，不要重跑 24 个模型回合，也不要覆盖 run-v1/run-v1.1 的请求、事件流、响应、恢复记录或人工裁决。

当前冻结结果：

- `gpt-6-luna / high` J-only 24/24 回合完成；
- finding 严格 TP 5、FN 9，recall 35.71%；
- 10 条合法对照 TN 8、FP 0、弃权 2；
- 24 项整体预期结果匹配 13/24；
- 451,828 input、27,206 output、20,207 reasoning output tokens；
- S/H 没有启动，工具事件为 0，语义重试为 0。

两条 v1 回合已经开始并完成，但旧 runner 把无工具宿主诊断误判为 fatal；输出从完整事件流无损恢复。v1.1 只执行剩余 22 项，任何已开始回合都没有重采样。原 metadata 不改写。

后验归因不改变主分母：18 项包已足够判断，匹配 13/18；Gondi M-10、Malt M-05、Spartan M-03 暴露通用 semantic contrast closure 缺口；Gondi H-03、P404、Vader M-21 属于登记源码或项目政策证据上限。

若继续，应另开新实验实现以下通用关系闭包：

1. 角色 subtype 在正常路径中的消费对照；
2. 跨入口/跨交易的状态生产者与消费者；
3. 权重、快照等敏感状态的最终业务效果消费者。

上述三条漏报只能作为开发诊断；泛化评估必须另选未用于规则设计的案例。不要通过强迫模型对源码/政策上限案例下漏洞结论来提高 recall。

入口：

- `results/RESULTS.md`
- `results/execution-summary-v1.json`
- `results/evaluation-summary-v1.json`
- `evaluation/adjudication-v1.json`
- `results/raw/run-v1/` 与 `results/raw/run-v1.1/`

