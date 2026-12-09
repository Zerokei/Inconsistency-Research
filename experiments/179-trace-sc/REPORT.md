# TRACE 对 19 个已知 GT 的问题入口回放

在 registry_version 237 的 19 个开发 GT 上，TRACE 单合约模式报出了 **7/19 个 GT（36.8%）** 的问题函数。21 个入口中报出 **8/21（38.1%）**。#21 的两个入口都命中。所有命中均为同一条未受权限控制的状态写入告警。两次独立回放的 21 个候选状态、已执行作业的返回结果与绑定函数一致。

| 主回放结果 | GT | 入口 | 具体原因 |
|---|---:|---:|---|
| 问题函数报警 | 7 | 8 | #9 Curves、#20 AISPACE、#21 AurumNodePool（两个入口）、#37 Rikkei、#39 HPAY、#59 EtherCartel、#65 EAI。均已按合约与函数签名核对实际采用的 CFG，输出类别与 GT 的写入效果相符。 |
| 进入判定并返回 Secure | 4 | 5 | #3 Basin（两个升级入口）、#46 LEVUSDC、#51 UERII、#123 Spartan。五次最终状态都是 access_checked=false，且写入、转账、低级调用和自毁标记全为 false。 |
| 候选提取时遗漏 | 6 | 6 | #27 cERC20、#91 landNFT、#99 Maia、#105 Maple、#110 Munchables、#155 Vader。六份源码各有同名无函数体声明，提取器按简单函数名丢弃实现；#91 的两个 mint 连参数类型都不同。 |
| 已入选，编译失败，返回 unknown | 2 | 2 | #85 Gondi 登记的目标文件需要外部依赖和其他源单元，快照缺少完整 import closure。#167 Vader V2 从首条 pragma 选到 0.8.0，而同一展平文件的其他段要求 0.8.9。 |
| 合计 | 19 | 21 | 每个根因至少一个问题入口报警计入第一行。 |

## 分析范围和含义

19 份完整问题源码共生成 1,353 个按文件和简单函数名区分的候选作业。已在生成后对照冻结清单，执行其中对应 15 个问题入口的全部作业，逐项核对原始 .res 与实际使用的 Slither CFG。名单和评估资料没有传入候选提取器或判定器。#46 的 CFG 标为 LevErc20，是继承自 CurveSwap 的同一实现。#91 使用登记的 Minter 可读重建。未裁决其他函数，也没有加入干净负例，因此本实验只给出这批正例的入口和 GT 命中率。

5 个 Secure 入口的源码中，Basin 把升级操作交给内部函数，LEVUSDC 调用 safeApprove，UERII 调用内部 _mint，Spartan 把权益变更委派给 BondVault。运行时并未将这些入口标为已通过调用者鉴权。未能触发风险动作与候选提取阶段的 6 次遗漏是两种不同的限制。八条命中只给出通用写入风险，没有输出对具体对象拥有决定权的主体。仅凭这个结果无法判断加入主体与对象推断能增加多少覆盖。

#167 的独立诊断保留原始源码字节和 TRACE 判定，仅在 PATH 中强制使用 0.8.9。编译成功，绑定继承自 BasePoolV2 的 VaderPoolV2.rescue(IERC20)，最终返回 Secure，风险动作标记全为 false。该次运行不计入主回放的编译成功数。

另在 #65 用原版 main.py -sc 跑完整文件的全部四个候选。首次启动时环境管理器覆盖了编译器路径，四次编译均失败。修正环境路径后，原版命令对问题入口给出与两次定向回放一致的告警。两次命令的日志均已保存。

## 复核与复现

[冻结输入、源码哈希、依赖和预算](manifest.json) · [原版候选及第一次结果](results.json) · [第二次判定标记与独立对照](verification.json) · [回放脚本](replay.py) · [TRACE 上游](https://github.com/BugmakerCC/Trace/tree/4260215b5330293db7739d9fadeecf014ef97816)

使用上游 4260215 的单合约 SensFuncExtract 和 StaticAnalysis。每个候选作业的 Solidity 文件都与登记的整份源码逐字节一致。运行器只隔离作业、记录 CFG 和判定返回值，并在上游遍历确实进入无限循环时终止作业；本轮没有触发该保护。为适配 macOS arm64，每个作业直接调用与上游所选版本一致的官方 macOS 编译器，均已按发布清单校验 SHA-256。检测不需要模型及 API。

只读核验可在仓库根目录运行 `uv run --offline python experiments/179-trace-sc/verify.py`，校验固定输入和已保存的回放结果。重新运行需要清单中的上游提交和编译环境。将上游 src 设为 PYTHONPATH，使用 `uv run --offline python experiments/179-trace-sc/replay.py NEW_WORK_DIR NEW_RESULTS_JSON TRACE_VENV`。工作目录须尚未存在；使用新的输出路径保留冻结结果。TRACE_VENV 中需包含清单列出的 Slither 与 solc-select 工具，以及按 solc-select 标准布局预装的官方编译器。
