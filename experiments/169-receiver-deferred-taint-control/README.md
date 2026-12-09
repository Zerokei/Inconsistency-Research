# 实验 169 · 单独送 Taint 能否认出已暂缓的历史阳性

用 167 在见到 Decider 回答前已登记的同一份 RabbitHole 任务与同一 Taint 请求，单独提交一次。gpt-6-luna/high 在 10,000 输出上限内有效完成，未触发补跑。Taint 指出 Receipt 期望由配置的 minter 调用，生产流程通过 QuestFactory，而身份比较在执行时没有拒绝来源不符的请求。对所有权与相关记账的三条确报共用一个授权缺口，与 160 冻结的 Receipt 分支相符。按根因计 1 个条件命中。[预登记](manifest.json) · [模型裁决](verdict.json) · [人工评分](adjudication.json)

默认 apply 的实测仍为 0/2。RabbitHole 补源后的这次隔离对照确认了进入 Taint 后可以识别一项已知分支，TrustPad 在静态阶段没有候选。没有更改路由，未测量其他被暂缓任务如送入 Taint 会产生多少报警，也没有测量新分流策略的精度。[默认链路的真实回执](../167-receiver-project-source-verdict/README.md) · [补源与注册输入配对结果](../166-receiver-project-source-context/README.md)

```sh
uv run --offline python experiments/169-receiver-deferred-taint-control/trial.py verify | diff - experiments/169-receiver-deferred-taint-control/verdict.json
```
