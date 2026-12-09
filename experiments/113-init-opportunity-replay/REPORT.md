# 实验 113 · 统一配置机会裁决的全量回测

**初始化抢跑 Detector 的保留版本**（2026-11-23）。后续部署前源码审计沿用实验 99 的静态候选筛选和实验 112 v1 的 Task Builder 与统一 Taint 裁决。模型采用实验 113 实测的 `gpt-6-luna / high`，每份配置机会单轮裁决。以 registry 235 的逐 finding 复评作为比较基线，历史部署窗口单列。[静态筛选](../99-initialization-audit/syntax-fix/build.cjs) · [Task Builder](../112-init-opportunity-review/build.cjs) · [Taint 提示词](../112-init-opportunity-review/prompt.txt) · [运行配置](manifest.json)

**最新家族评估（registry 235，部署前源码审计）**　按 finding 去重，52 TP、7 Other_TP、3 FP、0 FN，Precision 94.5%（52/55），Recall 100%（52/52）。冻结答复 `34/0` 已正确指出未初始化代理上首次赋予管理员和铸币角色的条件性风险，并保留部署窗口未知。用户将该源码风险独立纳入 GT。历史 TIME 代理已在创建交易内初始化，历史实例口径仍排除。此次是事后扩充一个 finding 并离线复评，原冻结 51 项仍命中 51 项。剩余计分 FP 为 Unlock、EtherCartel 和 Phoenix。只读复算命令为 `node experiments/113-init-opportunity-replay/score-family-r235.cjs`。[逐项评分](family-results-r235.json) · [GT 准入](../../misc/dataset-workbench/evaluation-reference-extensions/20261123-time-proxy-init-v1/applied.json) · [交易归档](../../experiments/99-initialization-audit/primary-review.md#L16)

**上版家族评估（registry 233）**　按 finding 去重，51 TP、7 Other_TP、4 FP、0 FN，家族 Precision 92.7%（51/55），Recall 100%（51/51），待裁决 0。复用 118 份冻结答复（115 份有效、3 份截断）。本次仅更新 Wallet V-1 的归属。[当前逐项评分](family-results-r233.json) · [上版评分](family-results-r232.json)

Wallet 的 `116/0` 和 `116/1` 已命中 V-1。`116/2` 指出，同一实例先被任意调用者预设每日限额，随后若单独调用 `initMultiowned` 完成配置，限额会保留；若通过 `initWallet` 完成配置，限额会被覆盖。用户将这项条件性影响并入 V-1，故 FP 减一，TP 按同一 finding 计一次。每日限额分支的历史部署窗口与实际影响未知。[GT 修订](../../misc/dataset-workbench/evaluation-reference-revisions/20261123-wallet-daily-limit-r3/applied.json) · [冻结答复](matrix.json#L5964)

4 项计分 FP 中，用户已确认 Unlock 和 EtherCartel 两项。Unlock 的 `99/0` 只触发固定的 `new ProxyAdmin()`，调用者不能指定管理员，主初始化也可自行部署。[同版本源码](../../datasets/test_cases/unlock-m8/buggy/Unlock.ec41eada.sol#L141) · [Taint 原答](matrix.json#L5162)

EtherCartel 的 `32/1`、`32/2` 按一项 FP 计。开市后的收集与出售按调用者持有量更新库存。源码允许零库存开市，后续库存增加会关闭再次设值的入口；现有依据只确立项目方对开市初值的决定权，该根因已由 `32/0` 命中。[同版本源码](../../datasets/test_cases/dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/buggy/MainContractFlattened.sol#L25) · [Taint 原答](matrix.json#L1865)

在 registry 233 时 Phoenix 和 TIME 列入人工复议。该版只读复算命令为 `node experiments/113-init-opportunity-replay/score-family-r233.cjs`。

复用[实验 112 v1](../112-init-opportunity-review/REPORT.md)的全部 118 个配置机会，覆盖实验 99 在 registry 213 的 119 个源码版本入口。20 个任务有多个待审入口。使用 110 v2 的模型配置，每份一次独立的 Luna High 裁决，输出上限 10,000 tokens。模型不使用工具。旧版为首判加条件终审，新版为单轮。两版的证据组装和裁决流程同时发生变化。[运行清单](manifest.json)

使用 registry 231 的[同一份 51-finding 评估参考](../110-init-review-principles/finding-rescore-r231.json)。原始证据、提示词和接口与 112 的冻结指纹逐字节对齐，发送时将含案例标识的源码目录前缀统一替换为 `source/`。证据内容、实例版本和行号保留。先校验裁决中的入口和证据 ID，再按实际描述的根因、受影响对象和实例范围匹配。未裁决的入口保持未决；被源码创建反证封闭的路径排除。历史窗口未知的有效源码风险计分。已核实的部署反证沿用旧版范围。

## 按 finding 的结果

| 版本 | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| 110 v2 | 50 | 11 | 1 | 82.0% | 98.0% |
| 112 v1，由实验 113 实测 | 51 | 13 | 0 | 79.7% | 100% |

保留旧版命中的 50 个 finding。Behodler 两份快照都指出同一根因：DAO 已非零且配置仍开放时，公开入口能提前关闭该阶段。两份回答均保留 DAO 为零时仍有其他可行分支的限定。原先关于 `setDAO` 反复改写的报警仍独立计为一个 FP。按精确分数，Recall 增加 1.96 个百分点，Precision 下降 2.28 个百分点。结论限于这批已知案例。[计分与逐 finding 命中](scores.json) · [逐主张复核](claim-review.json) · [全量答复矩阵](matrix.json)

| 误报变化 | 去重数 | 具体根因 |
|---|---:|---|
| 原误报得到排除 | 3 | Basin 普通 Well、Lens FollowNFT、NFTX 子金库。对应规范创建路径均关闭其首次配置窗口。Basin 的版本 2 与 NFTX 工厂本体仍分别命中。 |
| 原误报仍出现 | 8 | Behodler 的配置期改写、OpenLeverage 的重复初始化、TIME 的已初始化代理、FLIX 与 88mph 的运行期覆盖、Phoenix 的版本标志、NFTX 可重新归零的费率、WalletLibrary 单设每日限额。 |
| 新增家族内计分 FP | 5 | Backd 的通胀启动顺序、GFA 与 DODO 各自可反复覆盖的配置、EtherCartel 启动后库存变化、Unlock 固定创建 ProxyAdmin。Backd 对应其他类别的已知 GT。EtherCartel 两个正常经营入口的主张指向同一个库存门槛，按一项计。 |

115 份答复通过接口和证据引用校验，覆盖各自包内的全部入口。共 146 条效果裁决，其中 91 条确认、41 条排除、7 条范围外、7 条证据不足。其余 3 份达到 10,000 输出 token 上限：Rikkei 的两份任务各有 9、18 个入口，WalletLibrary 的一份有 4 个入口。Wallet 另一份已完成答复明确识别同一库的 `initWallet` 和首次 owner 集合设置。Rikkei 两份均无该家族 GT。截断全部留档；未将其内容解释为安全结论。总用量 960,673 tokens，其中输入 558,696、输出 401,977。

## 核验

`replay113.py verify` 可离线校验全部请求和回执。`collect.cjs` 使用实验 112 的校验规则重读原始答复。`score.cjs` 根据绑定到逐条答复哈希的人工复核重算 finding 结果。Python 入口通过 `uv run --offline python` 执行。

## registry 232 的统一复评

按[独立 finding 计数规范](../../misc/dataset-workbench/EVALUATION_REFERENCE_SPEC.md#以独立-finding-为目标的评估)，核对两轮归档答复。110 v2 的两份 Behodler 报警指出配置期可写 DAO，其中一份还说明关闭后 DAO 拥有后续写入权。它们都没有指出普通调用者能够关闭配置期，故该 finding 仍漏报，单独提出的抢跑主张沿用原评。113 的两份答复各自指出了普通主体可关闭同一实例的配置期，并解释同一阶段内所选 DAO 如何取得后续写入资格。两份快照合计 1 TP，关联写入随该 TP 归并。其他独立主张沿用冻结裁决。例如 Wallet 的每日限额属于另一项设置，EtherCartel 的经营期库存变化具有不同的阶段前提，两者继续单独计分。[Behodler 参考修订](../../misc/dataset-workbench/evaluation-reference-revisions/20261123-behodler-config-phase-r3/applied.json)

| 冻结答复 | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| 110 v2 | 50 | 11 | 1 | 82.0% | 98.0% |
| 113 | 51 | 12 | 0 | 81.0% | 100% |

本次使用既有模型答复，复算范围是两轮相同的 51 个 finding。运行 `node experiments/113-init-opportunity-replay/rescore-r232.cjs` 可只读核验归并映射和两轮计数。[两版结果与原始答复定位](finding-rescore-r232.json)
