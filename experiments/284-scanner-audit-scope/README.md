# 实验 284 运行与核对

样本沿用实验 283 保存的独立根因。登记组件清单只用于对照。正式和待复核比赛的原审范围、依赖与恢复说明分别保存在 formal-c4、pending-c4；历史单部署的浏览器验证快照和编译资料保存在 deployments。用各自目录中的准备脚本恢复本地输入后，从仓库根运行以下步骤。

```sh
uv run --offline python experiments/284-scanner-audit-scope/experiment.py init
uv run --offline python experiments/284-scanner-audit-scope/experiment.py lock
uv run --offline python experiments/284-scanner-audit-scope/experiment.py scan
uv run --offline python experiments/284-scanner-audit-scope/receipts.py
PYTHONHASHSEED=0 uv run --offline python experiments/284-scanner-audit-scope/experiment.py replay
uv run --offline python experiments/284-scanner-audit-scope/score.py
uv run --offline python experiments/284-scanner-audit-scope/review_packets.py
uv run --offline python experiments/284-scanner-audit-scope/report.py --final
uv run --offline python experiments/284-scanner-audit-scope/verify.py
```

init 核对冻结版本并准备本地缓存。scan 固定输入指纹后运行发布版 Scanner，报告按实际源文件和构建配置去重。receipts 默认只查询本地回执；加上 `--live` 时按实验清单提交正常放行的历史源码证据，可能产生模型费用。未知上传结果保留 pending 标记。replay 使用同一前端、编译器、模型预算及源码再次运行 CLI，确认输入指纹相同并刷新报告。首次运行保存在 initial 目录。评分优先读取 final 报告，进行中的评测也可从缓存回放已完成的后续模型阶段；技术阶段完成情况依据已生成的 CLI 报告。

score 与 review_packets 在扫描结束后读取 GT、历史逐项裁决以及本轮 reviewed-*.json，只产生评测材料。输出位置或函数名相同用于定位；审核内容须针对同一决策权与受保护操作。源码换行或文件头变化时，用含上下文的唯一逐行匹配核实坐标。若 B2 的类型分析证明生产合约继承了依赖段的入口，声明与宿主须同时有源码锚点，宿主须位于生产段内。缺口与待核项在全分母内保留。

报告默认显示阶段成绩。加上 `--final` 时，所有当前范围必须已有报告，可达的模型请求必须都有回执，已确认报警必须已完成根因核对。没有待收模型回执的 initial 报告也是有效的最终输入。Vader 的 23 文件初始范围作为历史快照保留，正式成绩使用经同提交测试证据复核的 20 份生产文件。[生产范围修正依据](formal-c4/evidence/vader-2021-04-production-v2/scope-correction.json)

BendDAO 与 INIT Capital 的 E2 在 CLI 初跑和复算之间出现过证据数组次序变化。核验逐项检查候选入口、任务指纹及忽略数组次序后的内容，差异记录在 verification.json。仅在排查差异时忽略数组次序；回执始终按完整请求字节匹配。BendDAO 最后两次复算将 Python 的哈希种子固定为 0。
