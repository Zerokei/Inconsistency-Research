# 公开子步骤 Decider v1 影子回放

范围为实验 208 在 registry 247 冻结的 136 个候选子入口。Decider 对一个入口的全部已登记父路径共同分类。四种判定中，compliant 和 out_of_scope 表示建议暂缓，concern 和 insufficient 表示保留。Taint 队列对四种结果均保留原候选。

[136 项结果](results.json) · [冻结协议](manifest.json) · [Decider 问题](questions.json) · [仅供评估的 50 / 16 / 2 对照表](../208-public-substep-scan/new-candidate-review.md)

| 子入口集合 | 总数 | 建议暂缓 | 继续深查 |
|---|---:|---:|---:|
| 全部 | 136 | 96 | 40 |
| 历史候选 | 68 | 49 | 19 |
| 新增候选 | 68 | 47 | 21 |
| 其中人工确认可排除 | 50 | 43 | 7 |
| 其中人工待核 | 16 | 4 | 12 |
| 其中源码支持 Pattern | 2 | 0 | 2 |

9 个家族目标全部保留。历史 8 项中 #124 采用新清单的 SynthVault 子入口，第 9 项为已补录的 Vader.borrowForMember。表中两个源码样本都通过了预筛。Spartan 已计入 #124。Vader.Vault.depositForMember 仅为未确认的源码观察，未纳入 GT；家族目标保留数为 9/9。实验 86 的两个 Other_TP 入口也都保留。参考集合来自[历史目标](../86-full-detector-e2e/reference.json)、[逐根因重评](../86-full-detector-e2e/substep-finding-rescore-r241.json)及实验 208 源码复核，按入口身份对齐。

Decider 返回 compliant 67、out_of_scope 29、concern 37、insufficient 3。若应用其建议，136 个 Taint 任务将减少 96 个（70.6%），实际跳过 0 个。模型回执报告输入 278,551 tokens、输出 136 tokens、费用 0。此次没有启动 Taint。

人工排除但继续深查的 7 项中，Maia 的 claimWeight、claimBoost、claimGovernance 均返回 insufficient。其余 4 项为 PoolTogether.shutdownBalanceOf、Vader.USDV.convertForMember、Vader V2.GovernorAlpha.queue 和 WalletLibrary.confirm，均返回 concern。人工待核而建议暂缓的 4 项为 NFTX.mintTo、NFTX.swapTo、Spartan.Router.buyTo、WalletLibrary.initDaylimit。其安全性尚待独立裁决，96 是工作量估计。

### 输入与核验

按每份源码包重建已解析父入口和子入口，补入同一源码中两层编译器引用，包括 modifier 和内部函数。相同片段去重，同一候选的全部出现合并为一次请求。提交内容仅含源码片段、声明、位置和统一问题。裁决与 GT 单独在评分阶段关联。本版使用源码，未额外注入部署绑定、历史状态或所有下游状态读者。保留 GT 表示建议继续深查；本轮未评估最终根因是否能被 Taint 命中。

仓库根目录运行以下命令。第一条只读验证全部冻结请求与回执并重算结果，第二条校验评分材料与每份回执的 SHA-256。重新生成请求使用同目录 prepare.py，按已有冻结产物比对。run.py 默认离线核验；真实派发使用 --live，会复用完全匹配的有效回执。[影子路由](shadow.py)

```sh
uv run --offline python experiments/209-substep-decider-shadow/score.py
(cd experiments/209-substep-decider-shadow && shasum -a 256 -c evaluation.sha256)
```

[四项事后人工复核](deferred-four-review.md)支持跳过两个 NFTX 入口；Spartan 和 WalletLibrary 各保留一个入口做 Taint。
