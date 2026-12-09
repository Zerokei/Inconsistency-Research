# AI 漏洞检测输入表示：文献证据矩阵

## 调研范围

本轮在 4 个广泛检索方向和 7 个定向核验查询中共审阅 196 个搜索结果位次（含重复），最终保留 11 项直接相关的主要研究。只把论文、正式会议页面或作者论文页作为事实来源；综述、厂商文章和二次解读只用于找线索，不进入结论。

证据分为三档：

- **A：直接表示对照**：固定任务、模型和提示，直接比较源码与结构化表示，并报告检测效果；
- **B：系统级间接证据**：静态分析、切片或图参与筛选/验证，但没有完成等 token 的源码–结构对照；
- **C：机制证据**：证明上下文长度、位置或冗余会影响模型，但不是授权漏洞检测实验。

## 主要证据

| 研究 | 证据档 | AI 实际看到什么 | 是否给定目标 | 主要结果 | 对本研究的可用结论 | 不能外推的部分 |
|---|---|---|---|---|---|---|
| [Representation Matters / RepBench](https://arxiv.org/abs/2606.25356) | A | raw source、AST、CFG、PDG 及其组合的文本序列 | 给定目标函数和指定 CWE | 107 个 C/C++ 样本中 raw 为 53.5%，graph-only 为 74.4%，AST+PDG 为 83.2%；graph-only 平均 5,973 tokens，raw 平均 10,767；source+graph 更长且降至 69.4% | 紧凑、任务相关的结构可以比源码更高效；混合输入可能发生上下文稀释 | 不是开放式发现，不是 Solidity，不跨项目推断授权意图，只覆盖五类 CWE |
| [Behavior Tree–Guided Vulnerability Detection](https://arxiv.org/abs/2609.01758) | A | raw Java、AST、紧凑 Behavior Tree | 不给定具体漏洞位置，输出漏洞/CWE | 460 个 Juliet 样本；短样本 raw precision/accuracy 更高，BT recall 更高；长样本 BT 的 F1 由 raw 的 0.59 提升到 0.64，AST 即使 16k 仍有样本放不下 | “结构化”不等于“紧凑”；冗长 AST 可能比源码更差，行为导向结构才有收益 | 单一量化模型、合成数据、Java，未比较跨文件业务语义 |
| [The Impact of Prompt Language and Representation](https://doi.org/10.1109/ACCESS.2025.3649535) | A- | raw、code slice、AST、DFG、PDG、CPG | 标准漏洞检测提示 | 多模型中 CPG 整体最好，GPT 的一个条件下 F1 超过 0.90；AST/DFG/PDG 通常优于 raw/slice | 强模型可能更能利用丰富图结构 | 没有给出足以确定本研究预算的等 token 对照；表示长度和任务难度未被严格配平，因此只作辅助证据 |
| [A Context-Driven Approach for Co-Auditing Smart Contracts](https://arxiv.org/abs/2406.18075) | B+ | 调用图只负责构造 CCL；模型看到目标函数、caller、递归 callee 的 Solidity 源码 | 给定 CAQ 或 CWE 审计问题 | CAQ 条件下 full code 59.24%、CCL 94.02%；CWE 条件下准确率 67.93% 对 96.02%，CCL 显著更好 | 对 Solidity 最直接的证据支持“图导航源码”，而不是“把图本身交给模型” | 使用已知审计问题，未做等 token，对开放式授权发现的适用性未知 |
| [LLMxCPG](https://www.usenix.org/conference/usenixsecurity25/presentation/lekssays) | B | CPG 生成查询和源码 slice；分类模型主要读取切片后的源码 | 训练和查询围绕漏洞模式 | 切片使函数级代码减少 67.84%，项目级减少 90.93%；报告 F1 提升 15%–40% | 图适合作为切片生成器；最终语义证据仍可保持为源码 | 两个模型经过专门微调，训练切片使用标签；不是零样本提示或开放式业务逻辑发现 |
| [Learning to Focus / FocusVul](https://arxiv.org/abs/2505.17460) | B | 学到的敏感区域及依赖/执行流源码上下文 | 训练时使用 commit 标注，推理时不使用 | 相比 full-function fine-tuning，报告分类提升及平均 19.12% FLOPs 降低；最大输入 512 tokens | 信息密度比完整函数更重要，选择器需要单独评价保留率 | 属于微调模型、函数级检测；512-token 结果不能直接决定现代推理模型预算 |
| [GPTScan](https://arxiv.org/abs/2308.03314) | B+ | GPT 读取经过多维过滤的候选函数，识别关键变量/语句；静态分析随后确认 | 给定六类漏洞的 scenario/property | 约 400 项目、3K Solidity 文件；GT recall 超过 70%；静态确认把 647 个 raw candidates 降到 221；使用 4k 而非 16k 上下文 | 对 DeFi 逻辑漏洞，LLM 适合语义识别，静态分析适合候选过滤和结果确认 | 没有 raw-project、结构-only、混合的等预算对照；检测类型规则已预定义 |
| [LLift](https://doi.org/10.1145/3649828) | B | 静态分析给出变量/use 候选；模型按需请求函数定义并多轮分析 | 给定 UBI 候选和精确证明问题 | 300 个 undecided 候选中 precision 50%，样本内报告 recall 100%；平均 2.78 轮、约 7,000 tokens/候选 | 渐进式、按需源码展开可避免一次灌入完整调用闭包 | 单一 UBI 任务、Linux C；无 raw/full-source 同预算基线，召回样本有限 |
| [IRIS](https://proceedings.iclr.cc/paper_files/paper/2025/file/582d4e27fa24168f3af1f4582655034b-Paper-Conference.pdf) | B+ | source/sink 附近 ±5 行源码、路径中间节点摘要；CodeQL 在机器侧生成路径 | 给定 CWE，先推断 source/sink | 120 个平均 300K LOC 的 Java 项目，GPT-4 版本检出 55，CodeQL 为 27；上下文过滤只帮助较强模型，小模型反而变差 | 全仓库图/路径应作为查询系统；模型只看局部代码和压缩路径；模型能力决定结构是否有益 | FDR 仍高；不是开放式漏洞分类，也没有与直接阅读同预算源码比较 |
| [Context Length Alone Hurts LLM Performance](https://aclanthology.org/2025.findings-emnlp.1264/) | C | 正确证据加不同长度的无关上下文 | 证据已完美检索 | 5 个模型、数学/QA/代码任务中，输入增长导致 13.9%–85% 下降；空白、mask、证据移到问题前仍可下降 | 上下文长度本身就是准确率变量，不能只看是否“装得下” | 不是漏洞检测，不能给出 Solidity 的最佳 token 数 |
| [Lost in the End](https://arxiv.org/abs/2502.06898) | C+ | 整文件源码及不同位置的漏洞 | 文件级 XSS、SQLi、路径遍历定位 | 输入大小和漏洞位置显著影响召回；调整块大小使平均 recall 提升超过 37% | 项目越大，直接读全源码越不能作为理所当然的强基线 | 只到单文件和三类 Web 漏洞，未研究调用图或授权语义 |

## 明确排除为“文本结构优于源码”证据的研究

[MANDO-LLM](https://doi.org/10.1145/3765751) 等方法把 LLM tokenizer 的表示送入图神经网络，或用 GNN/异构图分类器学习特征。它们可以证明程序图对学习架构有用，却没有把图序列作为提示交给生成式模型，因此不能用于证明当前 Relation Stub 文本值得送入 AI。

同理，GraphCoder、CODEXGRAPH、RepoDistill 等仓库级系统支持“图用于检索和预算分配”，但其主要任务是代码生成/补全而非漏洞发现，只能作为架构参考，不能作为安全检测效果证据。

## 证据汇总

可以较有把握地成立：

1. 已知目标函数、CWE 或 source–sink 时，紧凑图、切片或调用闭包通常比不筛选源码有效。
2. AST/图若序列化得过于冗长，结构化的优势会消失；“结构完整”并不是目标。
3. Solidity 现有实证更支持“调用图选择相关源码”，而不是把完整调用图或事实库文本化。
4. 静态分析和 LLM 的稳定分工是：机器侧召回/导航/确认，模型侧语义判断。
5. 更长上下文即使没有截断，也可能降低准确率。

尚没有直接证据回答：

1. 在**不提供目标 finding、CWE 或预期授权**时，纯结构是否优于相关 Solidity 源码；
2. 在**相同 token 上限、相同候选和相同证据覆盖**下，源码、结构和混合表示谁更适合跨合约授权漏洞；
3. 完整结构化候选库即使比源码更大，能否通过更小的单次查询和更少的累计模型输入获得净收益；
4. 对主体、caller、affected subject、beneficiary 等地址角色的授权判断，模型是否对显式结构比源码更敏锐。

这些缺口正是当前数据集需要自建对照实验的理由。
