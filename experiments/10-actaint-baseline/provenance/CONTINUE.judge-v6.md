# ACTaint 与 Judge v6 接续

更新：2026-10-29。

当前实现入口：[tools/llm_judge_v6.py](tools/llm_judge_v6.py)，协议 [evaluation/protocol-v6.json](evaluation/protocol-v6.json)。用户确定 Judge 为 GPT-6 Astra High，经现有 Codex 订阅通道运行；本轮只完成实现、离线检查与新输入准备，没有新增真实 Judge 推理，也没有确认该账号的 Astra 可用性。真实运行仍要求显式任务上限。

v6 主分支逐条 GT 直接匹配完整原报告，strict/lenient 独立新会话；抽取不再是 recall 的前置门槛。另一分支提取原子主张、去重、与已知命中对齐，再筛查未匹配根因的源码真实性及严重危害。known recall、额外发现、precision 分别保存完成状态。抽取失败/遗漏不变成检测器 FN；混合根因或归属待定阻止额外发现最终计数。跨 GT 原文引文重叠另作计数冲突。

人工结案通过 resolve-disagreements，绑定双方当前有效判断 digest；只复核一侧不会结案。review-matches 保留 raw 结果并另存人工有效结论；review-findings 可补漏、拆分和修复对齐，旧人审/筛查不转移到身份改变的新 finding。所有人审入口显式要求 review_type=human，无暗中推理。

默认 calibration-v2-empty。新库要求来源 case/project/split/source SHA/token fingerprint，拒绝同案、同项目和源码重合；只有预先单独分配的 calibration split、最新明确人工复核可导出，test 结果禁止导出。参考卡从独立原漏洞报告和冻结源码核实，当前单例卡明确标 agent_source_review，不冒充用户或专家人审；未提供卡则显式标 summary_only。GT/卡只进匹配，不进检测、抽取或额外发现筛查。

每阶段增加 JSON Schema，经 --output-schema 提供给 CLI，保留本地引用、行号与语义不变量检查。独立临时会话禁用工具、记忆、搜索、项目指令和子代理；请求/回答/schema/哈希/事件/错误/可观测usage保存。默认每任务300秒，500000输入字符，无自动重试或截断。Codex harness仍是实验条件，不等价裸API。

v1–v5协议、提示词、代码、prepared输入和裁决保持冻结。旧入口 tools/llm_judge.py 仍为v5；此前说明备份在 provenance/README.judge-v5.md 与 provenance/CONTINUE.judge-v5.md。新prepare目录与验证信息见manifest.evaluation；离线校准计划 evaluation/calibration-plan-v1.json 尚未执行，不宣称语义准确率。

ACTaint检测结果保持不变：runs/20261029T085326Z-detect-807382，gpt-6-luna High + Codex CLI0.165.0，原版Sink/Taint报告公开owned()无权限重写owner；事后源码/参考根因匹配。首轮适配失败保留；检测累计3个CLI任务/19667 tokens，没有新增检测调用。该单例不是GPT-4o原论文复现，也不能推算总体检测效果。

环境仍为本地macOS arm64上的linux/amd64 Docker，40个Solidity编译器双哈希与断网合成静态检查已通过。固定数据快照120测试案例/50排除，检测只用登记源码；缺依赖、多文件入口和重建源码范围仍需在批量前确定。不要把excluded或未经验证fixed当干净负例，不修改用户分类库。

下一步：先按README检查v6离线结果，再用明确任务预算做真实单case Judge并人工核对；之后按校准计划分项目构建独立人工配对集，测错误给分/漏分与一致性。正式批量检测需要另行确定依赖补全、样本范围和额度，不复用旧检测任务授权。
