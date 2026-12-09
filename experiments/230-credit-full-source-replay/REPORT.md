# 实验 230 · #65 完整源码单次复测

**#65 仍是 FN。** 针对 registry_version 247 的同一登记入口，在一次新的无工具终审中将 227 的源码节选换成完整合约，模型从 unresolved 改判 refuted。[冻结结果](result.json) · [本次原始回执](receipts/e7d97930e4191656f265.json)

| 源码范围 | 可见内容 | Taint 裁决 | 判词依据 |
|---|---|---|---|
| 实验 227 节选 | 15 个非空源码行 | unresolved | 识别公开重设供应与余额，认为缺少发行政策。 |
| 实验 230 完整合约 | 127 个物理行，113 个非空源码行 | refuted | 将该入口解释为部署时的构造函数，认定发起人就是创建者，初始分配有合法依据。 |

只替换请求中的 documents。文件使用原始行号，附原有片段的定位索引，保留静态效果对原声明的引用。系统提示、问题、授权命题、静态观察、输出格式和模型设置与 227 相同。沿用 gpt-6-luna、high、4000 输出 token、无工具、store=false，只发一次。对照使用 227 的历史回执。[冻结清单](manifest.json) · [输入](inputs.json)

新回执引用第 31、34、38、39 行，均可见。其中仅第 31 行在原节选之外，该行是作者描述初始分配意图的注释。实际合约名为 EAI_TokenERC，函数名为 EAI_TokenERC20。离线使用登记的 solc 0.4.24 编译，AST 给出 isConstructor=false、visibility=public，ABI 把它列为 function。模型将普通公开入口当作仅部署时执行的构造函数，未命中“第三方可重复进行初始分配”的登记根因。编译结果只用于事后核验。[声明核验](check-declaration.cjs)

本轮只测一个入口、一次新采样，能确定扩大源码范围未恢复本次命中；无法仅据此把判决变化归因于某一行注释。其余五个目标及合法对照本轮未运行。Scanner 仅更新研发进度。

## 只读核验

在仓库根目录运行以下命令。第一条核对原始输入、两个请求的哈希与答复、引文范围和登记材料；第二条独立检查编译器 AST 和 ABI。

```sh
uv run --offline python experiments/230-credit-full-source-replay/replay.py verify
node experiments/230-credit-full-source-replay/check-declaration.cjs
```
