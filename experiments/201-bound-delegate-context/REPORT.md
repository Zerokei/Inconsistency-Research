# 公开子步骤的历史实例上下文复测

针对实验 87 的 Phoenix #78 原候选，固定模型、提示词与输出预算，检验登记的历史配置及目标实现能否补足授权判断的上下文。取 Polygon 40,067,322 区块末的池配置。该区块紧邻事件区块 40,067,323。当前已核对历史池代理的 getter 转发、物理槽与库字节码。

**结果**　原候选在实验 87 为 `unresolved`，本次为 `confirmed`。按原入口及所报根因计，单案由 0/1 变为 1/1。模型指出直接入口允许调用者触发使用池资产的交易，绕过父流程的付款、结算或身份约束。输出仍归池；证据支持未经授权的交易决定权，未测损失。全库选定版及其指标沿用 86。[本次回执](receipts/c62863035724a8dc1d97.json) · [原回执](../87-output-budget-replay/receipts/c62863035724a8dc1d97.json)

**数据证据**　区块末原始 getter 经池代理转入登记的池实现，返回同区块代理第 14 槽的地址。两个归档服务的 getter 读数相符。Sourcify 将目标识别为 UniSwapRouter。使用 solc 0.5.16 与优化 200 次重新编译池源码和库源码，各自的可执行部分均与同区块部署相同；目标的完整历史 runtime 与 Sourcify 归档的链上字节码逐字相等。登记的七个库文件段为生产依赖。复测输入采用 registry 245 的区块末绑定。其后独立核对事件交易前状态，槽值与两份代码也一致，物理读数登记于 registry 246；247 标注库段仅作上下文。三种身份见[实例绑定](../../datasets/test_cases/dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/description/assets/instance-bindings.json)、[代理转发记录](../../datasets/test_cases/dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/description/assets/getter-trace.json)、[交易前快照](../../datasets/test_cases/dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/description/assets/storage-snapshots/pre-tx-40067323-r1.json)。

**实验控制**　选择已知历史候选与快照，调用点由编译器 AST 定位。Task Builder 按来源实例、继承字段声明、目标及槽值装配代码。它保留动态分派，在 600 行增量预算内完整提供目标编译单元。原任务 400 行未变，增加目标文件去注释与空行后的 415 行及绑定语义。模型、提示词、结构化输出和 16,000 输出 token 上限与 87 一致。单轮无工具，耗时 26.8 秒，输入 12,017 tokens，输出 2,720 tokens。未向模型发送 GT、旧裁决、历史交易轨迹或执行结果。[实验清单](manifest.json) · [实际输入](inputs.json)

**裁决限制**　16 个引用行号均在任务包内。回执格式只支持行号，671 与 674 在两个文件中均出现，按授权说明对应池文件。回执所说“部署配置未提供”过宽，目标库绑定已提供；具体路由的可用性、余额及 allowance 仍取决于运行状态。该单案同时增加绑定与库源码，不能估计任一因素的独立贡献。

**离线核验**　下列命令分别重编译核对历史字节码、重新组装冻结输入。共享 Task Builder 的 `--storage-snapshot` 和 `--from-instance` 选项也可直接消费冻结的任务及清单。使用 registry 247 和同一区块末快照从该入口生成的任务包与本次冻结输入逐字相同。

```sh
node experiments/201-bound-delegate-context/verify_runtime.cjs
uv run --offline python experiments/201-bound-delegate-context/replay.py verify
```
