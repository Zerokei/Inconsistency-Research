# ACTaint 单 case 检测接续

更新：2026-10-29。

用户本轮目标“针对某一 case 完成一次检测”已完成。结果入口：[20261029T085326Z-detect-807382](runs/20261029T085326Z-detect-807382/README.md)。使用 gpt-6-luna、High、Codex CLI 0.165.0、ChatGPT 订阅通道，原版 ACTaint 先识别 Sink，再执行 Taint，报告公开 owned() 将 msg.sender 写入 owner。检测结束后对照源码和参考说明，根因匹配；未修改分类库。

本次结果是 ACTaint + Luna + Codex harness，不是原论文 GPT-4o 基线。上游文件和提示词内容冻结，但 system 内容经 CLI 替换内置指令，原 user/assistant 内容被合并；temperature/top_p 未应用。每阶段新临时会话，禁用额外指令和工具，事件未观察到工具调用。仍不能认为与裸 API 完全等价。

用户授权最多 4 个 CLI 任务，已用 3 个，均有完成的模型 turn。首轮 20261029T085130Z-detect-bcf649 的 Sink 已返回，但适配器误判了 turn 开始前“Code Mode host 已禁用”的提示，未进入 Taint；修正后第二轮用 2 个任务完成，原失败记录保留。累计 CLI tokens 19,667；内部 HTTP 尝试数、订阅周额度百分比不可观测。未使用独立 API key。

入口为 tools/run_case.py，支持 --mode preflight|detect、--backend api|codex-cli；当前使用 --model gpt-6-luna --reasoning-effort high。完整命令见 README。再次 detect 会消耗额度；本轮已完成，不应为核验而重复推理。输入隔离 4 项、合成 API 传输 3 项、合成 CLI 桥接 3 项检查通过。

环境已准备：本地 macOS arm64 上的 Linux amd64 Docker 镜像，固定 Python/Slither/SDK 完整依赖锁，40 个 Solidity 编译器双哈希和断网静态检查通过。用户选择实验专用匿名 Docker 配置及固定 GitHub 编译器来源。上游提交 02cb5ee9aca44b3a435a19927b1153b0d2cfa32d；数据快照含 120 个 test_cases、50 个排除案例。源码索引含 155 个协议文件、3 个公开复现文件（排除）、2 个重建文件（暂缓）。

冻结状态入口：provenance/manifest.environment-ready.json 为环境完成快照，provenance/manifest.single-case-api-ready.json 为 CLI 接入前快照。每次实跑保存 input/runner 快照、哈希、实际 CLI 输入、事件、回答和传输封装。人工评估只在 evaluation/reviews/，不进入模型输入。

LLM Judge 当前为 [protocol-v5.json](evaluation/protocol-v5.json)，入口 [tools/llm_judge.py](tools/llm_judge.py)，核心 [judge_core.py](tools/judge_core.py)，复核/示例管理 [judge_calibration.py](tools/judge_calibration.py)。按用户要求，strict 是主指标，lenient 为辅助覆盖指标；两者分别完整复用旧 prompt 原文，独立新会话判断同一完整报告 + 编号 finding + GT，不看彼此的当前结论。来源与哈希见 [legacy-reuse-v2.json](evaluation/prompts/legacy-reuse-v2.json)。两套模型匹配仍二选一，不设语义弃权；失败单独记录。v1–v4 协议、旧提示词和历史输入/代码快照保持冻结。

result.json 的 matching_metrics 保留 strict_raw/lenient_raw 和有效 strict/lenient 分数；主 summary 的 known_tp/FN/recall 与 precision 以 strict 为准，lenient 不提供 precision、不改变主 TP，也不跳过额外初筛。matching-disagreements.json 汇总 strict_only、lenient_only、finding_set_difference，保留双方原文证据和理由，不假设两尺度嵌套。review-matches 接收用户对照源码的决定，另存结果与父哈希；原始分数不覆盖，GT 问题保持 unresolved，不改变冻结分母。复核把额外发现改判已知命中时归并根因，避免重复计 TP；反向改判后若尚未初筛，则保留 screening_required。

程序核验报告引文与源码行号，汇总计数。已知 TP/FN 和额外发现分开；额外发现初筛通过后为待复核，不计 TP/FP。用户提交决定文件后，review 命令另存版本并更新额外 TP/FP。否定、非严重、不确定及失败项保留；初筛失败不自动算 FP。

40 项 v5 离线检查通过，覆盖双尺度隔离、两种方向分歧、失败不伪装漏报、源码复核、重分类不重复计数、示例冻结和合成 CLI 全链路；没有新增真实模型调用。最终日志为 results/integration/llm-judge-v5-tests-final.stderr.txt；最新输入包：[prepared.json](evaluation/judge-inputs/20261029T110511Z-prepared-6ef88b/prepared.json)，早期包保留。run 才会调用 Codex 订阅模型，需显式 --max-tasks；通常 3 + strict 未匹配根因数个任务，无自动重试。旧检测任务授权不自动复用，新的 Judge 尚未真实推理。

默认 [calibration-examples-v1.json](evaluation/calibration-examples-v1.json) 为空。明确的源码人工复核可通过 export-examples 导出新版本，后续 prepare --examples 固定文件/版本/SHA-256；所有工具比较统一使用同一库和模型/协议条件，增加示例后另存统一重判结果，不回写历史分数。示例只进评估侧，不进检测输入；不能把模型自判或未解决项自动当作人工确认。完整命令、决定格式和 Mermaid 在 README。

后续若开展更大范围评估：

- 额外发现不改变冻结 GT 或已知 recall 分母；待核项不进入 precision 分子/分母，同时披露全部初筛状态和未裁决数量。尚有未裁决项或评估失败时不把 precision 标为最终结果。
- 确定模型、harness 比较条件及新预算；不凭单例报告总体 recall/precision。
- 逐案预检依赖、根文件和编译入口，不依据漏洞位置挑选输入；不自动补任意版本依赖。
- 明确重建源码范围与依赖补全规则；excluded/fixed 不自动当干净负例。
- 保留失败、格式偏差和额外告警，不修改分类库。本次 Taint 文本缺少 Description: 字段，但原始报告与人工根因匹配记录均已保存。
