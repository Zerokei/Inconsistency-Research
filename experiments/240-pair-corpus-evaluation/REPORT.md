# 240 · 权限参照函数对的全库评测

**以实验 229 的八个按键语义目标为分母，Recall 为 75.0%（6/8），家族 Precision 为 66.7%（6/9）。** registry_version 249 的 117 个纳入案例共有 191 条 finding，归并成 171 个根因。该分母包含两项超出冻结规则形态的语义邻例。[两项 FN 的范围复核](scope-review.md) 说明严格规则子集的分母。按仓库的独立 finding 口径有 6 TP、3 FP、0 Other_TP、2 FN，待裁决 0。[计分](scores.json) · [目标范围](../229-pair-gt-census/REPORT.md) · [计数规范](../../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md#detector-家族报警裁决)

| 同一批 8 个目标 | 冻结 V1 | V1 加代办持有人分支 |
|---|---:|---:|
| 静态有向函数对 | 17 | 25 |
| 终审任务 / 报警 | 17 / 7 | 20 / 10 |
| 独立目标 TP / FP / FN | 4 / 3 / 4 | 6 / 3 / 2 |
| 家族 Recall | 4/8，50.0% | 6/8，75.0% |
| 家族 Precision | 4/7，57.1% | 6/9，66.7% |
| 每条报警的 Precision | 4/7，57.1% | 7/10，70.0% |

Ethena 的 withdraw 与 redeem 是两条正确报警，共同命中 M-01。按根因计两者只贡献一次 TP。三个 FP 沿用 228 的独立配置义务裁决，分别涉及核心路由替换、策略上限与转换器设置。广义函数对定义还包括不按键的配置槽，共有 18 个目标，按这一口径召回 6/18（33.3%）。以整个数据集计，单个 Detector 覆盖 6/171（3.5%）。[完整任务与逐项根因映射](reviews.json) · [历史 FP 裁决](../228-pair-reportability/REPORT.md)

## 命中与漏报

| GT | 本次产生报告的入口 | 结果 |
|---|---|---|
| #7 Centrifuge | mint | TP |
| #53 Land | 无 | 语义目标 FN。公开漏洞入口 _burn 已入选 V1 的 A，后续未配到合格 B。burn、burnFrom 是外围入口。 |
| #76 ReaperVaultV2 | 无 | FN。withdraw、redeem 在 A 阶段均未入选。GT 缺少代办 allowance 检查，持有人策略分支以已识别的代办授权为选取证据；两条入口还记录了不支持的循环。 |
| #82 Ethena | withdraw、redeem | TP，同一 M-01 |
| #89 INIT | updateOrder | TP |
| #94 LensHandles | approve | TP |
| #97 Maia | manage | TP |
| #171 yAxis | addStrategy | TP；同一根因中的 removeStrategy 未报告 |

两个语义目标都在能生成类型 AST 的输入中。Land 在配对阶段落选，ReaperVaultV2 在选 A 时落选。静态队列中还有同案其他入口及不同谓词，其入队不能算作报告目标根因。扩展分支本轮的新增命中都来自已知的两个开发项目，全库其余项目没有产生新的扩展终审任务。[每份输入](per-input.json) · [A 阶段证据](seeds.json.gz) · [B 阶段证据](candidates.json.gz)

## 运行与可分析范围

两个分支均按相同的 113 份去重生产源码输入评测，保留登记的文件、SHA 和依赖段目标范围。旧分支有 343 个运行合约、3,734 个入口，形成原 17 对。扩展分支在其中 93 份（对应 96 个纳入案例）取得完整类型 AST，检查 3,003 个入口，其中 591 个标记至少一项路径分析限制。其余 20 份输入（21 个案例）的类型 AST 不完整，未生成扩展结果。113 份输入均保留在端到端统计范围。受此限制的输入仍保留旧分支结果，其中 Maia、Wildcat、yAxis 共贡献 7 个旧函数对。[输入清单](manifest.json) · [旧版重跑核对](v1-replay.json)

新分支在 Ethena 与 LensHandles 两份输入上形成 8 对，以同一 A、策略和持有人合并成 3 项。每项均用 239 的 Task Builder 重建请求，并逐字节核对原请求和回执身份。V1 核对了 235 的有向队列、228 的 17 个请求与原始回执。共 20 项均有有效裁决，本轮新增模型请求为 0。冻结 V1 使用当时的 8,000 输出上限，扩展分支为 20,000；二者均为 228 的提示及 gpt-6-luna / high。未测统一预算下重新采样的波动。结论适用于当前归档全库，未在独立的新项目集上测量泛化效果。

从仓库根目录运行以下命令，可只读核对两个分支的历史回执、重建扩展请求并复算所有汇总。将静态流程输出到独立新目录，可复跑 113 份输入。实验材料在本工作区的实验目录与上述依赖路径。

```sh
uv run --offline python experiments/228-pair-reportability/review.py verify
uv run --offline python experiments/240-pair-corpus-evaluation/score.py
```
