# 实验 248 · E3 权益增记全库差分

registry_version 247。沿用实验 215 的 117 个案例目录、99 个项目、162 个去重源码单元及各自的生产范围。两版均枚举 3,360 个公开可变入口。151 个单元有类型化 AST，8 个仅作依赖，3 个缺少可用 AST。未向链上实例发送请求。[冻结清单](manifest.json) · [逐单元、逐入口差分](comparison.json)

| 静态和组包结果 | 数量 |
|---|---:|
| 旧版候选入口 | 510 |
| 新版候选入口 | 513 |
| 新增 / 消失 | 3 / 0 |
| 新旧完整请求逐字节相同 | 488 |
| 原来已有有效请求，本次请求有变化 | 0 |
| 原来已是候选，本次首次成功组包 | 19 |
| 新旧均在同一任务构造步骤失败 | 3 |

三个新增入口都来自 TSURUWrapper，分别是 onERC1155Received、onERC721Received 和 unwrap。新版能够保留零来源发行分支的内部调用证据。19 个恢复组包的入口来自 PoolTogether Vault（16）及 INIT MarginTradingHook（3）。旧版在收集文件级函数的上下文时会中止该单元的组包。实验 247 对 Vault 目标同时加入累计费用归属证据。两版都未成功组包的三个入口是 LiquidXv2Zap.deposit、RabbitHoleTickets.mint、RabbitHoleTickets.mintBatch，原因是原任务模板把多键余额映射解包成单键。二者对应源码单元的完整静态输出相同。

## 差分终审与指标

在 22 个新增或首次可组包的请求中，#11 与 #168 的完整请求和实验 247 逐字节相同。另有两个未变入口 #35、#99 命中实验 247、238 的 20,000-token 完整请求回执。实验 234 有六个入口仅输出预算不同（4,000），其中五个命中目标、一个正常入口被排除；把其发布结论作为历史结果单列。488 个未变请求中另有 480 个缺乏上述版本的有效回执，按差分策略跳过。故本次能衡量指定家族目标 Recall 及有终审结果部分的 Precision，全库 513 个候选的 Precision 未测得。

20 份新请求各提交一次，均收到 HTTP 200 并通过回执、提示词和包内引用校验。Taint 对 8 个入口报警，排除 11 个，Vault.liquidate 因证据不足判为 unresolved。两个新送审的 TSURUWrapper 入口都被排除。

| 指标（registry_version 247） | 实测结果 |
|---|---:|
| 新版已审入口 | 30 / 513 |
| 已审入口的模型报警 / 排除 / 待证 | 17 / 12 / 1 |
| 根因 TP / Other_TP / FP / 家族 FN / 报警待裁决 | 9 / 0 / 2 / 0 / 0 |
| 已审范围根因 Precision | 9 / 11（81.8%） |
| 九个预设 E3 目标的 Recall | 9 / 9（100%） |
| E3 已确认的 GT 占全库比例 | 9 / 171（5.3%） |
| Scanner 合并投影 | 130 / 171（76.0%） |

覆盖的 GT 为 #11、#27、#35、#46、#51、#65、#91、#99、#168。相对已发布的 E3 六项目标，多出 #11、#35、#168；本轮 20 份差分回执在实验 247 的基础上新增 0 个 GT。固定 20,000-token 配置单独统计有 24 份有效判决、4 个目标命中及 2 个独立误报。合并旧预算结果后的 30 个入口有终审记录，剩余 480 个未变入口无适用回执，3 个入口组包失败。因此无法从差分评测估算全部 513 个入口完成终审时的 Precision。[逐项计分](results.json) · [冻结队列](comparison.json) · [已发布六项](../238-economic-taint-budget-replay/v1/RELEASE.md) · [三项开发目标](../247-economic-credit-targets/REPORT.md)

8 个新报警合计 2 个误报根因。Taint 认为 INIT 的 3 个入口允许调用者越权扩大额度；源码把 spender 固定为部署时设定的 CORE，调用者无法取得或改付这份额度。PoolTogether 的 5 个入口都因使用 Vault 已有资产存款而报警；项目方在同版竞赛讨论中明确说明误转余额可以被公开认领。模型把余额当作其他用户的专属权益。[8 条报警裁决](adjudications.json) · [源码与原始审计证据](alarm-evidence.md)

## 复核

从根目录运行。前两步是本地重建，扫描缓存位于 E3_CACHE（默认 /private/tmp/e3-scan248）。compare.py 重建后逐字节比对已冻结的结果，遇到差异报错。score.py verify 只读核验冻结结果，复核原始请求、回执、包内引用、历史裁决及当前登记根因。远端提交另经冻结批次哈希约束，每个差分请求最多发一次。

```sh
uv run --offline python experiments/248-economic-credit-corpus/scan.py
uv run --offline python experiments/248-economic-credit-corpus/compare.py
uv run --offline python experiments/248-economic-credit-corpus/score.py verify
```
