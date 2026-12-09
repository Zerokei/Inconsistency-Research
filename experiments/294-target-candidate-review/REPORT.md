# 23 个已恢复静态候选的 GT，终审命中 17 个

Scanner 0.3.5 在 registry_version 405 的 18 个项目上重新生成候选，按定稿 Detector 的正常流程获得终审，再逐项比对登记的越权根因。23 项在开发阶段都曾命中，在实验 284 的正式复扫中都未获同根因确认。本轮 **17/23（73.91%）** 重现开发命中。[23 项逐项判定、原回执和 GT 依据](ROOTS.md) · [开发命中与正式复扫的原始对照](../285-target-gt-alignment/TARGETS.md)

| 对照实验 284 | 本轮测试的 GT | 本轮同根因命中 | 未命中 |
| --- | ---: | ---: | ---: |
| 修复后才生成对应静态候选 | 17 | 15（88.24%） | 2 |
| 当时已有对应静态候选 | 6 | 2（33.33%） | 4 |
| 合计 | 23 | 17（73.91%） | 6 |

新增候选中命中 #8、#13、#18、#33、#34、#39、#53、#82、#86、#94、#101、#142、#143、#166、#168。原有候选中命中 Unlock #131（B3）及 Vader V1 的赎回冷却（A2）。#131 的 B1 回执仍因证据引用校验失败，B3 独立确认首次调用者可指定锁管理员。#168 的 E3 回执同时指出应收手续费份额的配置地址与本次铸造采用的收款参数，两者之间缺少授权绑定。[逐根因计分](scores.json)

## 六个未恢复的根因

| GT | Detector | 实际停在何处 |
| --- | --- | --- |
| GFA #31 · `setReward` | A2 | Decider 放行。终审前两条效果说清楚了可跳过真实质押建立奖励记录，两条均引用了接收入口和生产调用点。第四条额外讨论 `releaseCoin`，两端引用均缺失。A2 按整份回答校验，最终状态为 `review_failed`。 |
| Vader V1 · LP 抵押 | A1 | 已找到以 `member` 为参数的 `lockUnits` 调用。`Pools.sol` 在本轮生产清单内，但终审包未包含 `Pools.lockUnits` 的实现，无法判定持有人授权，裁决未决。 |
| Carrot #36 · `transReward` | C1 | 模型看到了向 Pool 转发外部输入，未取得能证明 Pool 将管理权限授予 Carrot 的证据，裁决未决。 |
| Anyswap #57 · 三个 `WithPermit` 入口 | C2 | 三个回执都确认有效许可未绑定收款目标。GT V-1 登记的必要条件是代币没有实现 `permit` 但调用成功返回，随后的扣款使用已有额度。三个回执都漏掉了这个条件。 |
| Spartan #124 · `depositForMember` | A1 | 模型读到了代存会重设锁定时间，仍以代存者自付为由排除越权。GT 保护的是受益人已有仓位的解锁时间。 |
| Yield #173 · `PoolRouter.batch` | C1 | 模型识别了 Router 代为执行外部指令。`Pool.sol` 已在生产清单，但终审证据未建立池的 LP 代币实现与持有人给 Router 的额度之间的联系，裁决未决。 |

GFA #31 和 Vader V1 的 LP 抵押是 17 个新增候选中未命中的两项。在这六个根因中，证据不足占三项，另有一项回执校验失败、一项语义误排、一项同入口确认了其他问题。[各项目实际生产文件与构建配置](projects.json) · [原始终审输出索引](review-results.json)

## 选样、输入与回执

实验 285 找到 30 个开发命中过、正式复扫未确认的目标根因。实验 289 中有 18 项出现对应静态候选，实验 291、292、293 依次补回 1、3、1 项。本轮重建全部 23 项涉及的项目输入，在 22 个构建配置中运行其开发阶段命中的 Detector，再按项目、Detector、宿主合约及问题入口筛出 29 份不同的候选。GT 标识与登记说明仅用于本地筛选和事后根因评分。一个根因有多个报警时只计一次。本轮未对另外 7 个根因或整库其他入口执行终审，因此只报告这 23 项的恢复比例。[样本与条件](cohort.json) · [工具、源码与预算指纹](manifest.json)

历史部署按项目合并生产范围，GYM 的两端均纳入，沿用实验 291 的源码场景。PoolTogether 使用实验 293 已按比赛提交锁定的 Foundry 输入。Connext、Vader V1、Vader V2 采用实验 292 预先冻结的第一组兼容依赖，分别为 OpenZeppelin 4.3.2、Hardhat 2.8.3 和 OpenZeppelin 4.3.2。这三个项目共涉及六个 GT，其历史实际使用的依赖版本仍待锁文件核实。[项目范围](../291-project-audit-scope/REPORT.md) · [兼容依赖的两版对照](../292-preaudit-miss-triage/REPORT.md) · [PoolTogether 原审输入](../293-foundry-project-inputs/REPORT.md)

11 个候选需要 Decider，11 个均返回 `concern`，其余 18 个按家族规则直达 Taint。29 个候选全部取得终审回执。分流复用 4 份、新取 7 份，终审复用 7 份、新取 22 份。所有终审使用 `gpt-6-luna`、high、20,000 输出上限。Scanner 接受 23 个确认报警，其中 20 个报警对应这 17 个登记根因，另 3 个是 #57 的其他问题。余下 6 份终审为 3 份未决、1 份排除、2 份引用校验失败。[请求来源与回执校验](verification.json)

## 离线核验

在仓库根目录执行 `uv run --offline python experiments/294-target-candidate-review/verify.py`。命令按 Scanner 的正常路由从原始回执重放 29 份裁决，检查逐根因归属、登记依据与 registry 405 的哈希，并比对冻结的评分表。逐根因的语义判断保存在 [adjudications.json](adjudications.json)。

静态阶段可用 `PYTHONHASHSEED=0 uv run --offline python experiments/294-target-candidate-review/prepare.py --output <新目录>` 独立重建。本次已在独立目录复算，`manifest.json`、`cohort.json`、`projects.json` 及 29 份候选包均逐字节一致。
