# 实验 232 · #65 编译器声明配对终审

**#65 仍为 FN。** 在 registry_version 247 的同一登记入口上取得一份新的有效回执。实验 230 的完整合约组和本轮带编译器声明的完整合约组均判为 refuted。两次回复均把发起人解释为部署者。[判词及裁决](result.json) · [原始回执](receipts/8402337af87a79dca913.json)

实验 232 使用 231 已冻结的完整源码输入。与 230 逐字段对照，仅新增 observations.compiler_declarations。127 行源码、原文行号、授权命题、系统提示、提问及输出格式相同。编译声明覆盖六个函数，通过来源文件与起始字节唯一指向目标入口。solc 0.4.24 给出的目标属性为 kind=function、isConstructor=false、visibility=public。运行 gpt-6-luna high 一次，无工具、4000 输出 token，无语义重试。[冻结输入](inputs.json) · [实验清单](manifest.json)

回复引用第 31、33、34、38、39 行，均在包内。它正确读出 initialSupply 对总供应量与当前调用者余额的写入，却称该入口是部署时的构造函数，并依据“创建者获得初始权益”排除候选。第 31 行的注释描述创作意图；登记合约 EAI_TokenERC 与函数 EAI_TokenERC20 名称不同，编译器将后者列入运行期 ABI。本轮增加的声明事实没有在判词中得到正确应用。此次仅观察一个入口、一次新采样，无法据此衡量其他入口或模板的总体效果。[编译器与 ABI 核验](../230-credit-full-source-replay/check-declaration.cjs)

## 只读核验

在仓库根目录运行以下命令，校验两组输入及基线回执身份、登记源码和编译器信息、新请求哈希、回执行号与保存的裁决。该命令不发模型请求。

```sh
uv run --offline python experiments/232-credit-declaration-retest/retest.py verify
```
