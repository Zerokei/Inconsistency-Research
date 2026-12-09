# Graph-only authorization recovery pilot

阶段三：一次新的、无工具的 GPT-6-Astra / Medium 会话，仅接收通用图分析指令与既有 `semantic-graph.json`。不传案例编号、报告、修复、本对话、`facts.json` 或独立源码文件。图保持原样，包含 1518 个节点、2430 条边及嵌入的源码证据和注释。

`evaluation/criteria.json` 在调用前保存，不进入恢复模型上下文。分别评估候选规则恢复、目标问题识别、图关系证据及不确定性。评估者已知目标，完整图保留项目身份及源码片段，因此这不是盲审、去源码消融或图关系贡献的对照实验。

已完成：模型在 R7-D 恢复目标候选规则，在 AC1 给出对应 Ethena M-01 的代理退出路径，保留管理员例外、业务意图与执行可行性不确定性。目标路径中的 18 处关键图关系已核对；原始输出其余规则及 AC2 未全面验证。详见 `results/assessment.md`、`results/assessment.json` 和 `results/raw/graph-002.txt`。

运行使用现有 ChatGPT 订阅 CLI `0.163.0-alpha.10.2`，空临时目录，禁用项目指令、工具、技能描述、记忆、插件和多代理。模型输入为完整原始 JSON，无筛选、无重命名、无压缩。为容纳完整图，显式设置模型目录所列的 872000 token 上下文与 820000 自动压缩阈值；压缩事件会使本轮隔离检查失败。实际服务端接受情况以原始事件和使用量为准。

首次请求 `graph-001` 在推理前被 CLI 的单条输入 1,048,576 字符限制拦截，只有 thread.started，没有 turn.started、使用量或模型输出；原始错误保留。仅做 JSON 无损去空白仍有 1,065,985 字符，未发起该方案的调用。随后准备 `graph-002`：把原始 JSON 在换行处分成两段，第一段附在通用基础指令之后，第二段放在用户输入中；去掉传输标签后逐字拼接等于原文件。模型只在新会话中分析一次完整数据，两段之间没有模型响应。新基础上下文与用户文本、两者哈希和切分位置均保留。这是传输修正，不是根据检测结果重跑。

```sh
uv run --offline python experiments/06-graph-authorization/tools/run_once.py --prepare-only
uv run --offline python experiments/06-graph-authorization/tools/run_multipart.py --prepare-only
uv run --offline python experiments/06-graph-authorization/tools/run_multipart.py
uv run --offline python experiments/06-graph-authorization/tools/verify.py
```

第一条命令复核原始单段请求的准备；它对应的运行记录已失败并冻结，不得覆盖。后两条运行入口对应两段传输；校验命令不调用模型。完整输入快照在 `inputs/`，通用指令在 `src/prompts/graph_authorization_v1.py`，请求在 `requests/`，原始输出/事件/运行参数在 `results/raw/`。保留失败和拒绝，不自动重跑或筛选答案。状态及下一条命令见 `CONTINUE.md`。

实际完成的推理耗时 183.85 秒，输入 466137、输出 6057 tokens，输入体量约为实验 05 源码调用的 9.78 倍。当前完整 JSON 编码未降低模型输入成本；不是受控质量比较。运行没有工具调用或压缩事件，三条配置提示原样保留。
