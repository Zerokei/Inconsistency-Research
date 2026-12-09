# 实验 119 · 跨合约来源授权的全库 Taint 工作量

**当前规则需要 249 次 Taint 复核。** 全部 99 个源码包产生 374 个接收入口候选，暂缓 125 个，249 份首轮任务通过了原版请求构造器。28 个源码包产生首轮请求。开发集以外的保留率为 69.6%，高于开发集的 58.4%。本次未派发模型请求。[逐项目计数](results.json)

| 扫描范围 | 源码包 | 原始候选 | 首轮请求 | 已暂缓 | 首轮保留率 | 有首轮请求的包 |
|---|---:|---:|---:|---:|---:|---:|
| 原开发集 | 7 | 101 | 59 | 42 | 58.4% | 7 |
| 其余登记范围 | 92 | 273 | 190 | 83 | 69.6% | 21 |
| 全库合计 | 99 | 374 | 249 | 125 | 66.6% | 28 |

负担集中在 Maia DAO（2023-05）44 份、Gro 27 份、Vader V2 24 份和 Spartan 20 份，合计 115/249。71 个零请求包中，65 个没有生成接收入口候选，6 个生成的候选全部暂缓。65 个零候选包中有 54 个仍有调用点待解析。零请求仅说明此实现对已登记源码的分流结果。

225 份首轮任务的理由是未能证明接收端已有充分授权，另有 24 份缺少筛选器所需的带类型入口信息。这两种理由都无法独立说明上游有哪项业务条件会被直调绕过。在包内按接收函数的同一源码声明及签名合并，249 份仍对应 241 组。这个对照只度量继承实现的重复程度。105 份任务带有 TaskBuilder 的证据不完整标记；完整性标记与语义裁决应独立评价。

独立复跑前端，160 个文件均有 AST，其中 117 个取得类型信息，43 个仅能使用语法树。Detector 在 2,096 个不同包内调用点上登记了未解事项，包含已有候选但实例绑定待证的调用点。已构造请求合计 11,520,413 字节，实际推理 token、费用、耗时和端到端 Precision 均待测。加入两份登记重建源码后，landNFT 首轮由 0 变为 1，Carrot 仍为 1，扩展口径共 250 份。[前端计数](ast-health.json) · [重建源码对照](reconstructed.json)

**研发取舍。** 以 249 份作为后续版本的比较基线。新规则若要减少调用次数，应单独统计有证据说明上游对下游效果承担业务职责的入口，以及仍待补充该证据的入口。比较固定复核预算下保留的根因和被延后的根因，并抽查暂缓集合。仅改变 249 份的排序而全部派发，调用次数仍是 249。

## 样本和计数方式

使用 registry 235 的 117 个纳入案例。100 个历史项目标签组成 99 个彼此独立的源码包，Decent 按实验 116 的归档合并两个标签。7 个开发包保留原始输入及顺序，其他包限于同一登记项目和审计范围。登记的 174 份源码中，主计数排除 2 份公开复现和 2 份重建源码，加入开发集已有的 2 份 Gondi 归档，折叠 12 份副本，实际加载 160 份。117 个案例均有生产源码。开发集一处 Decent 副本按同一合约主体折叠，两个文件的导入头有差异。另对加入已登记重建源码的两个包重测。未计入 excluded_cases 和 fixed 合约。[冻结清单](inventory.json) · [重建源码对照](reconstructed.json)

每个包独立运行实验 116 Detector、实验 117 分流和实验 116 TaskBuilder，将首轮结果逐份送入 Taint 的原版请求构造函数作离线校验。分子为成功构造的完整请求数。每个接收入口可以包含多个上游调用点。对 7 个开发包还核对了全部首轮任务 ID、顺序和逐包摘要。本轮只保留项目汇总和摘要，在线请求为 0。归档源码、继承和接口匹配可以支持工作量计数，实际部署实例和根因命中仍需独立评估。[计量程序](measure.cjs) · [Taint 请求校验](verify_packets.py)

## 重建与核验

在仓库根目录运行。需要实验 16、17 的 solc-js 环境。若本地依赖目录中 solc-0-8-1-exact 缺少 soljson.js，可按实验 17 的清单验证其 environment/solcjs-exact/0.8.1/soljson.js，再将相同字节补回 environment/solcjs/node_modules/solc-0-8-1-exact/soljson.js。本次使用的编译器归档 SHA-256 为 f77f141e5fed9594b28342e2c630ac6d48f2a724e4383a457881acd7fa62b1cf。[编译器归档清单](../17-generic-expansion-validation/environment/solc-0.8.1-exact-v1.json)

```sh
uv run --offline python experiments/119-source-authorization-workload/build_inventory.py --verify
node experiments/119-source-authorization-workload/measure.cjs | diff - experiments/119-source-authorization-workload/results.json
node experiments/119-source-authorization-workload/measure.cjs --with-reconstructed | diff - experiments/119-source-authorization-workload/reconstructed.json
node experiments/119-source-authorization-workload/ast_health.cjs | diff - experiments/119-source-authorization-workload/ast-health.json
```
