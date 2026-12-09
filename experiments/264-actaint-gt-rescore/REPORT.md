# ACTaint 冻结报告在当前 GT 上的覆盖

实验 11 的 ACTaint 报告命中 **83 / 171 个独立根因（48.54%）**。使用 `registry_version 254`，117 个纳入案例、191 条案例级 GT 全部完成二元裁决。按案例级记录计，101 条命中、90 条未命中。合并同根记录后，83 项命中、88 项未命中。

| 根因覆盖 | 数量 |
| --- | ---: |
| Scanner 和 ACTaint 均命中 | 78 |
| 仅 Scanner 命中 | 54 |
| 仅 ACTaint 命中 | 5 |
| 双方均未命中 | 34 |

Scanner 的 12 个选定 Detector 按现有冻结评测联合覆盖 132 / 171 个根因。当前 GT 与其 registry 247 矩阵逐一核对了登记身份、描述和同根分组。仅 ACTaint 命中的五项为 #20 AISPACE、#21 AurumNodePool、#23 Chainge Finance、#85 Gondi H-01 和 #155 Vader M-11。

## 与旧 GT 的变化

旧版结案时（registry 197）按案例级 GT 计为 100 / 176。当前清单保留其中 173 条，另 3 条已随案例排除。保留的 100 条命中和 73 条未命中均与旧标记一致。18 条新增 GT 中，Vader M-17 命中，其余 17 条未命中。

Vader M-17 的原始报告 B-8 同时指出赎回使用合约持有的 USDV 余额，以及接收人由调用者指定。Maple M-02 同样在历史报告涉及的入口，但 B-4 描述的是超额资金去向，未指出登记 GT 中新贷款人对费用设置的控制，判为未命中。

## 评估口径与核验

- 以 117 个案例在实验 11 的已完成输出为准，共 236 个原始报告块。29 个案例的报告为空。原检测使用 ACTaint 上游 `02cb5ee`、`gpt-6-luna`、high；本轮新增检测和 Judge API 请求均为 0。
- 每条 GT 都核对操作对象、授权关系和根因。相同入口或相似后果本身不足以命中。每个命中可追到本案原始报告块。未命中可附最接近的原始块，说明缺失的判据。
- 案例级按 `case_id / finding_id` 计，矩阵按既有根因 ID 去重。同根案例中任一成员有匹配报告就计一次。已知同源案例的重复报警不增加根因数。
- 本轮只裁决已登记 GT 的检出情况。GT 外报警的 FP 和 Precision 未重新测量。部分 GT 最初由 ACTaint 报警引出，此结果是对已登记集合的回溯覆盖率。

[冻结清单与原始报告指纹](manifest.json) · [191 条裁决、报告块和理由](adjudications.json) · [旧版结案指标](../11-actaint-buggy-batch/results/20261106-actaint-remaining26-final-human-resolution-v1/FINAL-METRICS.json)

在仓库根目录运行 `uv run --offline python experiments/264-actaint-gt-rescore/verify.py`。只读核验包括 registry 快照、原检测源码映射、每案报告包、当前 GT 文本、原报告块位置和矩阵分组。核验从裁决复算覆盖数，语义裁决依据保存在逐项理由中。
