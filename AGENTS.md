# Codex 工作约定

本仓库研究智能合约授权约束与代码实现的不一致。沟通和研究说明默认用中文，代码标识、来源名称及原始引文保留原文。

## 目录与入口

- 根目录的业务目录为 `datasets/`、`experiments/`、`misc/` 和 [Scanner/](Scanner/README.md)。定稿 Detector 的独立运行入口在 `Scanner/`，历史实验和回执按原位置冻结。
- 当前案例数、GT 和 fixed 数量查[数据清单](datasets/manifest.json)，引用时注明 `registry_version`。正式案例按 `test_cases/`、`excluded_cases/` 分目录，新扩充且待人工复核的材料单独保存在 [pending_review/](datasets/pending_review/README.md)，手工分类在 `datasets/ac_categories.json`。修改数据前读[数据维护约定](datasets/AGENTS.md)。
- [数据集入口](datasets/cohorts/current.json)指定当前操作级越权清单及其指纹，按清单的 `included` 取样。排除项登记具体理由后归档，后续扫描、回归和计分只使用纳入项。已冻结实验保留各自样本范围。
- 继续当前研究从[根接续页](CONTINUE.md)进入；用户指定实验时直接查[实验索引](experiments/README.md)。先读[实验约定](experiments/AGENTS.md)和目标目录内适用的说明。引用历史实验的样本、分母或结果时，使用该次冻结的清单和报告。
- `experiments/<编号-名称>/` 保存实验专用材料，`experiments/_shared/` 保存共享实现与测试。`misc/` 保存文献、写作、环境和规划记录；[接续归档](misc/planning/history/)供追溯。
- 项目技能只在 `.agents/skills/` 维护。漏洞报告按需使用 `ac-vuln-report` 或 `defi-hack-report`；日常代码和目录维护不触发漏洞分析。

## 研究约束

- Scanner 的问题形式化定义、设计原则、四阶段流程与逐环节规则统一维护在[授权规则总表](Scanner/AUTHORIZATION-RULES.md)。每次修改 Scanner 实现、决定、依据、启用模式或范围边界，须同步核对并更新该唯一总表，写清设计口径、实际支持和验证边界，保持实现与形式化定义一致。[Solidity 映射示例附录](Scanner/AUTHORIZATION-GRAPH.md#solidity-语义如何映射到图)
- 修复 FN 或 FP 前，先说明调用方能作出哪项决定、影响谁的权益、哪项主责依据应当覆盖它，再定位缺失的证据。用不同写法的真实案例和语义反例双向验收，已审项目用于回归，泛化另用实现血缘隔离的留出项目验证。
- 在语义先行模式中，对已委托给 Decider 的业务语义只采用该命题的回执。静态层恢复操作数、角色、成功路径及数据依赖。有效否定终止该解释，缺证据记抽取未完成；构图还须绑定 caller 对具体决定的影响。[职责与回执规则](Scanner/AUTHORIZATION-RULES.md#语义怎样进入图)
- 新实验从数据集的固定版本清单选样，记录 manifest 和源码 SHA-256、稳定样本身份及筛选条件。案例所属目录决定纳入或排除；排除、缺源码及尚未验证的 fixed 合约不能直接当作干净负例。
- 检测输入只包含协议约定的源码与中性上下文；标签、复核结论和漏洞报告属于评估信息，不混入待测输入。
- Scanner 以同一项目、同一审计场景为单位。分别核验部署源码和编译设置，再把属于该场景的生产组件放入所有 Detector 共用的审计范围。跨链部署和互斥版本保留独立场景，实例指向另按部署证据登记。[项目范围入口](Scanner/README.md#按项目组织多份部署源码)
- 开发 Scanner、Detector 或复核案例时，若源码无法确定实例指向，而用户在讨论中说明了具体关系，当次主动按[从讨论补录实例关系](datasets/AGENTS.md#从讨论补录实例关系)写入对应数据集案例并读回核验。用户无需另行要求保存。区分适用于某个部署场景的条件与特定历史时点已经证实的事实。
- 用户授权本仓库当前所有 Detector 实验按各自实验清单指定的模型和预算，将开源合约源码、中性证据包和检测提示词批量发送至 OpenRouter Decisions 或 OpenAI Responses，回执保存在本地。同一范围内可直接执行并复用有效回执，无需逐案向用户确认。实验 256 允许补跑最多 10 次分流和 71 次正常终审，逐请求核对缓存，只送正常放行的入口。
- 历史实验的提示词、请求、响应、裁决、失败和哈希保持冻结。新数据、模型或研究定义另存版本；研究结论不自动回写用户分类库。
- 用户指出值得写入论文的观察时，当次记入[论文 idea 台账](misc/writing/paper-ideas.md)。按研究命题归并，区分实验观察、机制解释与待验证的外推；论文笔记只用于研究和写作，不进入检测输入。
- 从未覆盖 GT 立项或拟新增 Detector 时，按[Detector 归类与研发记录](misc/planning/detector-families.md)登记与已有家族的关系，验证后在同一条目追加结论。分组可以待定。
- Detector 立项、开始评测、阶段结果、阻塞、解除阻塞和定版时，使用本地 checkpoint 记录阶段和已完成数量。[Scanner 私有站点](misc/dataset-workbench/scanner/README.md)展示 GT 覆盖矩阵和已选定 Detector 的冻结评测，发布时沿用同一 Site 并核对部署成功。
- 默认由主代理直接完成实验工作。只有需要逐案审查一百多个案例（如匹配 GT、核对源码证据或复核检测结果）时，才分批委派给 sub-agents。仅运行脚本（即使覆盖全库）或确认十项以内的问题，均由主代理直接完成。
- 批量委派时默认设置 `model="gpt-6.2-sol"`、`reasoning_effort="xhigh"`，使用独立上下文（`fork_turns="none"`）。可独立核查的案例按批并行，每批返回样本 ID、证据位置和判断，主代理汇总并复核分歧。待测 Detector 的模型由实验 manifest 指定。
- 新实验使用下一个未占用编号，问题、数据、模型/提示词、评估方式及运行预算写入 manifest。实验专用逻辑留在实验内，共享逻辑才放入 `_shared/`。
- 定稿后的工具改动从 `Scanner/` 进入。规则、提示词、模型或预算变化时更新选版和指纹，在移植验收中记录新旧差异。论文指标引用对应的冻结评测。
- 准备新一轮项目扫描时，先按项目、审计提交或部署时点核对[项目输入索引](datasets/scanner_inputs/r405/projects/index.json)。已有匹配项从 `misc/dataset-workbench/project_inputs.py scan` 运行，继承登记的全部生产范围、依赖和编译器。一次项目有多次审计时分别计分；复现旧实验继续使用该次冻结输入。

## 开发与验证

- 所有 Python 代码都通过 `uv run` 执行。共享模块在根目录运行：`PYTHONPATH=experiments/_shared uv run --offline python -m src.<module>`。
- 改动后运行相关定向检查；共享接口、依赖或全局配置变更运行 `uv run --offline pytest -q`。纯说明修改检查路径和内容，不为此启动推理或重复全量实验核验。
- `uv run --offline python experiments/_shared/verify.py` 只读核验历史 checkpoint 和实验 05–09，可用 `--experiment 05` 等参数选择。其他实验按各自入口核验。根目录 pytest 的默认范围见 [testpaths](pyproject.toml)。
- 数据分类、网页预览和线上发布按 `datasets/AGENTS.md` 执行；工具在 `misc/dataset-workbench/`，只有用户明确要求发布时才部署。
