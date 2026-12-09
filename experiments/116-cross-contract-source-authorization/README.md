# 实验 116 · 跨合约来源授权 Detector

按[设计 v2](../../misc/planning/cross-contract-public-substep-v2.md)实现离线 Detector、TaskBuilder 及单任务 Taint。开发集采用 registry 235。开发目标来自实验 115；选材已知 GT，结构筛选和组装只接收中性源码，不读取评估映射。[运行配置](manifest.json) · [源码清单](inventory.json)

## 离线结果

本次 registry 235 开发集有 7 个项目、23 份源码，生成 101 份中性任务及对应 Taint 请求。11/11 匹配指定生产边，11/11 的包实际交付接收入口及调用点，11/11 覆盖评估端登记的必要源码位置。#13 和 #115 的其他上下文有预算截断。接口与 selector 推定匹配保留实例待证标识。真实模型调用数为零，语义 Precision、Recall 和实际净新增覆盖待测。[逐项结果](structural-results.json) · [冻结构建摘要](build-summary.json.gz) · [请求摘要](prepared-requests.json)

## 运行入口

在仓库根目录运行以下命令。构建只使用本机已归档的 Solidity 编译器，以新目录输出摘要。带上 `--packets` 会同时保存可独立复核的中性任务。可用 `--project` 选择清单中的项目。摘要使用原路径供评估，Taint 只接收 packets 下的一个文件。

```sh
node experiments/116-cross-contract-source-authorization/build.cjs --packets --out /tmp/xcc116-build
```

Taint 的 prepare 生成带严格输出 schema 的原始请求。run 通过仓库已有 Responses API 传输层调用 manifest 指定的模型。verify 只读取同一请求摘要的已有回执并校验。将下列命令中的 TASK 替换为实际任务标识。

```sh
uv run --offline python experiments/116-cross-contract-source-authorization/taint.py prepare /tmp/xcc116-build/packets/TASK.json
uv run --offline python experiments/116-cross-contract-source-authorization/taint.py run /tmp/xcc116-build/packets/TASK.json --run-dir /tmp/xcc116-model
uv run --offline python experiments/116-cross-contract-source-authorization/taint.py verify /tmp/xcc116-build/packets/TASK.json --run-dir /tmp/xcc116-model
```

每份回执绑定模型、提示词、schema 及任务正文的完整请求摘要。缺回执、请求不匹配、截断、无效结果均无法产生确认。有效回执中的“确认”还须由评估端对照 GT 根因、业务对象及效果裁决。客户端关闭工具调用及响应存储，真实派发需要模型访问权限。

## 各层职责

- [Detector](detector.cjs) 从 Solidity 源码抽取候选生产边，为未解析项单独留痕。候选数量不等于漏洞数量。
- [TaskBuilder](task-builder.cjs) 按接收入口组装中性源码，给调用点、调用函数、祖先及依赖片段建立可核验引用。包内标明证据的完整、部分、缺失及预算截断。
- [Taint](taint.py) 生成请求、派发、保存及回放裁决。检查任务身份、效果字段和证据引用。确认项须引用本包内的接收入口和至少一处生产调用点。程序校验只能约束引用及结构，模型仍可能作出错误的语义判断。

## 定向检查

```sh
node --test experiments/116-cross-contract-source-authorization/*.test.cjs experiments/116-cross-contract-source-authorization/test_pipeline.cjs
uv run --offline pytest -q experiments/116-cross-contract-source-authorization/test_taint.py
uv run --offline python experiments/116-cross-contract-source-authorization/verify_coverage.py /tmp/xcc116-build/summary.json
```

覆盖核验分三层：接收签名与生产调用点匹配、任务确实包含入口及调用点、该任务的已交付片段包含本 GT 独立登记的必要源码位置。第三项衡量已知证据的交付情况；条件的业务语义、绑定是否成立及修复是否保留合法路径，仍由 Taint 复核并另行计分。结构识别可保留未证实实例的接口匹配，包中记录解析依据；部署事实依赖外部配置时需明确条件。输出目录必须是新目录。
