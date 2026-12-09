# 实验 155 · 七个项目的接收入口对照

从 registry_version 236 对应的历史输入中选择未进入 149/152 Taint 调优队列的项目，排除同协议和共享输入文件字节的项目；每项目按固定种子的任务 ID 哈希选择一项。为了实际检验 Taint，在默认 Decider 已暂缓的入口上重建同版中性任务包。训练队列、项目及源码排重规则在模型运行前冻结。旧的静态分析、Decider 和人工审查曾覆盖这些项目；这个对照只在当前 Taint 调优的项目层面分离。[选样与摘要](manifest.json) · [重建程序](packets.cjs)

7 份源码包全部得到有效初判，4 项排除，3 项有未决业务效果，无确认报警。152 的逐效果二审没有触发，两个版本的最终报警均为 0。正常端到端模式在此前的 Decider 分流就已暂缓这 7 项。单独送入 Taint 的对照与正常管线两者不能合并计数。

先前 127 的独立逐案审查中，5 个入口有直接排除依据，Holograph 的一个入口有条件，ApolloXBscVault 的一个入口仍应保留复核。本组没有已确认的家族阳性，也没有新的真阳性或假阳性报警；Precision 和 Recall 均无可估计的分母。5 个有排除依据的对照均未产生报警。这组对照不能检验 152 在新项目上去掉 FP 并保留 TP 的能力。[冻结的既有评审映射](reference.json) · [新回执结果](results.json)

```sh
UV_CACHE_DIR=/private/tmp/uv-cache node experiments/155-receiver-project-controls/packets.cjs verify
uv run --offline python experiments/155-receiver-project-controls/trial155.py verify | diff - experiments/155-receiver-project-controls/results.json
```
