# ⑥-B 业务配置地址写入首次端到端验证

registry_version 237，四个已知开发项目。五个静态入口均取得完整的模型裁决，报出三个问题入口，按登记根因核对为 **3 TP、0 Other_TP、0 FP、1 FN、0 待裁决**。本开发集入口 Precision 为 3/3，目标 Recall 为 3/4。四例各有一个登记入口，按入口与按 GT 去重的召回相同。[得分与哈希](scores.json) · [逐条模型裁决](results.json) · [独立根因复核](adjudications.json)

| 案例 | 公开入口 | 源码终审 | 核对结论 |
|---|---|---|---|
| #9 Curves | setCurves | confirmed | TP，任意替换费用分配所用账本 |
| #37 Rikkei | setOracleData | confirmed | TP，任意决定指定资产的价格源 |
| #39 HPAY | setToken | confirmed | TP，任意替换质押与奖励资产，影响后续存取；回答未展开旧余额的跨资产兑付条件 |
| #39 HPAY 同合约对照 | setTaxAddresses | refuted | 真实权限对照，识别 DEFAULT_ADMIN_ROLE 强制限制 |
| #59 EtherCartel | DrugDealer | refuted | FN，模型误认普通公开函数为构造函数；固定 0.4.18 的 AST 给出 isConstructor=false |

## 流程与复现

从实验 180 的四份登记源码和指定生产合约重新编译，运行⑥-B 静态选择，按源码 SHA、生产实例、公开入口和行号归并字段。全部五个入口均送审，包括带角色检查的同合约对照。每项任务携带入口、声明、写入与使用位置，附生产合约和继承实现源码、直接引用的外部声明及编译指令。注释被剥离；GT 标签、静态分流结果、漏洞报告和评估意见仅用于输出后的核对。更远的外部实现和历史部署状态超出本轮证据范围。[输入](inputs.json) · [源清单与预算](manifest.json)

沿用实验 86 的中文授权审阅提示和 gpt-6-luna high，零工具，每项一个请求。输出上限选为 8,000 tokens，以容纳完整继承上下文。五份原始回执、请求 SHA 和引用行均保留。评估逐项核对被授权主体、写入对象与业务效果。四项均为开发目标，单个同合约对照不能估计未见项目的误报率。

在仓库根目录执行以下只读核验。第一条会重新编译并重建任务，与冻结输入逐字节比对，再验证请求和原始模型回执。第二条核对登记证据、根因裁决、指标和回执哈希。

```sh
uv run --offline python experiments/181-business-config-e2e/e2e.py verify
uv run --offline python experiments/181-business-config-e2e/score_business.py
```

首次联机审阅使用同一入口的 `run` 子命令。它复用匹配请求的现有回执，失败和不完整回答保留原状。针对本轮漏报的统一编译器证据复测见[实验 182](../182-business-config-compiler-facts/REPORT.md)。
