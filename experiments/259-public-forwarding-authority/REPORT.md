# 实验 259 · 公开可控转发中的受托调用越权

按 [C1 新定义](../../misc/planning/detector-families.md#c1-public-forwarding) 在实验 108 的 30 个冻结入口上作开发对照。静态层复用 71 v5 和 SMT v2 的普通 CALL 路径，检查已获批准是否固定函数选择。终审对保留入口使用 108 的中性证据包，按被使用的权限、实际决定者和授权边界裁决。以 108 的 5 个直接目标作同根因比较，部署条件项单列。

## 结果

**新版静态层在这批历史入口上将送审量从 30 降到 24，保留了 5/5 个预设目标和旧版全部 10 个报警。新版终审只报对 #36，按指定根因计 Recall 从实验 108 的 4/5 降到 1/5。** 保留实验 108 为已选版本。259 的静态筛选和终审分别记录，尚无项目留出集或当前全库结果。[离线静态对照](static-ablation.json) · [逐根因计分](scores.json)

| 配置 | 送审入口 | 报警入口 | #18 | #23 | #36 | #101 | #173 | 目标根因 Recall |
|---|---:|---:|---|---|---|---|---|---:|
| 108 原版 | 30 | 10 | 命中 | 漏报 | 命中 | 命中 | 命中 | 4/5 |
| 259 r2 静态 + 108 旧回执，离线对照 | 24 | 10 | 命中 | 漏报 | 命中 | 命中 | 命中 | 4/5 |
| 259 r1 静态 + 新终审，实际派发 | 25 | 7 | 待核 | 报到 #24 | 命中 | 待核 | 待核 | 1/5 |
| 259 r2 静态 + 同一批新回执，按请求哈希复用 | 24 | 6 | 待核 | 报到 #24 | 命中 | 待核 | 待核 | 1/5 |

| 新终审版本 | C1 TP | Other_TP | FP | FN | 报警中待裁根因 | 已裁决家族 Precision | 目标 Recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| r1 | 1 | 2 | 3 | 4 | 1 | 1/4 | 1/5 |
| r2 | 1 | 2 | 2 | 4 | 1 | 1/3 | 1/5 |

Precision 取 TP / (TP + FP)，同一入口同一根因去重，已核实的家族外发现和待裁项单列。r2 的 24 份回执中，6 份 confirmed、4 份 refuted、14 份 unresolved。条件目标 #81 缺少下游执行器权限配置，列入 unresolved。108 此前公布的 7/10 使用入口口径。[r1 计分](r1/scores.json) · [r2 各项报警的裁决理由](adjudications.json) · [108 入口口径](../108-forward-recall-retest/entry-result-r220.md)

## 实现与样本

源码和任务包沿用实验 108 的 registry_version 217 快照。30 项来自 11 个项目，以入口源码哈希、声明行和签名一一连接静态路径与匿名任务。上游结构候选、编译及 SMT 结果沿用实验 71 的 registry_version 204、205。每一项都进入新静态筛选。曾提到的 14 项人工复核没有可核对的成员清单，本次使用完整的 30 个入口作分母。[实验清单与输入哈希](manifest.json) · [上游路径](../71-forwarding-census/v5/smt/v2/REPORT.md)

静态层对 solc AST 上的普通 CALL 逐路径检查。直接分派的具名入口转发原始 calldata 前缀时，ABI 已固定 selector。对能解析的直线前缀，还识别固定主体限制、由固定签名者批准并绑定目标与数据的指令，以及写入受限且按目标和数据索引的批准队列。每项排除均记录理由。一条路径缺少证明时，该入口仍送审。简单无门槛的直接 bytes 转发可以显式标为调用者选择。真实样本 r2 剩余的 47 条路径均属于选择权仍需复核，跨函数签名逻辑和一般治理队列需由终审核对。实现未按资产关键词筛选。[静态筛选](authority.cjs) · [30 入口、56 条路径的决定](static.json)

r1 排除 5 个固定 selector 入口。查看 r1 回执后，r2 加入“不同于固定身份则回滚”的入口证明，排除了同一受限回调的 4 条路径，并收紧了签名证明对实参和具有副作用表达式的处理。r2 属于已见样本修订，实际请求仍是 r1 的 25 次，24 份按相同字节复用。18 个独立编译的 Solidity 对照覆盖固定目标下的自由选择、有效签名、自选签名者、只签其他数据、公开队列写入、条件性门槛及批准后改写。它们验证静态规则的边界。[编译对照](controls.cjs) · [r1 冻结代码与清单](static-r1.tar.gz)

终审使用与 108 相同的 gpt-6-luna / high。沿用其 28 个原包、#36 所在的历史执行观察包和 #173 所在的模拟绑定包，在静态保留项上应用新提示和结构化输出。检测输入仅取匿名任务。GT、包外裁决和旧回执供评分使用。输出上限按仓库共用配置从 16,000 调至 20,000。r2 对应的 24 项共使用 78,946 个输入和 144,127 个输出 tokens；同 24 项的 108 旧回执分别是 75,010 和 60,590。计入 r1 后来被筛掉的回调，本轮实际 25 次共 85,049 个输入和 153,909 个输出 tokens。入口数减少，输出成本上升。每项只有一次终审，提示、结构和预算改变的各自贡献尚未分离。[新终审提示](prompt.txt) · [逐请求对照](static-ablation.json)

## 根因复核

- **#23 和 #36。** Chainge 回执选择了 `holder_allowance`，但正文的授予者是代理，获准者是外部目标，且额度在所选转发调用前已经授出。该效果对应 #24，#23 仍是 FN。Carrot 回执在同一次已观察到的调用上将外层决定与 Pool 接受的管理操作对应起来，#36 为 TP，具体角色槽值仍未知。[新旧逐项裁决](adjudications.json) · [108 冻结根因](../108-forward-recall-retest/target-review.json)
- **另外三项目标。** #18 终审识别金库余额与批准，但把固定聚合器的下游语义列为缺口。#101 识别到账户可以转发，将具体受保护资产与权限留为未知。#173 在有模拟 Pool 绑定的材料上审查了可能的管理角色和已有余额，遗漏持有人授给 Router 的 LP 权限。三项均在候选中，最终为 unresolved。[逐任务回执哈希及裁决](scores.json)
- **跨分支和跨入口误报。** Yield Ladle 的报告用本地 RETRIEVE 分支的固定转账解释可选函数的 ROUTE 调用。Revert Lend 的 executeWithPermit 报告看到了持有人检查，却引用从另一个公开 execute 入口开始的操作。r1 的 NFT 回调还出现了同类入口错配。单独的 execute 报警正确指出登记的 #120 仓位指令问题，所引用的减仓与收取路径可跳过可选路由，按 Other_TP 单列。ALP claim 的个人奖励边界及全余额批准可核对，正常结算后是否动用了超额资产仍待裁。[逐效果裁决](adjudications.json)

## 离线核验

在仓库根目录执行以下命令。第一条运行编译对照，第二条重新编译冻结路径、核对源码、清单与请求指纹。后续命令读取已有回执，核验引用位置、人工裁决的计数及静态层对照。人工根因判断见裁决文件。以上命令不派发模型请求。

```sh
node experiments/259-public-forwarding-authority/controls.cjs
uv run --offline python experiments/259-public-forwarding-authority/run.py verify
uv run --offline python experiments/259-public-forwarding-authority/evaluate.py verify --revision r1
uv run --offline python experiments/259-public-forwarding-authority/evaluate.py verify
uv run --offline python experiments/259-public-forwarding-authority/compare.py verify
```
