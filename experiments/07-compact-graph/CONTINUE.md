# 实验 07 接续

读取本文件前先读根目录 CONTINUE.md。

状态：已完成。完整图的短 ID/列式表/源码共享编码；逐字段可逆还原验证；保留全部 90 条事实、1518 节点、2430 边和 464 条证据。共享代码为 `src/analysis/compact_graph.py`，4 项测试通过。未改动原图或实验 06。

compact-001 为一次成功的无工具全新上下文调用。实际输入 122180、输出 4955 tokens，耗时 136.05 秒；相对实验 06 输入减少 73.79%。离线 tiktoken 0.9.0/o200k_base 图文本计数为 460846 → 116963，减少 74.62%，该口径不宣称是原生 GPT-6 tokenizer。

新答案 R6b 恢复限制规则，A1 对应 M-01，A2 对应此前 AC2；两者共 42 项关键关系已核对，没有第三个额外候选。A2 的 QA 定性来自事后已知讨论，未提供给模型；没有报告 M-02。详见 results/assessment.md、assessment.json、trace-review.json 与 raw/compact-001.txt。保留较低政策置信度和未执行条件。

下一条命令：`uv run --offline python experiments/07-compact-graph/tools/verify.py`。只读验证，不调用模型。不需要补跑或重试。新数据/提示词/设置应另建实验 08；不要覆盖成功请求与输出。

不得向检测上下文提供报告、修复、对话、旧结果、评估标准或还原映射；不得按 M-01/AC2 筛选图内容。保留失败或拒绝，不自动重试。原运行配置沿用实验 06，模型 GPT-6-Astra / Medium、872000 上下文、820000 压缩阈值，压缩或工具事件使隔离验收失败。

原图在 docs/analysis/2026-10-19-ethena-source-facts/semantic-graph.json，历史快照在实验 06 inputs/，哈希均为 15ee50aea3ec5b637b22ad5ebfcc6e6d714048b8800a0bc095b09fd21afa4915。精简图哈希 b5d4c946a8676b232e0b694b81d533788b84d163d34a5bc60c4b8ae778588981。restore 所需 provenance/id-map.json 不进入模型上下文；graph 本身包含完整读取格式和所有源码证据。

仍未做去源码/关系消融、稳定性评估或 EVM 复现；上游图是部分源码范围，不是整个文件的完整编译器图。不能因本例的单次结果推断普遍质量提升或已比直接源码更省。
