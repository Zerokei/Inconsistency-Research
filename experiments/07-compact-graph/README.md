# 完整语义图的精简编码与独立检测

本实验对既有 Ethena 源码语义图做可逆编码压缩，不按已知漏洞、角色或路径筛选。全部 1518 个节点、2430 条边、90 条 SET/CHECK/EFFECT 事实及 464 条源码证据保留。原图与实验 06 的提示词、原始结果不变。

编码采用短 ID、按类型及字段集合分组的列式表、表内共同属性 defaults，以及按文件/行号共享的精确源码片段。`reader` 说明如何读取，每个记录的证据及所有分支、参数绑定、调用帧、正常返回、回滚、不透明边界均保留。短 ID 不带漏洞结论。`provenance/id-map.json` 只供本地还原/核验，不进入模型输入。完整表示仍保留上游图范围，未新增业务规则或漏洞解释。

检测复用实验 06 的 `GRAPH_AUTHORIZATION_INSTRUCTIONS`、GPT-6-Astra / Medium 与 CLI 配置。在新的空临时目录无工具运行，只提供完整精简图及通用指令；不提供案例编号、报告、修复、对话、既有答案、评估标准或 ID 还原表。仅一次实际检测，不按结果重跑或筛选。图内项目身份、注释及源码仍保留，不能称为严格盲测或排除预训练记忆。

已完成：精简编码、逐字段还原校验、一次独立检测及全部候选复核。实际调用 input_tokens 从 466137 降到 122180，减少 73.79%；同一 o200k_base 离线计数的图文本从 460846 降到 116963，减少 74.62%。新答案再次提出 A1（M-01 目标候选）和 A2（对应此前的 QA 级直接存款限制遗漏），没有额外第三个候选。QA 标签是事后人工评估，不在检测输入内。详见 `results/assessment.md` 和未经修改的 `results/raw/compact-001.txt`。

```sh
uv run --offline python experiments/07-compact-graph/tools/build.py
uv run --offline python experiments/07-compact-graph/tools/run_once.py --prepare-only
uv run --offline python experiments/07-compact-graph/tools/run_once.py
uv run --no-project --with tiktoken==0.9.0 python experiments/07-compact-graph/tools/count_tokens.py
uv run --offline python experiments/07-compact-graph/tools/compare.py
uv run --offline python experiments/07-compact-graph/tools/verify.py
```

token 统计分两种口径：固定 `o200k_base` 的图文本离线计数（不宣称是 GPT-6 原生 tokenizer），以及 CLI 实际返回的完整请求 input_tokens（可与实验 06 对照，包含运行开销）。不能把字符数当 token 数，也不能把两种口径混用。

两条候选中的 42 项关键图关系已核对；没有对 R1–R8 做穷尽形式化证明。结果只支持本案例的编码与候选检测对照；没有做关系边贡献消融、等 token 预算质量对比、多样本评估或 EVM 执行复现。精简后的请求仍约为实验 05 完整源码请求输入的 2.56 倍。
