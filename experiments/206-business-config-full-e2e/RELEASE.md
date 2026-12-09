# ⑥-B 业务配置地址写入 · 正式版 206

Scanner 选用实验 206。该 Detector 检查未经授权的调用者能否写入业务配置地址，以及后续业务路径是否以读回的地址为外部调用目标。代币转账中仅作为收款人传入的地址属于范围外。[形式化定义](../195-business-callee-gt-scope/DEFINITION.md)

## 版本与核验

| 环节 | 仓库入口 |
|---|---|
| 静态候选与类型化 AST | [204 的 analyze](../204-fixed-slot-call-targets/detector.cjs)；[206 项目编译前端](projects.cjs) |
| owner 证明、初始化归并、SMT 与 Decider 分流 | [全库编排](frontend.py)、[冻结配置与组件哈希](manifest.json) |
| Decider 与 Taint | [206 批次入口](batch206.py)、[197 终审提示词](../197-taint-authorization-evidence/prompt.txt)、[200 请求恢复](../200-taint-orphan-recovery/manifest.json) |
| E2E 评估 | [逐阶段候选数](funnel.json)、[逐入口裁决](adjudications.json)、[按根因评分](scores.json)、[冻结文件 SHA-256](evaluation-lock.json) |

在仓库根目录运行 `uv run --offline python experiments/206-business-config-full-e2e/funnel206.py`，可用已有裁决重建 191 和 206 的各阶段数量并比对冻结结果。评估锁的 SHA-256 为 `3b55c07d638397d4c7d1070e111d8b1868650cf494019a473f1c2a485dc96b8f`。

## 定版依据

全库 E2E 使用 registry_version 237 的 117 个案例。按实验 195 的 25 个家族目标，206 命中 25 项，独立 FP 为 2 项，Precision 为 25/27（92.6%），Recall 为 25/25（100%）。191 同口径命中 21 项，独立 FP 同为 2 项。#15、#50、#88、#113 均在预定入口取得有效终审报警。这是已知案例上的回测，未单独测量留出集性能。[完整评测](REPORT.md)

静态前端产出 172 个候选入口。owner 证明排除 69 个，初始化归并 8 个，剩余 95 个进入 SMT。9 个直送 Taint，86 个进入 Decider，其中 32 个放行、54 个排除。Taint 审阅 41 个入口，确认 39 个、否定 1 个、证据未决 1 个。39 条报警经复核分为 27 条家族命中、8 条其他已登记命中、3 条误报、1 条原审库外，分别对应 25、7、2、1 个根因。

投影到 registry_version 247 的 Scanner 矩阵后，32 个已登记命中中有 28 个与原有选定版重叠。新增 #9 Curves、#37 Rikkei、#39 HPAY、#59 EtherCartel，联合覆盖从 109/171 升至 113/171。矩阵按案例与 finding 身份对应，同一根因的多个入口只计一次。
