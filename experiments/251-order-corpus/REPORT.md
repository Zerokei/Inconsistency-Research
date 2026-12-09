# 实验 251 · E2 代扣指令授权全库差分

registry_version 247，沿用实验 248 的 117 个案例目录、99 个项目和 162 个去重源码单元。生产范围内，旧 E2 在 3,360 个公开可变入口中留下 24 个候选，扩展版留下 27 个。24 个已有候选的新旧完整请求均相同。新增 3 个候选都来自 Anyswap，归并为 1 个登记根因。[范围与预算](manifest.json) · [逐项差分](verified-comparison.json) · [冻结成绩](results.json)

## 新增候选与终审

| Anyswap 入口 | 本轮处理 | 裁决 |
|---|---|---|
| anySwapOutUnderlyingWithPermit | 新请求，HTTP 200，confirmed | 有效 permit 未覆盖调用者选择的 token 和本次业务参数 |
| anySwapOutExactTokensForTokensUnderlyingWithPermit | 新请求，HTTP 200，confirmed | 有效 permit 未绑定 path[0] 或本次指令 |
| anySwapOutExactTokensForNativeUnderlyingWithPermit | 逐字节匹配实验 250 的完整请求，复用 confirmed | 直接命中 AC-PERMIT-ORDER-01 的登记入口 |

两份新增回执均通过模型设置、请求 SHA-256、输出结构和包内源码行号核验。其判断以底层代币执行有效 permit 为前提。核对登记源码，三个入口都使用路由的代扣额度执行源链业务请求，而业务参数由提交者指定。前两项按相同授权缺口的其他入口计分，相对实验 250 新增 0 个独立 GT、0 个独立 FP。另一个登记根因 V-1 涉及底层 permit 没有实际执行签名验证，本批三份回执均未据此计分。[两份新增回执的裁决及源码位置](adjudications.json) · [实验 250 的原裁决](../250-inline-encoded-order/adjudication.json)

## 指标

| 根因口径 | 结果 |
|---|---:|
| TP / Other_TP / FP / 预设家族 FN | 8 / 0 / 2 / 0 |
| 已裁决根因 Precision | 8 / 10（80.0%），另有 3 条历史报警待裁 |
| 八个预设家族目标的 Recall | 8 / 8（100%） |
| E2 已确认的 GT 占全库比例 | 8 / 171（4.7%） |
| 与已发布 Scanner 合并的本地投影 | 130 → 131 / 171（76.6%），剩余 40 |

七个原有目标为 #4、#8、#26、#55、#77、#95、#166，新目标为 Anyswap AC-PERMIT-ORDER-01。#166 的两个预设入口均有命中。按相同八项目标回看，旧版为 7/8，新版为 8/8。已发布旧版按当时的七项目标报告 7/7。线上选版及投影基线见 [E3 V2 发布回执](../248-economic-credit-corpus/v2/scanner-publication.json)。

27 个不同的生产请求中，共有 23 份可用于评估的终审结果，包括 16 份 confirmed、5 份 refuted 和 2 份 unresolved。16 条报警按入口包括 11 次目标命中、2 次已核误报和 3 次历史待裁。2 个误报分别为 ExchangeV4.fillBuyOrder 和 Join.join。3 条沿用历史待裁的是 LiquidXv2Zap.withdraw、ExchangeV4.fillDutchAuctionOrder 和 RewardsHypervisor.deposit 的 EOA 分支，均来自未变候选。[历史裁决依据](../234-economic-taint-regression/adjudications.json)

- 1 份采用同一 20,000-token 请求的旧回执，2 份按当前预算新审。
- 20 份未变请求与实验 234 的旧请求仅输出预算不同。其原 4,000-token 回执均已完成，完整设置、源码行号、历史裁决及预算调整后的请求哈希均已核对。单列这些回执用于延续发布口径。
- 4 份新旧相同的请求没有可用历史回执，按差分约定跳过。全库 27 个候选全部送审后的 Precision 尚未测得。

## 范围与复核

151 个单元取得类型化 AST，8 个单元仅作依赖，3 个单元缺少类型化 AST。40 个入口触及既有 IR 分析边界。另复跑了 6 个历史面板入口，使 #55 等目标可与原宿主对照。这 6 份请求分别与生产宿主的对应请求逐字节相同；合并两组按宿主数是 30 → 33，按不同请求仍为 24 → 27。

初次生成派发清单后，在核对 #8、#55 的历史回执时发现，实验 224 对旧编码形态额外提供了编码证明。复核时恢复两版共有的这一组包步骤，新增了三个宿主入口与历史预算请求的匹配。两份待送审请求及全部新增入口的字节均保持一致。最终统计使用核验版差分。[派发时冻结的清单](comparison.json) · [含旧版编码证明的最终差分](verified-comparison.json) · [组件指纹](source-pins.json)

从根目录运行。前两条为本地重建，默认编译缓存位于 /private/tmp/e2-scan251，可用 E2_CACHE 指定空的新目录。最后一条只读复核冻结请求、回执、裁决及统计。

```sh
uv run --offline python experiments/251-order-corpus/scan.py
uv run --offline python experiments/251-order-corpus/compare.py
uv run --offline python experiments/251-order-corpus/score.py verify
```
