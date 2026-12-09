# BendDAO：源码事实 → 语义图 → 独立授权检测

已完成：I1 命中 H-07；I2/I3 对应 H-02 及其赎回变体。3 条路径合并为 2 个问题，目前没有明确 FP。详见 `results/assessment.md`。

本实验响应用户对 BendDAO H-07 的三步复验请求。目标编号只用于检测完成后的对照，不进入事实提取器、建图器或检测模型。数据范围是本地冻结的 `2024-07-benddao/source_code/IsolateLogic.sol`，包含全部 6,335 行（JSON 行池保留末尾空行，计为 6,336）、305 个函数声明、251 个实现，以及借款、还款、竞拍、赎回、清算和包内辅助实现。没有按已知漏洞筛选函数。该文件不能代表完整上游协议，尤其不包含调用这些 internal library 函数的外层入口。

步骤 1 使用成功编译的 Solidity 0.8.25 AST，纯程序提取 `inputs/facts.json`。SET 是存储引用/状态变量上的赋值、删除、自增或数组变更；CHECK 包括 require/assert、分支和循环；EFFECT 包括调用、返回、事件和显式不透明的汇编；BINDING 表示局部变量、内存数据的声明或变化。分类不预设权限语义。保留作用域、编译器引用、参数、条件、源码和执行点；未做规则恢复或漏洞标记。

步骤 2 只读取 facts.json，生成 `inputs/semantic-graph.json`。组织符号存储路径、声明/局部绑定、每个调用点独立的实参与形参关系、返回值、带条件的控制流、循环回边和退出边。与 Ethena 的人工整理原型相比，这里使用通用 AST 提取，并保留有限的过程内 CFG；没有声称已完成 SSA、跨过程展开、别名求解或可行性证明。图中明确注明这些边界。

完整图经过两层可逆编码，生成 `inputs/semantic-graph.compact.json` 和模型实际输入 `inputs/semantic-graph.model.json`。第二层合并重复对象字段、长字符串，以及可从端点证据严格重建的边证据。全部节点、边、属性、源码均逐字段还原验证；没有语义筛选。完整源码保留在图内，故结果不能单独证明图关系相对直接读源码的贡献。

步骤 3 使用与 Ethena 实验 06/07 相同的通用授权恢复提示词，GPT-6-Astra / Medium，一次新 `codex exec --ephemeral` 上下文。禁用工具、检索、应用、记忆、skills 和子代理，在临时空目录运行。模型仅收到通用指令和图 JSON；不收到 facts 文件、报告、修复、目标编号、既往输出或本对话。为避开每个文本字段的字符限制，图分为两个连续数据片段，分别放在基础指令的数据区和用户消息中，只有一次推理，没有中间回答。项目原有名称和注释保留，不能排除预训练记忆。

运行方式：

```sh
npm install --prefix /private/tmp/benddao-solc --ignore-scripts --no-audit --no-fund solc@0.8.25
node experiments/08-benddao-graph/tools/compile.cjs
uv run --offline python experiments/08-benddao-graph/tools/build.py facts
uv run --offline python experiments/08-benddao-graph/tools/build.py graph
uv run --offline python experiments/08-benddao-graph/tools/run_once.py --prepare-only
uv run --offline python experiments/08-benddao-graph/tools/verify.py
```

`run_once.py` 不带 `--prepare-only` 会调用模型；已存在有效成功结果时跳过，失败不会自动重试。历史复验只运行 verify，不重新推理。编译器 npm 依赖位于仓库外，不改变项目依赖。原生 Homebrew solc 因缺失旧版 z3 动态库不可用，因此使用版本与冻结配置一致的独立 solc-js。开发期检测到的 builtin require 伪声明 ID 和节点 type 字段问题均在冻结请求前修正，并新增了回归测试；没有根据模型输出修改输入。

离线 token 统计使用 tiktoken 0.9.0 的 o200k_base，属于固定代理统计，不声称是目标模型原生 tokenizer；实际完整请求用量以原始运行 metadata 为准。

最终结论见 `results/assessment.md`，原始输出及事件流在 `results/raw/`。所有额外候选都保留；没有命中本地 GroundTruth 不自动等于 FP。
