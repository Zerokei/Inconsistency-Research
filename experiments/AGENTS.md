# 实验约定

## 接手实验

- 从[实验索引](README.md)打开指定编号，核对该次运行的 manifest。持续运行的实验先读当前 CONTINUE，按需查 README 和运行记录。实验 09 从索引的“实验 09 的有效入口”进入已收尾的运行。
- 一次性审计或回放可以用 REPORT 和 manifest 交接。先从报告确认问题、结论和限制，再从清单核对输入版本、样本和预算。索引直接链接报告即可。
- 从漏报立项或拟新增 Detector 时，在[家族台账](../misc/planning/detector-families.md)写明授权问题、最近的已有 Detector、未命中的原因和本轮选择，并在本次 manifest 或接续说明链接该条目。

## 研究与计数

- 使用 Decider 分流的 Detector，在构造请求时核对本次授权判断所需的证据。登记源码已有但漏取的调用边、函数或 modifier，由静态分析或 Task Builder 补取；摘录被截断时调整取证范围；原始材料缺失时按数据集约定补录同版本可核实的源码或中性上下文。已知缺口影响分流判断的候选单列为待补证，修复后重新组包、由 Decider 分流。Taint 接收按家族规则正常放行的候选。若所需证据已经交付却仍误排，复核 Decider 判据。此约定用于后续研发，历史路由按冻结版本回放。
- Scanner 的 Detector 选版支持“大类 / 子类”。共用授权问题和语义层的大类可包含多个分别评测的 Detector。子类各自保留版本、命中证据、目标集和误报裁决。新增分组在 [coverage-versions.json](../misc/dataset-workbench/coverage-versions.json) 登记连续的子列，大类覆盖按根因去重。已发布的[越权经济操作 V1](238-economic-taint-budget-replay/v1/RELEASE.md)包含第三方直接扣款、代扣指令授权、权益增记。
- 所有家族的新 Taint 终审统一使用[共用输出预算入口](_shared/README.md#taint-budget)。从 `src.detection.taint_budget` 读取 `MAX_OUTPUT_TOKENS`，在冻结请求和记录 SHA-256 前调用 `prepare_request`，派发前用 `check_request` 校验。新批次即使从旧实验复制输入或请求，也从共享配置取预算。历史复现及显式预算对照按各自冻结的 manifest 运行。以原始回执的 `incomplete_details.reason` 记录截断，终审裁决留空。
- ③ 直接扣款的 IR 开发线采用静态取证、Taint 终审。静态层交付每个候选效果的主体、数量、源码片段、初判理由与证据局限；有候选的入口全部交给 Taint。最终裁决定为有效 Taint 回执中的 `confirmed`、`refuted` 或 `unresolved`，缺少回执时记录运行状态并保持裁决为空。[开发入口](222-debit-taint-handoff/REPORT.md)
- 同一授权模板审查直接扣款、代扣指令和权益增记时，新请求在生成任务 ID 前用 [共用 Task Builder](231-taint-function-declarations/REPORT.md) 附上可见函数的编译器声明。按来源文件及字节位置绑定 kind、isConstructor、visibility；历史请求使用其原证据版本。

- 若授权判断卡在特定链上时点的实例状态，先查案例已登记的 [storage 快照](../misc/dataset-workbench/STORAGE_SNAPSHOT_SPEC.md)。使用时冻结具体文件、哈希与观察时点，区分“只给源码”和“另给历史状态”两种输入。缺失的槽保持未知，避免从 GT 所述结果反推模型输入。
- 同目录的 `execution_observation` 表示所引执行已经观察到的结果。显式使用时应标明“含历史执行证据”，只交付该次观察的作用域和关系，不向待测模型发送复盘、截图或 GT。冻结统计中执行观察与实际槽值快照分别计数。
- 对未匹配 GT 的报警使用[原始报告优先的快速裁决](../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md#未匹配报警的快速裁决)。留存逐根因的 FP 理由，供后续 prompt 和系统复盘使用。
- 已保存的输入、提示词、响应、评估、失败与哈希保持冻结。新数据、模型设置或研究定义另存版本，并明确其与历史运行的关系。
- 新实验使用 `datasets/manifest.json` 的固定快照，记录样本身份、目录成员关系、manifest/source 哈希、模型与提示词版本、评估协议和运行预算。扫描、回归与计分统一从[数据集入口](../datasets/cohorts/current.json)取得清单，按 `included` 选择根因与案例内 finding，从登记的项目审计范围读取源码。排除项只留理由与历史记录。
- 漏洞检测实验在 manifest 固定评估单位、目标集合和去重规则，各工具共用同一口径。以定位漏洞入口为目标的 Detector E2E 按入口计分。同一入口报对任一经核实的权限控制漏洞就算一次命中，摘要、逐案裁决与版本对照都使用这一标准。以独立 finding 为评估单位的研究按其冻结清单去重。详见[评估计数规范](../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md#评估统计的计数口径)。
- 评估 Detector 对指定家族的检出效果时，按[家族报警裁决](../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md#detector-家族报警裁决)逐根因区分 `TP`、`Other_TP` 和 `FP`。主表并列报告三项及 `FN`、待裁决数和家族 Precision、Recall；`Other_TP` 单列，两个指标均不计入。复核家族外报警时记录所匹配的 GT 或同版本原始资料。
- 隔离检测与评估信息：不得把标签、复核报告或已知答案传入待测输入；开发时已知结论的案例不得声称为盲测样本。
- 项目级检测评测按独立于 finding 的资料冻结审计范围。Code4rena 使用审计提交与当期公开范围，链上项目使用指定历史区块可核实的生产部署与源码。记录范围来源、版本、文件清单与指纹，各工具使用同一范围。Scanner 从项目根通过 `--audit-scope` 接收生产路径，沿导入补足依赖，由 Detector 自行选入口。只有登记组件、局部源码或缺少范围依据时，单列为组件级评测或范围待补。GT 的函数和合约名用于事后匹配。
- 从已验证历史构建准备新一版部署范围时，先用 Scanner 的 `deployment-scope` 解析构造阶段的直接创建关系。归档生成的范围、依赖段和 `provenance.json`，让所有 Detector 和基线共用。接口参数或可写地址只表明可能的接收方；陈述某一历史时点的实际实例时，另核对同一时点的配置或部署记录。
- 一个项目场景可能涉及多份独立验证的部署构建。使用 `project-scope` 生成共同生产清单，按原编译配置分析同一份范围。独立的链、互斥版本分别建场景。项目使用的第三方组件依原审边界登记角色。同一根因在多个配置下被检出时按根因去重。[历史部署适配与对照](291-project-audit-scope/REPORT.md)
- 源码可编译与检测范围就绪分别核查。对展平输入，运行前盘点原始文件段，确认生产目标/必要依赖/测试辅助的用途；不要让目录中的全部合约默认成为目标。事后发现范围缺口时保存新范围版本及全部旧报告，统一投影所有工具和所有报告状态；不得把范围投影冒称清理后重新检测。
- 新输入若含 `source_files[].target_scope`，必须将其中仅依赖段的精确字节绑定和目标角色传入识别该字段的运行器，不能在bundle/plan转换时静默忽略。仅依赖段参与编译与生产调用上下文，不能独立触发检测或模型请求。普通源码的范围字段显式为null；存在未核查mock/test路径时先拒绝派发。
- 复用结果前核对请求身份和输出完整性，保留失败、拒绝、弃权及评估分歧。没有测量的指标不作为实验结论。
- 研究裁决只写入对应实验，不自动修改 `datasets/ac_categories.json` 的用户分类。具体案例分析应遵守本实验定义，不套用过时分类来强迫结论。
- 实验专用代码、提示词、测试与结果随实验保存，共享代码位于 `_shared/`。

## 验证与交接

- 从漏报立项或新增的 Detector完成验证时，在原条目链接报告，记录合法对照、与旧版重叠及净新增覆盖、新增误报和归组决定。分别注明开发样本与留出项目的结果，未测项显式标记。
- 复盘或交接时，若发现可用于论文的新机制、反例或能改变既有主张的结果，更新[论文 idea 台账](../misc/writing/paper-ideas.md)。在原条目补入支持或反驳它的冻结证据和适用边界；只有新的研究命题才另立条目。常规进度留在实验记录。
- 在本实验的入口说明只读核验的方法及其覆盖范围。若仅能读取已存报告、逐项比对清单哈希，写明这一限制。会写回清单、矩阵或结果的命令标为“重建”，复算冻结产物时在独立副本中进行。
- 根目录的 `uv run --offline python experiments/_shared/verify.py` 只读核验历史 checkpoint 和实验 05–09。根目录 `uv run --offline pytest -q` 默认收集 [testpaths](../pyproject.toml) 指定的测试。其余实验使用本实验的定向检查，交接时记录实际核验了什么。
- 实验交付或状态变化时更新索引中该编号的一行。还有待办的，在实验接续说明中记录已完成工作、未决问题和下一步入口。只有活跃研究线、结论或下一步变化时才更新[根接续页](../CONTINUE.md)，历史叙述可收入 [misc/planning/history/](../misc/planning/history/)。
- 交接时检查复现所需材料是否已随提交或归档保存。仍只在工作区的，注明实验编号、依赖及恢复位置。
