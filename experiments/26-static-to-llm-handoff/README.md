# 实验 26：Static-to-LLM Handoff 静态层交付验收

本实验已经完成对后续 Decision API 或 `gpt-6-luna/high` 之前静态层的零模型验收。它把实验 20 的 focus-free 软排序、实验 22 的项目级共享事实库和实验 24 的通用图修复整合为一个模型无关的交付接口。

验收对象不是漏洞结论，而是实际授权事实：入口、主体、调用边界、参数与 caller-context 绑定、guard、状态对象、effect、comparison neighbor、continuation、unresolved 和精确源码引用。所有候选都保留在完整尾部，固定 Top-k 与 Relation Stub 都不再承担不可逆过滤职责。

最终结果为 117/117 项目、6,704/6,704 规范入口、195/195 已知 root trace、1,374/1,374 typed obligations、1,065/1,065 跨边界 obligations、12/12 合法对照及 26/26 反序稳定性通过。严格验收的第一次运行暴露 214 个 call/binding 交付缺口，通用补齐 frame 的全部直接 `call_facts` 后闭合。

冻结协议见 [design/protocol.md](design/protocol.md)，接口结构见 [schema/static-to-llm-handoff-v1.schema.json](schema/static-to-llm-handoff-v1.schema.json)，完整结论见 [REPORT.md](REPORT.md)。本实验不调用模型，不修改数据集、GT、分类、实验 14–25 或网页。
