# ACTaint 与 Judge v9 接续

更新：2026-10-30。

## 当前入口

已按用户“执行 Judge，最多 5 次”的独立预算完成 [v9 单 case 实跑](evaluation/judge-runs/20261030T005422Z-v9-judge-d8cf28/README.md)：Astra High + Codex 订阅通道实际使用 4 个 CLI 任务，strict/lenient 均命中 `owned()` 无权限覆盖 owner；TP=1、FN=0、FP=0，无额外发现或待裁决分歧。使用 [新冻结输入](evaluation/judge-inputs/20261030T005247Z-v9-prepared-6a9ce4/prepared.json)，未重跑 detector；本单例结果不推算总体检测效果。当前 120 条参考的 synthetic reader/source-binding/snapshot 检查全部 ready，见 [审计记录](results/integration/20261030-judge-pilot-readiness/reference-audit.json)，不等于批量检测或编译覆盖。

当前 reader 实现为 [tools/llm_judge_v9.py](tools/llm_judge_v9.py)，协议为 [evaluation/protocol-v9.json](evaluation/protocol-v9.json)。v9 读取 metadata v3，入口 Judge 索引仅保留 id/description，sources 仅保留 path/sha256/line_count。完整源码明细与原来源记录封装在 source-records.json；完整参考仍保存 locations、qualifications、evidence 和审核。reader 验证路径、manifest SHA-256/bytes 与 inline/detail 一致性后恢复完整参考，实际模型投影与评分规则保持不变。170 案 v3 迁移记录见[事务](../../misc/dataset-workbench/metadata-layout-runs/20261029-v3/applied.json)。

此前元数据迁移阶段，既有单 case 检测结果生成了独立的 [v9 冻结输入](evaluation/judge-inputs/20261029T154334Z-v9-prepared-408f4d/prepared.json)，仓库外 portable verify 通过。当时 120 条参考的合成 reader/snapshot 往返检查通过，119 ready、1 withheld；119 条准入参考的完整模型投影与迁移前逐值一致。该阶段未调用 Judge 模型、detector 或 PoC。全仓 228 项检查与 9 项 v9 定向检查通过；reader 检查不代表批量检测/编译覆盖。

以下 v8/v7 记录均为冻结历史快照。v1–v8 的代码、helpers、协议、prepared 输入、结果与裁决保持原样。

此前针对既有单 case 检测结果离线生成 [v8 冻结输入](evaluation/judge-inputs/20261029T151647Z-v8-prepared-9da0d8/prepared.json)，GT ready；从仓库外运行其 portable runner 验证通过。**没有调用 Judge 模型或启动新的 detector**。该次 v8 全量 reader 检查覆盖 120 条参考，112 ready、8 withheld；这是使用登记源码的合成输入/快照往返验证，不代表批量检测或编译，见[检查记录](../../misc/dataset-workbench/metadata-layout-runs/20261029-v2/reader-checks.json)。

Judge v7 [tools/llm_judge_v7.py](tools/llm_judge_v7.py) 及 [protocol-v7.json](evaluation/protocol-v7.json) 保持原样。v7 直接读取内嵌 `case.json.evaluation_reference`；其冻结包和以下已有结果只按原版 v7 reader 验证，不转换为 v8。

当前历史 v7 冻结包为 [evaluation/judge-inputs/20261029T130309Z-v7-prepared-c8be3a](evaluation/judge-inputs/20261029T130309Z-v7-prepared-c8be3a/prepared.json)，离线验证记录见 [llm-judge-v7-verification-final.json](results/integration/llm-judge-v7-verification-final.json)。v7 可离开仓库运行打包的 runner/helper 验证；portable run/review 都要显式指定冻结包之外的 `--output`。v6 prepared、报告、裁决及输入保存在 [v6 归档说明](provenance/CONTINUE.judge-v6.md)、[v6 README](provenance/README.judge-v6.md) 与 [v6 manifest](provenance/manifest.judge-v6.json)。

模型只接收白名单事实参考；审核者、状态、哈希、分类、expected score 和 registry 不进 prompt。calibration 仅向 strict/lenient match 传递 rubric、报告文字、参考文字、decision、explanation、源码引文和可选 ID，去除审核者及来源哈希。normalize 只看报告；align 仅可使用此前匹配的 reference IDs 和报告引文；screen 只看未匹配主张、检测源码和中性上下文。align 的 ID/引文是前序运行输出，不包含 canonical GT 描述或其他 GT 事实。

GT readiness 按 `case.json` references 与程序侧完整 registry 核验。`ready` 时运行全部既定流程；`partial` 时只匹配准入子集，`ready_subset_metrics` 单独显示，整个案例 known recall、precision 为空，并暂停额外漏洞流程；withheld 项不计 FN、FP 或 extra。全部 withheld 时不调用模型。人工复核不能绕过 readiness，partial 仅可复核已有匹配与分歧，不得用 findings 修订恢复 extra/precision 指标。

## 验证状态与范围

v8 新增 7 项定向检查：紧凑 metadata capture、evidence projection 不变、inline 与详情不一致时拒绝、manifest 资产哈希不符时拒绝、删除可变数据集后用打包 helper 离线重建快照、portable prepared runner 自包含 verify，以及宿主 v7/v8 runner 的默认输出兼容。其后完成上述既有单 case 离线 prepare 和 120 条 reader 审核；所有这些检查均不构成模型表现评估。

历史自动检查记录为 33 项 v7、65 项 v6、47 项旧宿主测试；当时 adapter smoke 覆盖 120 个参考输入，其中 106 个可准入、14 个 withheld。120 条 smoke 使用合成 reader 校验 adapter/快照逻辑，**不是对 120 个案例运行 ACTaint，也不代表编译覆盖**。ACTaint 目前仅真实检测过一个 case，详见 [运行记录](runs/20261029T085326Z-detect-807382/README.md)。这些历史实现/离线验证阶段没有真实 Judge 推理；当前单例实跑见顶部。

独立人工配对校准计划 [calibration-plan-v1.json](evaluation/calibration-plan-v1.json) 尚未执行；本次自动判定不作为人工校准。后续 Judge 实跑需单独、明确的任务预算，本次最多 5 次的授权仅用于已完成的单例；不能用离线测试数据推断模型判定准确率。

## ACTaint 现状

检测器沿用上游固定版本和 `GPT-6 Luna High + Codex` 单 case 试跑，没有改写历史输入/结果。后续批量前还需逐案记录编译入口、依赖闭包和失败类型；fixed、excluded、重建源码不作为自动干净负例。具体环境、固定编译器和数据限制见 [实验 README](README.md)。

单 case 检测结果、实现、运行环境及其证据保持历史版本；v9 只为新 metadata 增加版本化读取支持，不重写 v1–v8 的文件、历史 prepared 输入和结果。
