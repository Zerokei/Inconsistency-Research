# E3 未授权权益增记 V2

2026-11-27 定版，评测使用 registry_version 247。E3 从公开可变入口追踪可使余额、份额或支出额度增加的效果，并核对发起人决定受益人和数量的授权依据。V2 能识别内部调用把来源设为零地址的发行分支，能为文件级函数生成上下文，也能将同一累计余额的归属与配置证据附入任务。终审沿用实验 233 的提示。[实现与证据指纹](release.json) · [全库差分评测](../REPORT.md)

| 冻结指标 | 结果 |
|---|---:|
| 生产范围内枚举的公开可变入口 | 3,360 |
| 候选入口 | 513（V1 为 510） |
| 有效终审入口 / 模型报警入口 | 30 / 17 |
| 去重 TP / FP / Other_TP / FN | 9 / 2 / 0 / 0 |
| 已审范围根因 Precision | 9/11（81.8%） |
| 预设 E3 目标 Recall | 9/9（100%） |

九个登记根因为 #11、#27、#35、#46、#51、#65、#91、#99、#168。相对 Scanner 先前的 E3 版本，#11 TSURUWrapper、#35 BGeoToken、#168 PoolTogether Vault 增加了三个原未覆盖根因，联合覆盖从 127/171 升至 130/171，剩余 41 个。[逐入口计分](../results.json)

30 份有效终审包括本批 20 份新回执、4 份请求逐字节相同的历史回执，以及 6 份仅输出预算不同的历史裁决。INIT 的 3 条报警与 PoolTogether 的 5 条报警分别归并成 1 个误报根因。全库另有 480 个未变入口缺少适用回执，3 个入口未成功组包。全候选 Precision 和留出项目 Recall 尚无测量。[误报裁决](../alarm-evidence.md)

在仓库根目录执行以下命令，可只读核验实现、输入、回执指纹以及冻结评分。

```sh
shasum -a 256 -c experiments/248-economic-credit-corpus/v2/files.sha256
uv run --offline python experiments/248-economic-credit-corpus/score.py verify
```
