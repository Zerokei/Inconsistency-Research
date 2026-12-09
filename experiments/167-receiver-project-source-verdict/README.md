# 实验 167 · RabbitHole 补源后，默认 Decider 暂缓了已知阳性

对 166 补源后产生的唯一入口，向默认 Decider 实际提交一次冻结请求。返回 `compliant`（0.548），`concern`（0.354），模型另报 confidence 0.397。完整包按默认 apply 配置进入 defer，实际 Taint 请求为 0。[预算与请求哈希](manifest.json) · [原始回执](decider-receipts/xcc116-13b5983ba0e6741c2ca4a593.json) · [分流核验](verdict.json)

RabbitHole 已恢复静态候选，漏失发生在 Decider。另一个已知阳性 TrustPad 在静态阶段仍为零候选。两项目注册输入以及 RabbitHole 补源后的配对诊断均为 0 TP、2 FN，端到端 Recall 0/2。没有阳性报警，Precision 无分母。这两个历史项目的结果此前已知，本轮未引入新的盲测项目。

原运行器在收到有效回执后触发了封包比较断言。原因是它将暂缓包与追加了声明注释的 Taint 包直接比较。只读核验器重建实际默认分流，核验预登记请求的 SHA-256 和原始回执，并将 38 条实际 Decider 证据按 149 的规则追加注释后，与冻结的 39 条 Taint 包逐字比对。保留原运行器，没有重新请求模型。[只读核验实现](verify-deferred.cjs)

```sh
UV_CACHE_DIR=/private/tmp/uv-cache node experiments/167-receiver-project-source-verdict/verify-deferred.cjs | diff - experiments/167-receiver-project-source-verdict/verdict.json
```
