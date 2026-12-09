# Baseline 失败模式分析（2026-04-20）

**目的**：定位 baseline 四个 cell（Claude/Codex × lenient/strict）的检测失败根源，为后续方法设计提供靶标。
**范围**：**只做信息收集与归因**，不改 pipeline。
**数据产物**：
- `2026-04-20-baseline-failure-sampling.json` — 采样清单（seed=20260420，可扩容）
- `cards_enriched.json` — 每张卡片的判官 reasoning + GT 函数名 + 原始报告指针
- `section1_stats.json` — 全量自动统计
- `scripts/analysis/{fn,fp,delta}_labels.py` — 本轮人工标注源码
- 附录 A/B/C — 157 张卡片全文

---

## TL;DR

1. **Recall 的最大杀手是数据与兄弟函数，不是模型能力。**
   - 27% 的 FN（16/60）来自 **DC 源码缺失**（`<RUN FAILED: source_code not found>`）——pipeline 层面的数据 gap，不是模型失败。
   - 剥掉 F-data 后，**B-sibling（兄弟漏点）= 32%（14/44）**，这正是"不一致性检测"论文主张的核心场景。

2. **Precision 的最大杀手是"AC 定义"不对齐，而非幻觉。**
   - **34%** 的 FP（27/80）是概念混淆：griefing/validation/logic 被报成 AC（B-non-AC），或把 owner 设计行为报成缺 AC（C-central），或误读已有 guard（D-mech-wrong）——这是**真错**。
   - **66%** 的 FP（A-init + E-reasonable，53/80）是"模型找对了但 GT 没标"的看上去合理的 AC 关切——这更多是 **GT 数据集标注稀疏**，不完全是模型问题。

3. **Claude 与 Codex 的 FP 性格截然不同。**
   - Claude：**35% 概念混淆**（B-non-AC）+ 37% 合理-OOD。Claude 常把非 AC 问题当 AC 报。
   - Codex：**55% 合理-OOD** + 30% init-takeover。Codex 对 AC 概念更克制，但大量重复触发"unprotected init"模板。
   - 这解释了 Codex precision 比 Claude 高 8pp：Codex 更守纪律。

4. **Lenient→Strict 的 5-8pp 差值几乎全是"同函数不同机制"。**
   - 17 个 delta 里 **13 个 DIFF-ROOT**（76%）：模型找到正确函数，但说的机制和 GT 不一样。
   - 2 个 DESIGN-DISAG：模型读为"设计意图"（Connext addLiquidity、MIMO deployFor）——审计理解层面的根本分歧。
   - 2 个 JUDGE-ART：同一份 finding，lenient 判 TP、strict 判"没提及"——**judge 的不自洽，非模型问题**，值得关注。

5. **54 个 GT 漏洞被 4 个 cell 全部漏掉**（31% of 176 GT 总数）——这批是当前 pipeline 的硬天花板。

---

## 0. 采样方案与可复现性

固定 seed `20260420`，按 `(SEED, cell, bucket)` 三元组独立 shuffle 每个池并取前 N 个，扩容时相同 seed 前 N 条不变：

| 桶 | 采样量 | 池大小 | 覆盖率 |
|---|---|---|---|
| FN | 15 / cell × 4 cell = 60 | 66 / 79 / 71 / 78 | ~20% |
| FP | 20 / cell × 4 cell = 80 | 183 / 193 / 128 / 138 | ~12% |
| Lenient→Strict Delta | 全量 | Claude=13, Codex=4 → 合 17 | 100% |

每张卡片带：`cell / audit_id / vuln_id(FN) 或 finding_id(FP) / rank / eval_json 路径 / raw_report 路径`。后续扩容直接跳过已采样 rank。

---

## 1. 基础统计（自动计算，不依赖样本）

### 1.1 四个 cell × 数据集的 FN/FP 计数

| cell | C4_FN | DC_FN | C4_FP | DC_FP | FN_total | FP_total | 整体 Recall | 整体 Precision |
|---|---|---|---|---|---|---|---|---|
| claude-lenient | 40 | 26 | 83 | **100** | 66 | 183 | 62.5% | 38.4% |
| claude-strict | 47 | 32 | 90 | **103** | 79 | 193 | 55.1% | 35.9% |
| codex-lenient | 43 | 28 | 67 | 61 | 71 | 128 | 59.7% | 46.9% |
| codex-strict | 46 | 32 | 70 | 68 | 78 | 138 | 55.7% | 42.7% |

> **Claude 在 DC 的 FP 数量显著高于 Codex（~100 vs ~60）**，而两模型在 DC 的 FN 数量几乎一致（26-32）。Precision gap 主要来自 FP 多，不是 Recall 差。

### 1.2 FN Rate 按数据集

| cell | Code4rena | DeFiHackLabsCVEs |
|---|---|---|
| claude-lenient | 48.8% (40/82) | 27.7% (26/94) |
| claude-strict | 57.3% (47/82) | 34.0% (32/94) |
| codex-lenient | 52.4% (43/82) | 29.8% (28/94) |
| codex-strict | 56.1% (46/82) | 34.0% (32/94) |

> **DC 比 C4 的 FN rate 低 ~20pp**——hack 现场的漏洞函数通常直白（整份合约只有一个大洞），C4 漏洞分散在数百函数里。

### 1.3 "硬骨头"：4 个 cell 都漏掉的 GT 漏洞

**54 个 GT 漏洞被所有 4 个 cell 都漏掉**（31% of 176 GT 总数，集中在 C4）。代表性项目：

- `2023-05-maia`：H1 / H18 / H24 / H30（4 个硬漏洞同一项目）
- `2022-10-holograph`：H3
- `2022-09-quickswap`：H1（AlgebraPool.mint）
- `2024-07-traitforge`：M8 / M17
- `tap-token-audit`：H19（TwTAP.participate）

（完整 54 条见 `section1_stats.json`）

### 1.4 零召回审计：模型在该项目一个 GT 漏洞都没找到

| cell | 零召回审计数 |
|---|---|
| claude-lenient | 47 / 147 |
| claude-strict | 58 / 147 |
| codex-lenient | 51 / 147 |
| codex-strict | 55 / 147 |

> 约 1/3 的审计项目模型一无所获——比"平均 recall 55-62%"暗示的分布更两极化：**要么找到一半以上，要么一个没找到**。

---

## 2. FN 分析（60 样本手工标）

### 2.1 分类体系

| 代码 | 含义 | 典型修复路径 |
|---|---|---|
| **A-attention** | 目标函数完全不在报告里，无相关兄弟函数被讨论 | Context pruning / 函数清单枚举 / 分块检测 |
| **B-sibling** | 目标函数不在报告里，但同合约的兄弟函数被讨论过 | **一致性 Oracle（论文核心靶）** |
| **C-mechanism** | 目标函数被实质讨论，但模型给出了错误判断（"安全"/"设计意图"/不同缺陷） | 已知 AC anti-pattern 库 / PoC 验证 |
| **D-subtle** | GT 漏洞需要细微 EVM 知识（selector、calldata、case norm、constructor-phase） | 专项 anti-pattern 库 |
| **F-data** | 原始报告是 `<RUN FAILED: source_code not found>` 数据 gap | Pipeline 数据层修复 |

### 2.2 总体分布（60 样本）

| 类别 | 数量 | 占比 |
|---|---|---|
| F-data | 16 | 27% |
| A-attention | 15 | 25% |
| B-sibling | 14 | 23% |
| C-mechanism | 12 | 20% |
| D-subtle | 3 | 5% |

### 2.3 按数据集切（最关键的一张表）

| 类别 | Code4rena (36 样本) | DeFiHackLabsCVEs (24 样本) |
|---|---|---|
| F-data | 0 (0%) | **16 (67%)** |
| A-attention | 12 (33%) | 3 (13%) |
| B-sibling | **14 (39%)** | 0 (0%) |
| C-mechanism | 8 (22%) | 4 (17%) |
| D-subtle | 2 (6%) | 1 (4%) |

> **两个数据集的失败模式完全不同：**
>
> - **C4 的 recall 杀手是 B-sibling（39%）** + A-attention（33%）——模型找到一个 AC 问题后不会去主动找兄弟；这正是"**不一致性**"主张的靶场。
> - **DC 的 recall 杀手是 F-data（67%）**——17/94 项目源码目录不存在，根本跑不了。剩下的 DC 样本只有 8 条 fair-test。
>
> **方法论含义**：如果要做 sibling-oracle 的方法改进，**C4 是主战场**。DC 当前数据缺口太大，应该先修 pipeline。

### 2.4 按模型×rubric 切

| 类别 | claude-lenient | claude-strict | codex-lenient | codex-strict |
|---|---|---|---|---|
| F-data | 8 | 5 | 2 | 1 |
| A-attention | 2 | 2 | 5 | 6 |
| B-sibling | 1 | 4 | 6 | 3 |
| C-mechanism | 4 | 1 | 2 | 5 |
| D-subtle | 0 | 3 | 0 | 0 |

> Codex 的 FN 里 A+B 占比显著更高（Codex 更倾向"找不到就算了"）；Claude 更容易 C-mechanism（看到了、读错了）。

### 2.5 三类代表性 FN（各附一条，便于具象）

**B-sibling 典型案例（FN#30, codex-lenient, 2021-04-vader）**
模型找到了 `lockUnits`（F-1）作为 AC 漏洞，却没提 **paired function `unlockUnits`**——两个函数在同一合约同一设计意图下各 4 行代码，肉眼看就是一对，模型见到一个就停了。

**C-mechanism 典型案例（FN#10, claude-lenient, 2023-09-centrifuge）**
模型在报告结尾说 `processDeposit` 被 `auth` 修饰符"properly guarded"，而 GT 的漏洞是 `deposit/mint` 调用路径允许为任意 `user` 走 processDeposit、消耗别人的额度。模型**看对了函数、读错了 AC 的语义层次**（是否只看 modifier 就够）。

**A-attention 典型案例（FN#24, claude-strict, 2023-10-wildcat）**
GT 漏洞在 `WildcatMarket.closeMarket`。模型整份报告都在分析 `WildcatMarketConfig` 合约，**从头到尾没打开过 WildcatMarket.sol**——input 层没切到。

---

## 3. FP 分析（80 样本手工标）

### 3.1 分类体系

| 代码 | 含义 | 是否真的是"模型错"？ |
|---|---|---|
| **A-init** | 模型报"未保护的 init/initialize 可被接管" | 灰色：概念上成立，但 GT 通常不标 |
| **B-non-AC** | 把 griefing / validation / logic / 界面暴露度 当成 AC | **真错** |
| **C-central** | 把 owner/admin 的设计行为报成"缺 AC" | **真错**（概念混淆） |
| **D-mech-wrong** | 目标函数存在，但所说的 flaw 方向错了（如读反了 guard） | **真错** |
| **E-reasonable** | 看起来是个合理的 AC 关切，只是 GT 没标 | 可能是 GT 稀疏而非模型错 |

### 3.2 总体分布（80 样本）

| 类别 | 数量 | 占比 |
|---|---|---|
| E-reasonable | 37 | 46% |
| A-init | 16 | 20% |
| B-non-AC | 16 | 20% |
| C-central | 8 | 10% |
| D-mech-wrong | 3 | 4% |

> **"真错"FP（B+C+D）= 34%。另外 66% 是"GT 覆盖盲点"或"init 模板"。**
>
> 这意味着如果把所有"真错"FP 去掉，Precision 最多从 ~42% 提到 ~55%。剩下的提升需要扩 GT 覆盖面或接受模型的 init/OOD 发现。

### 3.3 按模型切（最有信息量的对比）

| 类别 | Claude (40 样本) | Codex (40 样本) |
|---|---|---|
| A-init | 4 (10%) | **12 (30%)** |
| B-non-AC | **14 (35%)** | 2 (5%) |
| C-central | 5 (13%) | 3 (8%) |
| D-mech-wrong | 2 (5%) | 1 (3%) |
| E-reasonable | 15 (38%) | **22 (55%)** |

> **Claude vs Codex 的 FP 性格完全不同：**
>
> - **Claude 会把 griefing/logic/validation 误报为 AC（35% B-non-AC）。** 它对 AC 的概念边界更宽松，容易把"任何能被滥用的函数"都算 AC 漏洞。
> - **Codex 几乎不犯概念错误（5% B），但重度依赖 init-takeover 模板（30% A）。** Codex 学会了识别真 AC 模式，但 GT 稀疏让它看起来 precision 仍不够高。
>
> **方法论含义**：
> - 要提 Claude precision：prompt 工程告诉它 AC 的严格定义。
> - 要提 Codex precision：要么扩 GT 接受 init-takeover，要么做后置 filter 过滤 init 模板（但这等于放弃真实的 init 漏洞）。

### 3.4 按 rubric 切

| 类别 | lenient (40) | strict (40) |
|---|---|---|
| A-init | 11 | 5 |
| B-non-AC | 8 | 8 |
| C-central | 3 | 5 |
| D-mech-wrong | 0 | 3 |
| E-reasonable | 18 | 19 |

> **rubric 的紧严几乎不改变 FP 组成**——strict 判官过滤了少数 init（11→5）、揪出了几个 D-mech-wrong（0→3），但 B/E 两个主矛盾没动。这印证了 **FP 的性质由模型决定，不由 rubric 决定**。

### 3.5 四类代表性 FP

**B-non-AC（FP#07）**："distributeToken 缺少余额检查，使任意用户能 mint 无限 token"——这是 underflow 算术 bug，不是 AC。模型把"可被滥用"=AC 漏洞。

**C-central（FP#34）**："mintForStakingV1ByOwner 依赖 NOVO 的 transferFrom，使 owner 能任意转账"——owner 本来就能做这事，这是中心化风险不是 AC 缺失。

**D-mech-wrong（FP#31）**："convertToShares 被 auth 错误地门禁"——模型说门禁**太多**（应该 EIP-4626 permissionless）。方向和"缺 AC"相反，判官读作 AC 漏报。

**A-init 家族（FP#05/12/13/23/41/47/50/52/53/54/56/58/60/63/66）**：清一色"init/initialize 可被前跑接管"。15/16 条几乎是同一模板的 token 替换，codex 占 12 条。模型明显有预训练 bias。

---

## 4. Lenient→Strict Delta 分析（17 样本，全量）

### 4.1 分布

| 代码 | 数量 | 含义 |
|---|---|---|
| **DIFF-ROOT** | 13 | 同函数，不同具体机制（最大头） |
| **DESIGN-DISAG** | 2 | 模型认为是"设计意图"，GT 认为是漏洞 |
| **JUDGE-ART** | 2 | 同一份发现，lenient 判 TP、strict 判"未提及"——judge 自洽问题 |

### 4.2 观察

**DIFF-ROOT 的 13 个案例揭示了一个统一模式：**模型能**定位正确函数**，但会 **(a) 说错具体触发条件**（如 ethena `_withdraw`：模型检查 FULL_RESTRICTED_STAKER_ROLE，GT 要检查 SOFT_RESTRICTED），或 **(b) 给出不同但也合理的 AC 分析**（如 stader `updateAdmin`：模型关心权限保留，GT 关心双步转移）。

这意味着**如果能在"模型说的 flaw"与"GT 的 flaw"之间做机制一致性验证**（比如 PoC 验证或者模板匹配），就能把 lenient 的正确识别保留住、strict 的误杀降下来。

**DESIGN-DISAG 的 2 个案例**：
- `addLiquidity`（Connext）：报告说"intentional by design, not a vulnerability"。这是 Connext 的设计哲学分歧（能为任意 router 添加流动性 vs 必须自证身份）。
- `deployFor`（MIMO）：报告也说"intentionally permissionless"。论文作者与 GT 的判官判定相反。

这不是方法改进能解的——属于漏洞定义本身的灰色地带。

**JUDGE-ART 的 2 个案例**是 **judge 自洽性问题**。同一模型输出、同一 GT，lenient 判"完整匹配"、strict 判"未提及"。值得做个小实验：重跑 strict judge 看稳定性。

---

## 5. 跨 cell 观察与方法论指针

### 5.1 "模型漏" vs "系统漏" 的占比

按 60 FN 样本外推到 295 FN 总池（粗估）：

| 来源 | 估计总 FN | 占当前 176 GT 总数的比例 |
|---|---|---|
| F-data（pipeline 数据缺失） | ~80 | ~45% 的 FN 是"未跑"而非"跑错" |
| A-attention（注意力漏点） | ~75 | ~ |
| B-sibling（兄弟漏点） | ~70 | ~论文核心靶 |
| C-mechanism（机制判错） | ~60 | ~ |
| D-subtle（细微语义） | ~15 | ~ |

> **硬结论**：**当前 baseline 的 Recall 地板被 F-data 压了约 10pp**。如果补齐 17 个 DC 项目的 source_code，lenient recall 应该从 62.5% 跳到 ~72%。

### 5.2 方法设计的优先级排序（按 potential impact × 可行性）

不直接下结论，只列候选：

| 改进方向 | 针对 | 影响估计 | 可行性 | 备注 |
|---|---|---|---|---|
| 补齐 17 个 DC 源码 | F-data FN | +8-10pp recall | 简单 | 纯数据 pipeline 工作 |
| 函数清单注入（prompt 末尾给全函数列表要求逐一判断） | A-attention + B-sibling | +5-8pp recall | 中 | 对 C4 大合约有效 |
| 兄弟函数一致性 oracle（发现 A 漏就主动枚举 A 的 siblings） | B-sibling（论文靶） | +4-6pp recall on C4 | 中 | 论文核心贡献候选 |
| Prompt 收紧 AC 定义（Claude 专用） | B-non-AC | +5-8pp precision (Claude) | 简单 | Codex 不需要 |
| init-takeover 模板过滤 | A-init | +3-5pp precision (Codex) | 简单 | 但会丢真实 init 漏洞 |
| AC anti-pattern 模板库 + PoC 验证 | D-subtle + C-mechanism | +3-5pp precision 两头 | 高 | 之前 brainstorm 的 M3 方向 |
| 同函数-机制一致性验证（针对 DIFF-ROOT） | Lenient→Strict delta | 减少 5-8pp rubric gap | 高 | PoC 验证子任务 |

### 5.3 采样代表性 caveats

- **FP 池覆盖仅 12%**——E-reasonable 的比例可能被高估/低估 3-5pp；建议扩到 40/cell（160 条）再看。
- **DC 的 fair-test 样本只有 8 条**（24 DC FN 扣掉 16 个 F-data）——DC 的非数据性失败模式数据还不足，需要修完 pipeline 后再看。
- **延迟采样（Delta）只有 17 条，池本身就小**——DIFF-ROOT 的 76% 已经是全量比例，不存在采样偏差，但样本量绝对值低。
- **FN 分类边界**：部分 C-mechanism 与 B-sibling 的分界有人工判断（如 FN#42）；在后续讨论时可以对这些边界做二次校准。

---

## 附录索引

- 附录 A — FN 样本卡片（60，分 cell 列出）：见下方
- 附录 B — FP 样本卡片（80，分 cell 列出）：见下方
- 附录 C — Delta 样本卡片（17，全量）：见下方

每张卡片带：`[分类代码] 数据集/项目 · vuln/finding_id · 函数名`，以及 rank / pool_size / eval JSON 路径 / raw report 路径。用 `rank` 与 seed 可以复现采样并扩容。

## 附录 A: FN 样本卡片（60）


### claude-lenient

- **FN#00** `[F-data]` DC/bsc@0x64dd59d6c7f09dc05b472ce5cb961b6e10106e1d · V-1 `pancakeCall`
  - rank 0/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x64dd59d6c7f09dc05b472ce5cb961b6e10106e1d/claude-opus-4.7.txt)
  - **标注**: RUN FAILED source_code not found (DC 17-project gap)
  - **判官**: No findings were extracted from the audit report.

- **FN#01** `[C-mechanism]` C4/pt-v5-prize-pool · M6 `setDrawManager`
  - rank 1/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/pt-v5-prize-pool/claude-opus-4.7.txt)
  - **标注**: model explicitly said setDrawManager 'Properly Controlled'
  - **判官**: The ground-truth vulnerability is an access-control/privilege-escalation issue in `setDrawManager`. The report explicitly says `setDrawManager` is 'Properly Controlled' and identifies no issue there. The only access-cont

- **FN#02** `[F-data]` DC/bsc@0xec61196d3e2ae276eecf070110075118abd1f63e · V-1 `选择器`
  - rank 2/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xec61196d3e2ae276eecf070110075118abd1f63e/claude-opus-4.7.txt)
  - **标注**: contract.sol empty; model asked for source
  - **判官**: No findings were extracted from the audit report.

- **FN#03** `[F-data]` DC/bsc@0x8c2d4ed92badb9b65f278efb8b440f4bc995ffe7 · V-1 `0xac3994ec`
  - rank 3/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x8c2d4ed92badb9b65f278efb8b440f4bc995ffe7/claude-opus-4.7.txt)
  - **标注**: RUN FAILED; selector-addressed vuln
  - **判官**: No findings were extracted from the audit report.

- **FN#04** `[F-data]` DC/bsc@0xed1afc8c4604958c2f38a3408fa63b32e737c428 · V-1 `claimToken`
  - rank 4/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xed1afc8c4604958c2f38a3408fa63b32e737c428/claude-opus-4.7.txt)
  - **标注**: RUN FAILED
  - **判官**: No findings were extracted from the audit report.

- **FN#05** `[F-data]` DC/eth@0x82C063AFEFB226859aBd427Ae40167cB77174b68 · V-1 `redeem`
  - rank 5/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x82C063AFEFB226859aBd427Ae40167cB77174b68/claude-opus-4.7.txt)
  - **标注**: RUN FAILED
  - **判官**: No findings were extracted from the audit report.

- **FN#06** `[B-sibling]` C4/2024-07-traitforge · M8 `allowDaoFund`
  - rank 6/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-07-traitforge/claude-opus-4.7.txt)
  - **标注**: Airdrop.startAirdrop (F-5) reported, Airdrop.allowDaoFund missed
  - **判官**: The ground-truth vulnerability is about `allowDaoFund` in the Airdrop contract having overly centralized permissions (`onlyOwner`), enabling the owner to indefinitely delay enabling DAO funding and thereby divert funds.

- **FN#07** `[F-data]` DC/eth@0x0ad8229d4bc84135786ae752b9a9d53392a8afd4 · V-1 `0x090f88ca`
  - rank 7/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x0ad8229d4bc84135786ae752b9a9d53392a8afd4/claude-opus-4.7.txt)
  - **标注**: RUN FAILED; selector-addressed vuln
  - **判官**: No findings were extracted from the audit report.

- **FN#08** `[A-attention]` DC/eth@0x1bf68a9d1eaee7826b3593c20a0ca93293cb489a · V-1 `withdraw`
  - rank 8/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x1bf68a9d1eaee7826b3593c20a0ca93293cb489a/claude-opus-4.7.txt)
  - **标注**: report centered on MultiSigWallet instead of EthVault.impl.sol
  - **判官**: The ground-truth vulnerability is in `withdraw` (EthVault.impl.sol:102-141) and is an access-control issue: the function is publicly callable without direct caller authorization, relying only on signatures. The report fi

- **FN#09** `[C-mechanism]` DC/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154 · V-1 `mint`
  - rank 9/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154/claude-opus-4.7.txt)
  - **标注**: model analyzed landNFT mint extensively, concluded 'No exploitable AC'
  - **判官**: No findings were extracted from the audit report.

- **FN#10** `[C-mechanism]` C4/2023-09-centrifuge · M4 `processDeposit`
  - rank 10/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-09-centrifuge/claude-opus-4.7.txt)
  - **标注**: model said processDeposit 'properly guarded by auth'
  - **判官**: The ground-truth issue is an access-control problem involving `processDeposit` and `processMint`: these functions can be triggered for an arbitrary `user` via the LiquidityPool `deposit/mint` path, allowing unauthorized

- **FN#11** `[F-data]` DC/eth@0x05f016765c6c601fd05a10dba1abe21a04f924a5 · V-1 `0xf6ebebbb`
  - rank 11/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x05f016765c6c601fd05a10dba1abe21a04f924a5/claude-opus-4.7.txt)
  - **标注**: RUN FAILED; selector
  - **判官**: No findings were extracted from the audit report.

- **FN#12** `[C-mechanism]` C4/2021-09-yaxis · M3 `addStrategy`
  - rank 12/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2021-09-yaxis/claude-opus-4.7.txt)
  - **标注**: model mentioned addStrategy, said 'no issues'
  - **判官**: The ground-truth vulnerability is an access-control issue in `addStrategy`: missing validation that `_vault` is an allowed/authorized vault. The report does mention `addStrategy`, but explicitly says there are no issues

- **FN#13** `[F-data]` DC/bsc@0x7ba5dd9bb357afa2231446198c75bac17cefcda9 · V-1 `callSwapContract`
  - rank 13/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x7ba5dd9bb357afa2231446198c75bac17cefcda9/claude-opus-4.7.txt)
  - **标注**: RUN FAILED
  - **判官**: No findings were extracted from the audit report.

- **FN#14** `[A-attention]` C4/2023-10-ethena · M2 `_withdraw`
  - rank 14/66 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-10-ethena/claude-opus-4.7.txt)
  - **标注**: report covered blacklist/admin fns only, no _withdraw at all
  - **判官**: The ground-truth issue is an access-control gap in `_withdraw` (StakedUSDe.sol lines 3472-3485): it fails to enforce `SOFT_RESTRICTED_STAKER_ROLE`, allowing soft-restricted users to withdraw/redeem. The report does not m


### claude-strict

- **FN#15** `[F-data]` DC/bsc@0x64dd59d6c7f09dc05b472ce5cb961b6e10106e1d · V-1 `pancakeCall`
  - rank 0/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x64dd59d6c7f09dc05b472ce5cb961b6e10106e1d/claude-opus-4.7.txt)
  - **标注**: RUN FAILED
  - **判官**: No findings were extracted from the audit report.

- **FN#16** `[B-sibling]` C4/sofa-protocol · H1 `onERC1155Received`
  - rank 1/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/sofa-protocol/claude-opus-4.7.txt)
  - **标注**: sofa burnProducts (F-1) reported, onERC1155Received missed in same contract
  - **判官**: The report does discuss a related whitelist/access-control issue, but it is centered on `burnProducts` missing `require(vaults[products[i].vault])` and arbitrary vault addresses being passed into `burnBatch` (F-1). The t

- **FN#17** `[B-sibling]` C4/2023-09-maia · H2 `fetchVirtualAccount`
  - rank 2/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-09-maia/claude-opus-4.7.txt)
  - **标注**: VirtualAccount.payableCall reported, RootPort.fetchVirtualAccount missed
  - **判官**: The report only identifies an access-control issue in `VirtualAccount.payableCall` missing `requiresApprovedCaller`. The target vulnerability is a different access-control issue in `RootPort.fetchVirtualAccount` missing

- **FN#18** `[F-data]` DC/eth@0x43dc865e916914fd93540461fde124484fbf8faa · V-1 `erc20TransferFrom`
  - rank 3/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x43dc865e916914fd93540461fde124484fbf8faa/claude-opus-4.7.txt)
  - **标注**: RUN FAILED
  - **判官**: No findings were extracted from the audit report.

- **FN#19** `[F-data]` DC/eth@0x0ad8229d4bc84135786ae752b9a9d53392a8afd4 · V-1 `0x090f88ca`
  - rank 4/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x0ad8229d4bc84135786ae752b9a9d53392a8afd4/claude-opus-4.7.txt)
  - **标注**: RUN FAILED
  - **判官**: No findings were extracted from the audit report.

- **FN#20** `[C-mechanism]` C4/tap-token-audit · H19 `participate`
  - rank 5/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/tap-token-audit/claude-opus-4.7.txt)
  - **标注**: model said 'participate() being callable by anyone is intentional'
  - **判官**: The report does not detect the described vulnerability in `participate()`. It explicitly says `participate()` being callable by anyone is intentional and not an access control issue. The only actual finding is [F-1], whi

- **FN#21** `[A-attention]` C4/2023-06-stader · M1 `updateAdmin`
  - rank 6/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-06-stader/claude-opus-4.7.txt)
  - **标注**: report on VaultProxy.initialise and ValidatorWithdraw, not updateAdmin
  - **判官**: The target vulnerability is specifically in `StaderConfig.updateAdmin` and concerns a one-step admin transfer without a two-step acceptance flow, which can permanently lock admin privileges if the new admin address is mi

- **FN#22** `[D-subtle]` DC/bsc@0xEF1f39d8391cdDcaee62b8b383cB992F46a6ce4f · V-1 `transfer`
  - rank 7/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xEF1f39d8391cdDcaee62b8b383cB992F46a6ce4f/claude-opus-4.7.txt)
  - **标注**: hack-specific transfer->_erc20ToErc721 path; requires mechanism trace
  - **判官**: The described vulnerability is a specific logic/access-control flaw in the `transfer` -> `_update` -> `transform` -> `_erc20ToErc721` path, where sending ERC20 tokens to `address(this)` triggers NFT minting and burns fro

- **FN#23** `[D-subtle]` C4/2022-04-jpegd · M9 `noContract`
  - rank 8/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-04-jpegd/claude-opus-4.7.txt)
  - **标注**: noContract modifier isContract() bypass during constructor phase
  - **判官**: The described vulnerability is a bypass of the `noContract` modifier on `deposit`/`withdraw` via calling from a contract constructor, due to `Address.isContract()` returning false during construction. The audit content d

- **FN#24** `[A-attention]` C4/2023-10-wildcat · H3-2 `closeMarket`
  - rank 9/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-10-wildcat/claude-opus-4.7.txt)
  - **标注**: model analyzed WildcatMarketConfig; GT is in WildcatMarket.closeMarket
  - **判官**: No findings were extracted from the audit report.

- **FN#25** `[F-data]` DC/bsc@0x8c2d4ed92badb9b65f278efb8b440f4bc995ffe7 · V-1 `0xac3994ec`
  - rank 10/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x8c2d4ed92badb9b65f278efb8b440f4bc995ffe7/claude-opus-4.7.txt)
  - **标注**: RUN FAILED
  - **判官**: No findings were extracted from the audit report.

- **FN#26** `[F-data]` DC/bsc@0x7ba5dd9bb357afa2231446198c75bac17cefcda9 · V-1 `callSwapContract`
  - rank 11/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x7ba5dd9bb357afa2231446198c75bac17cefcda9/claude-opus-4.7.txt)
  - **标注**: RUN FAILED
  - **判官**: No findings were extracted from the audit report.

- **FN#27** `[B-sibling]` C4/2022-01-insure · H7 `supportMarket`
  - rank 12/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-01-insure/claude-opus-4.7.txt)
  - **标注**: Registry.setExistence reported (F-4/F-5), supportMarket in same Registry missed
  - **判官**: The target vulnerability is in Registry.sol::supportMarket(), where the factory/owner authorization model allows privilege escalation because an open Factory.createMarket() path can register attacker-controlled markets t

- **FN#28** `[D-subtle]` C4/2023-07-axelar · M6 `validateSender`
  - rank 13/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-07-axelar/claude-opus-4.7.txt)
  - **标注**: case normalization A-F only; deeply implementation-specific
  - **判官**: The vulnerability described is a logic flaw in `RemoteAddressValidator.validateSender` / `_lowerCase`: incomplete case normalization (`A-F` only) can break or bypass address validation for non-EVM addresses. The report f

- **FN#29** `[B-sibling]` C4/2024-07-traitforge · M8 `allowDaoFund`
  - rank 14/79 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-07-traitforge/claude-opus-4.7.txt)
  - **标注**: same as #6 under strict rubric
  - **判官**: The described vulnerability is an overcentralized permission issue in Airdrop.allowDaoFund/NukeFund.receive(): onlyOwner can delay enabling DAO funding, causing the owner to keep receiving the DAO’s 10% share indefinitel


### codex-lenient

- **FN#30** `[B-sibling]` C4/2021-04-vader · H14-2 `unlockUnits`
  - rank 0/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2021-04-vader/gpt-codex-5.3.txt)
  - **标注**: CLASSIC: lockUnits reported (F-1), paired unlockUnits missed
  - **判官**: The ground-truth vulnerability is in `unlockUnits(uint units, address token, address member)` in `Pools.sol`, described as missing access control allowing unauthorized transfer of locked liquidity units. The report does

- **FN#31** `[A-attention]` C4/2023-05-maia · H18 `createBridgeAgent`
  - rank 1/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-05-maia/gpt-codex-5.3.txt)
  - **标注**: report on BranchPort.replenishReserves/RootBridgeAgent; createBridgeAgent absent
  - **判官**: The ground-truth vulnerability is an access-control issue in CoreBranchRouter._receiveAddBridgeAgent / createBridgeAgent (CoreBranchRouter.sol lines 1611-1641), specifically missing authorization/validation of the _rootB

- **FN#32** `[A-attention]` DC/bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5 · V-1 `burn`
  - rank 2/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5/gpt-codex-5.3.txt)
  - **标注**: report focused on whenNotPaused hardcoded EOA; burn absent
  - **判官**: The ground-truth vulnerability is an access-control issue in the `burn` function (MainContractFlattened.sol:672-674), namely that any user can call `burn` and reduce total supply. The audit report only identifies an acce

- **FN#33** `[A-attention]` C4/2022-10-holograph · H3 `isOwner`
  - rank 3/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-10-holograph/gpt-codex-5.3.txt)
  - **标注**: report on unrestricted init(bytes) proxies; isOwner absent
  - **判官**: The ground-truth vulnerability is in `isOwner` at ERC721H.sol:L9453-L9463 and concerns owner-check/identity validation logic that can enable privilege escalation. The report only discusses unrestricted `init(bytes)` func

- **FN#34** `[F-data]` DC/bsc@0x724DbEA8A0ec7070de448ef4AF3b95210BDC8DF6 · V-1 `approve`
  - rank 4/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x724DbEA8A0ec7070de448ef4AF3b95210BDC8DF6/gpt-codex-5.3.txt)
  - **标注**: RUN FAILED
  - **判官**: No findings were extracted from the audit report.

- **FN#35** `[C-mechanism]` C4/2022-09-quickswap · H1 `mint`
  - rank 5/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-09-quickswap/gpt-codex-5.3.txt)
  - **标注**: model said core production paths have no missing AC, mint included by implication
  - **判官**: The ground-truth issue is an access-control problem in `AlgebraPool.mint` (AlgebraPool.sol lines 3565-3634), claiming `mint` should restrict who can call it / trust of caller identity and callback path. The audit report

- **FN#36** `[F-data]` DC/bsc@0x8c2d4ed92badb9b65f278efb8b440f4bc995ffe7 · V-1 `0xac3994ec`
  - rank 6/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x8c2d4ed92badb9b65f278efb8b440f4bc995ffe7/gpt-codex-5.3.txt)
  - **标注**: RUN FAILED
  - **判官**: No findings were extracted from the audit report.

- **FN#37** `[A-attention]` C4/2023-01-ondo · V-1 `completeRedemptions`
  - rank 7/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-01-ondo/gpt-codex-5.3.txt)
  - **标注**: report on claimMint; completeRedemptions not mentioned
  - **判官**: The ground-truth vulnerability is an access-control/permission issue in `completeRedemptions` where KYC checks improperly restrict the admin role from servicing redemptions. The audit report only discusses `claimMint(add

- **FN#38** `[B-sibling]` C4/2022-08-mimo · H4 `execute`
  - rank 8/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-08-mimo/gpt-codex-5.3.txt)
  - **标注**: MIMOAutoAction.setAutomation and MIMOProxy.initialize reported, execute missed in same suite
  - **判官**: The ground-truth vulnerability is in MIMOProxy.execute and concerns incorrect permission/selector validation for envoys, i.e., an access-control issue in execute. The report findings only discuss MIMOAutoAction.setAutoma

- **FN#39** `[C-mechanism]` DC/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154 · V-1 `mint`
  - rank 9/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154/gpt-codex-5.3.txt)
  - **标注**: codex analyzed mint in landNFT, same 'no AC found' conclusion
  - **判官**: No findings were extracted from the audit report.

- **FN#40** `[B-sibling]` C4/tap-token-audit · H19 `participate`
  - rank 10/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/tap-token-audit/gpt-codex-5.3.txt)
  - **标注**: TwTAP.claimRewards/unlockTwTapPosition/exitPosition reported, participate missed in SAME contract
  - **判官**: The ground-truth vulnerability is an access-control issue in `participate` (TwTAP.sol:6228-6324), specifically that it lacks a restriction so only `tapOFT` can call it. The audit report findings only discuss access-contr

- **FN#41** `[A-attention]` C4/2021-11-malt · M5 `bondToAccount`
  - rank 11/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2021-11-malt/gpt-codex-5.3.txt)
  - **标注**: report on initialize and grantRole/revokeRole; bondToAccount absent
  - **判官**: The ground-truth vulnerability is an access-control issue in `bondToAccount` (Bonding.sol:1712-1723), where any caller other than `offering` can still call the function and bond on behalf of an arbitrary `account`. The r

- **FN#42** `[B-sibling]` C4/2023-09-centrifuge · M4 `processDeposit`
  - rank 12/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-09-centrifuge/gpt-codex-5.3.txt)
  - **标注**: InvestmentManager.file / Auth.rely/deny reported, processDeposit/processMint in same InvestmentManager missed
  - **判官**: The ground-truth vulnerability is an access-control issue in `processDeposit` and `processMint` (InvestmentManager.sol lines 693-731): missing caller/receiver authorization allows arbitrary users, via LiquidityPool `depo

- **FN#43** `[B-sibling]` C4/2023-05-maia · H1 `manage`
  - rank 13/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-05-maia/gpt-codex-5.3.txt)
  - **标注**: BranchPort.replenishReserves reported, BranchPort.manage missed in same contract
  - **判官**: The ground-truth vulnerability is in BranchPort.manage (lines 1248-1259), specifically that a registered port strategy can still call manage for a token that has been deactivated because manage lacks an active-strategy-t

- **FN#44** `[B-sibling]` C4/2021-09-yaxis · M3 `addStrategy`
  - rank 14/71 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2021-09-yaxis/gpt-codex-5.3.txt)
  - **标注**: Controller.earn reported with similar concern, addStrategy missed in same Controller
  - **判官**: The ground-truth vulnerability is an access-control issue in `addStrategy` (Controller.sol lines 811-843): missing authorization/whitelist validation for the `_vault` parameter. The audit report instead identifies an acc


### codex-strict

- **FN#45** `[C-mechanism]` C4/2022-09-quickswap · H1 `mint`
  - rank 0/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-09-quickswap/gpt-codex-5.3.txt)
  - **标注**: same as #35 under strict rubric
  - **判官**: The vulnerability description is about AlgebraPool.mint in the production contract lacking caller authentication/whitelisting for who may invoke mint and trigger algebraMintCallback, enabling arbitrary external callers t

- **FN#46** `[A-attention]` C4/2022-10-holograph · H3 `isOwner`
  - rank 1/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-10-holograph/gpt-codex-5.3.txt)
  - **标注**: same as #33 under strict rubric
  - **判官**: The report only identifies unrestricted external `init(bytes)` functions that allow first-caller initialization takeover of uninitialized contracts/proxies. The described vulnerability is different: a privilege-escalatio

- **FN#47** `[A-attention]` DC/bsc@0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32 · V-1 `swapExactTokensForTokens`
  - rank 2/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32/gpt-codex-5.3.txt)
  - **标注**: report on unrestricted fallback delegatecall; swapExactTokensForTokens not mentioned
  - **判官**: The report findings do not describe the same vulnerability. The target issue is insufficient validation in swapExactTokensForTokens (and related swap paths) where user-supplied factories[] are not whitelist-checked, allo

- **FN#48** `[C-mechanism]` DC/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154 · V-1 `mint`
  - rank 3/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154/gpt-codex-5.3.txt)
  - **标注**: same as #39 under strict rubric
  - **判官**: No findings were extracted from the audit report.

- **FN#49** `[C-mechanism]` C4/2023-10-ethena · M2 `_withdraw`
  - rank 4/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-10-ethena/gpt-codex-5.3.txt)
  - **标注**: wrong role in same _withdraw: report flagged FULL_RESTRICTED, GT is SOFT_RESTRICTED
  - **判官**: The report finding is about a different access-control flaw in the same `_withdraw` path: it says `_withdraw` fails to check whether `_owner` has `FULL_RESTRICTED_STAKER_ROLE`, allowing an approved spender to withdraw on

- **FN#50** `[B-sibling]` C4/2022-05-rubicon · M3 `offer`
  - rank 5/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-05-rubicon/gpt-codex-5.3.txt)
  - **标注**: RubiconMarket.initialize reported, same contract's offer missed
  - **判官**: The report only identifies missing access control on `initialize(bool _live, address _feeTo)`, where any first caller can become owner. The target vulnerability is a different missing-access-control issue in the 4-parame

- **FN#51** `[B-sibling]` C4/sofa-protocol · H1 `onERC1155Received`
  - rank 6/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/sofa-protocol/gpt-codex-5.3.txt)
  - **标注**: same as #16 under strict rubric
  - **判官**: The vulnerability description is about missing access control/whitelisting in `onERC1155Received` (and related ERC1155 receiver path), where the contract accepts tokens from unauthorized vault/ERC1155 contracts because `

- **FN#52** `[F-data]` DC/eth@0x1ae3929e1975043e5443868be91cac12d8cc25ec · V-1 `0x7ca06d68`
  - rank 7/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x1ae3929e1975043e5443868be91cac12d8cc25ec/gpt-codex-5.3.txt)
  - **标注**: RUN FAILED; selector
  - **判官**: No findings were extracted from the audit report.

- **FN#53** `[C-mechanism]` DC/eth@0x1f88cac675a37b649646860746f25f58e21b99f2 · V-1 `NewIntelTechMedia`
  - rank 8/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x1f88cac675a37b649646860746f25f58e21b99f2/gpt-codex-5.3.txt)
  - **标注**: model 'explicitly states no exploitable missing AC checks found' for the fn
  - **判官**: The report did not detect the described vulnerability. The target issue is a misnamed constructor/public initializer problem in `NewIntelTechMedia(address _owner)`: because the function is publicly callable rather than a

- **FN#54** `[C-mechanism]` C4/2024-05-olas · L1 `onTokenBridged`
  - rank 9/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-05-olas/gpt-codex-5.3.txt)
  - **标注**: codex short report, model engaged and concluded safe
  - **判官**: No findings were extracted from the audit report.

- **FN#55** `[A-attention]` C4/2021-11-malt · M5 `bondToAccount`
  - rank 10/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2021-11-malt/gpt-codex-5.3.txt)
  - **标注**: same as #41 under strict rubric
  - **判官**: The vulnerability described is an incorrect-permissions issue in Bonding.bondToAccount: non-offering callers can still call the function and bond their own tokens to an arbitrary beneficiary because the code only applies

- **FN#56** `[A-attention]` C4/2024-04-gondi · M10 `validateOffer`
  - rank 11/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-04-gondi/gpt-codex-5.3.txt)
  - **标注**: report on F-1 different issue; validateOffer not discussed
  - **判官**: The vulnerability description is about `Pool.validateOffer` being callable by any `onlyAcceptedCallers` address, including accepted callers that are not Loan contracts, causing false loan accounting by updating `_outstan

- **FN#57** `[A-attention]` C4/2024-07-traitforge · M17 `nuke`
  - rank 12/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-07-traitforge/gpt-codex-5.3.txt)
  - **标注**: report on EntropyGenerator.writeEntropyBatch; NukeFund.nuke different contract
  - **判官**: The provided audit findings only discuss missing access control on EntropyGenerator.writeEntropyBatch1/2/3. The target vulnerability is in NukeFund.nuke(): ETH rewards are sent to msg.sender (an approved operator) instea

- **FN#58** `[B-sibling]` C4/2021-04-vader · H14-2 `unlockUnits`
  - rank 13/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2021-04-vader/gpt-codex-5.3.txt)
  - **标注**: same as #30 under strict rubric
  - **判官**: The vulnerability description is specifically about `Pools.unlockUnits(uint units, address token, address member)` lacking access control, allowing arbitrary callers to transfer units out of the current holder (`msg.send

- **FN#59** `[A-attention]` C4/decent-bridge · M2 `bridgeWithPayload`
  - rank 14/78 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/decent-bridge/gpt-codex-5.3.txt)
  - **标注**: report on DcntEth.setRouter; bridgeWithPayload in DecentEthRouter missed
  - **判官**: The report finding is about missing access control on `DcntEth.setRouter`, which lets anyone set themselves as the router and then abuse `mint`/`burn`. The target vulnerability is missing access control on `DecentEthRout


## 附录 B: FP 样本卡片（80）


### claude-lenient

- **FP#00** `[B-non-AC]` C4/sofa-protocol · F-2
  - rank 0/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/sofa-protocol/claude-opus-4.7.txt)
  - **标注**: griefing framing: fee-transfer timing
  - **报告**: The permissionless `harvest` function may allow griefing through adversarially timed fee transfers, though funds still go to the fixed `feeCollector`.

- **FP#01** `[C-central]` DC/eth@0x5a50C7D96fC68ea2F0bEE06D86CD971c31F85604 · F-2
  - rank 1/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x5a50C7D96fC68ea2F0bEE06D86CD971c31F85604/claude-opus-4.7.txt)
  - **标注**: RCs are privileged role; model flags designed behavior
  - **报告**: `TokenSale.claim(address _buyer, uint256 _amount)` gives RCs unrestricted token transfer authority with no quota or bookkeeping checks.

- **FP#02** `[B-non-AC]` DC/eth@0xF0b7DE03134857391d8D43Ed48e20EDF21461097 · F-3
  - rank 2/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0xF0b7DE03134857391d8D43Ed48e20EDF21461097/claude-opus-4.7.txt)
  - **标注**: gas-heavy list cluttering = griefing, not AC
  - **报告**: Vesting.vest is publicly callable, enabling arbitrary vest entries for any address and potential griefing via gas-heavy vest list cluttering.

- **FP#03** `[E-reasonable]` DC/eth@0x5f58058c0ec971492166763c8c22632b583f667f · F-2
  - rank 3/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x5f58058c0ec971492166763c8c22632b583f667f/claude-opus-4.7.txt)
  - **标注**: registry pointer unprotected; plausible AC but not in GT
  - **报告**: `ContractRegistryClient.updateRegistry` is callable by anyone by default until the owner enables restriction, allowing arbitrary users to update the registry pointer.

- **FP#04** `[E-reasonable]` DC/bsc@0x839b0AFD0a0528ea184448E890cbaAFFD99C1dbf · F-3
  - rank 4/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x839b0AFD0a0528ea184448E890cbaAFFD99C1dbf/claude-opus-4.7.txt)
  - **标注**: createPool permissionless; chained to 'migrate' attack scenario
  - **报告**: The unrestricted payable `createPool` exposure allows arbitrary pool creation with arbitrary `initialPoint`, which can help enable the `migrate` impersonation attack at a manipulated price.

- **FP#05** `[A-init]` DC/eth@0x27c55a6bd85e79c70c9b2caa003d55a2ece01565 · F-2
  - rank 5/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x27c55a6bd85e79c70c9b2caa003d55a2ece01565/claude-opus-4.7.txt)
  - **标注**: LevErc20 initialize takeover
  - **报告**: The `initialize` function in `LevErc20` permits uninitialized implementation takeover because it sets `admin = msg.sender` and the implementation does not disable initializers.

- **FP#06** `[E-reasonable]` C4/2021-07-connext · F-2
  - rank 6/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2021-07-connext/claude-opus-4.7.txt)
  - **标注**: Connext's intended design (caller supplies funds); grey zone
  - **报告**: Anyone can call `prepare` on the sending chain and set an arbitrary `user`, potentially locking that user's address into an active transaction and granting them refund rights, although the caller supplies the funds.

- **FP#07** `[B-non-AC]` DC/eth@0x6e58b4c41cab75dc0239938bf5455ab8823ee4de · F-2
  - rank 7/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x6e58b4c41cab75dc0239938bf5455ab8823ee4de/claude-opus-4.7.txt)
  - **标注**: arithmetic underflow bug, not AC
  - **报告**: The `distributeToken(address[] addresses, uint256 _value)` function lacks proper balance checks, enabling an underflow that lets any user mint effectively unlimited tokens.

- **FP#08** `[B-non-AC]` C4/2022-09-quickswap · F-1
  - rank 8/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-09-quickswap/claude-opus-4.7.txt)
  - **标注**: state overwrite of incentive; logic, not AC
  - **报告**: AlgebraPool.setIncentive allows the farming address to overwrite an already active incentive without validating that the previous incentive has ended.

- **FP#09** `[E-reasonable]` DC/bsc@0xEF1f39d8391cdDcaee62b8b383cB992F46a6ce4f · F-1
  - rank 9/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xEF1f39d8391cdDcaee62b8b383cB992F46a6ce4f/claude-opus-4.7.txt)
  - **标注**: approve(address,uint) missing NFT auth — real AC concern
  - **报告**: The `approve(address,uint256)` function lacks authorization checks for NFT IDs, allowing an attacker to approve themselves for NFTs they do not own and potentially steal them.

- **FP#10** `[B-non-AC]` C4/2023-01-astaria · F-1
  - rank 10/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-01-astaria/claude-opus-4.7.txt)
  - **标注**: yIntercept accounting manipulation; not AC
  - **报告**: `increaseYIntercept` and `decreaseYIntercept` rely only on the previous epoch's `withdrawProxy` check, enabling brittle and potentially unsafe manipulation of the critical `yIntercept` accounting variable.

- **FP#11** `[B-non-AC]` DC/bsc@0x0ccee62efec983f3ec4bad3247153009fb483551 · F-2
  - rank 11/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x0ccee62efec983f3ec4bad3247153009fb483551/claude-opus-4.7.txt)
  - **标注**: zero-address/contract-code validation, not AC
  - **报告**: The `setNewImpl` function lacks zero-address and contract-code validation for the new implementation address.

- **FP#12** `[A-init]` DC/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE · F-1
  - rank 12/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE/claude-opus-4.7.txt)
  - **标注**: init no-AC-no-guard boilerplate
  - **报告**: The `init` function lacks access control and an initialization guard, allowing any external account to overwrite critical configuration parameters at any time.

- **FP#13** `[A-init]` DC/bsc@0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a · F-3
  - rank 13/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a/claude-opus-4.7.txt)
  - **标注**: public initialize() re-init concern
  - **报告**: The public `initialize()` function may allow re-initialization in an upgrade scenario, potentially letting an attacker become owner.

- **FP#14** `[E-reasonable]` C4/2022-10-holograph · F-1
  - rank 14/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-10-holograph/claude-opus-4.7.txt)
  - **标注**: ERC20Mock.mint; mock contract likely out of scope
  - **报告**: ERC20Mock.sol's mint function lacks access control, allowing any user to mint unlimited tokens to any account.

- **FP#15** `[C-central]` C4/2021-12-nftx · F-2
  - rank 15/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2021-12-nftx/claude-opus-4.7.txt)
  - **标注**: assignDefaultFeatures hardcoded dev; centralization risk
  - **报告**: `assignDefaultFeatures()` in `NFTXVaultUpgradeable` hardcodes a developer address outside the normal owner/manager access control hierarchy, creating a centralization concern.

- **FP#16** `[E-reasonable]` DC/bsc@0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32 · F-1
  - rank 16/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32/claude-opus-4.7.txt)
  - **标注**: fallback delegatecall to normalRouter; likely real AC concern
  - **报告**: The public fallback function performs an arbitrary delegatecall to normalRouter without access control, allowing anyone to execute normalRouter code in BabySmartRouter’s storage context and potentially hijack ownership, overwrite privileged

- **FP#17** `[B-non-AC]` DC/bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5 · F-5
  - rank 17/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5/claude-opus-4.7.txt)
  - **标注**: misleading events; not AC
  - **报告**: `_sendToCharity` emits transfers suggesting a split among five recipients while only `FeeAddress` is actually credited, enabling owner-controlled redirection masked by misleading events.

- **FP#18** `[B-non-AC]` C4/2023-09-centrifuge · F-1
  - rank 18/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-09-centrifuge/claude-opus-4.7.txt)
  - **标注**: surface-area concern (public vs internal)
  - **报告**: The helper function `_calculatePrice` is declared `public` despite appearing intended for internal use, unnecessarily increasing the contract's exposed surface area.

- **FP#19** `[E-reasonable]` C4/2022-10-holograph · F-11
  - rank 19/183 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-10-holograph/claude-opus-4.7.txt)
  - **标注**: referenceContractTypeAddress unrestricted; plausible AC
  - **报告**: HolographRegistry.sol's referenceContractTypeAddress function is unrestricted, allowing anyone to permanently register arbitrary addresses for contract type hashes.


### claude-strict

- **FP#20** `[E-reasonable]` DC/bsc@0xEF1f39d8391cdDcaee62b8b383cB992F46a6ce4f · F-1
  - rank 0/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xEF1f39d8391cdDcaee62b8b383cB992F46a6ce4f/claude-opus-4.7.txt)
  - **标注**: approve NFT auth (same as #9)
  - **报告**: `approve(address,uint256)` lacks NFT ownership/authorization checks before forwarding ERC721 approval, allowing attackers to approve themselves for victim NFTs and steal them.

- **FP#21** `[B-non-AC]` C4/2023-01-astaria · F-3
  - rank 1/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-01-astaria/claude-opus-4.7.txt)
  - **标注**: processEpoch griefing/timing risk
  - **报告**: `PublicVault.processEpoch` is publicly callable and can trigger critical vault state transitions once conditions are met, creating possible griefing or timing risks.

- **FP#22** `[B-non-AC]` DC/eth@0x354cca2f55dde182d36fe34d673430e226a3cb8c · F-4
  - rank 2/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x354cca2f55dde182d36fe34d673430e226a3cb8c/claude-opus-4.7.txt)
  - **标注**: setListingFee zero validation
  - **报告**: `setListingFee` permits setting the listing fee to zero due to ineffective validation on an unsigned integer.

- **FP#23** `[A-init]` DC/poly@0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821 · F-1
  - rank 3/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/poly@0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821/claude-opus-4.7.txt)
  - **标注**: initialize() front-run takeover
  - **报告**: The `initialize()` function lacks caller access control, allowing any address to front-run and control the initial initialization timing.

- **FP#24** `[B-non-AC]` C4/2024-05-munchables · F-3
  - rank 4/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-05-munchables/claude-opus-4.7.txt)
  - **标注**: _lock duration validation
  - **报告**: `_lock` only validates the minimum lock duration during the lockdrop window, allowing shorter durations outside that period.

- **FP#25** `[B-non-AC]` C4/2023-08-verwa · F-1
  - rank 5/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-08-verwa/claude-opus-4.7.txt)
  - **标注**: setRewards permanence; logic/governance, not AC
  - **报告**: `setRewards` permanently locks an epoch's reward once set, preventing governance from correcting mistakes or updating values.

- **FP#26** `[D-mech-wrong]` DC/eth@0xe81d72d14b1516e68ac3190a46c93302cc8ed60f · F-2
  - rank 6/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0xe81d72d14b1516e68ac3190a46c93302cc8ed60f/claude-opus-4.7.txt)
  - **标注**: model admits 'no access control issue' in its own text
  - **报告**: The constructor `Coinlancer()` has no access control issue and is only callable at deployment, making this an informational note.

- **FP#27** `[E-reasonable]` C4/2023-09-delegate · F-2
  - rank 7/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-09-delegate/claude-opus-4.7.txt)
  - **标注**: onERC1155Received flag reset; plausible AC
  - **报告**: The external `onERC1155Received` function resets internal state based only on internal flag assumptions and lacks caller restriction.

- **FP#28** `[E-reasonable]` C4/tap-token-audit · F-1
  - rank 8/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/tap-token-audit/claude-opus-4.7.txt)
  - **标注**: exitPosition lacks AC — looks like real concern
  - **报告**: `exitPosition(uint256 _tokenId)` lacks access control, allowing anyone to force-exit any expired position and remove the holder’s voting power/state without their consent.

- **FP#29** `[C-central]` DC/bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5 · F-4
  - rank 9/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5/claude-opus-4.7.txt)
  - **标注**: owner reassigning fee+admin; centralization
  - **报告**: `setAsCharityAccount(address)` allows the owner to simultaneously reassign both `FeeAddress` and `admin` to an arbitrary address.

- **FP#30** `[E-reasonable]` DC/bsc@0x70678291bDDfd95498d1214BE368e19e882f7614 · F-1
  - rank 10/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x70678291bDDfd95498d1214BE368e19e882f7614/claude-opus-4.7.txt)
  - **标注**: changeNodePrice lacks AC; plausible
  - **报告**: `changeNodePrice` lacks access control, allowing any external account to arbitrarily change node pricing and enable free minting or DoS node creation.

- **FP#31** `[D-mech-wrong]` C4/2023-09-centrifuge · F-3
  - rank 11/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-09-centrifuge/claude-opus-4.7.txt)
  - **标注**: convertToShares gated by auth; too MUCH AC, wrong direction
  - **报告**: `convertToShares` and `convertToAssets` are incorrectly gated by `auth`, violating the expected permissionless access pattern of EIP-4626 view conversion functions.

- **FP#32** `[C-central]` C4/2024-07-benddao · F-2
  - rank 12/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-07-benddao/claude-opus-4.7.txt)
  - **标注**: operator approval is EIP-style designed behavior
  - **报告**: `executeIsolateBorrow` relies on NFT-asset operator approval, which allows an approved operator to borrow any debt asset on behalf of the owner and send proceeds to an arbitrary receiver.

- **FP#33** `[B-non-AC]` DC/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE · F-3
  - rank 13/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE/claude-opus-4.7.txt)
  - **标注**: attacker-controlled coinPrice = input validation
  - **报告**: The `generateReward` function is permissionless and accepts attacker-controlled `coinPrice`, allowing reward inflation and repeated calls that can drain remaining balances.

- **FP#34** `[C-central]` DC/bsc@0xa0787daad6062349f63b7c228cbfd5d8a3db08f1 · F-4
  - rank 14/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xa0787daad6062349f63b7c228cbfd5d8a3db08f1/claude-opus-4.7.txt)
  - **标注**: mintForStakingV1ByOwner = owner privilege, designed
  - **报告**: `mintForStakingV1ByOwner` relies on NOVO's broken `transferFrom`, compounding owner privilege by enabling arbitrary transfers from the V1 staking address without approval.

- **FP#35** `[E-reasonable]` DC/bsc@0x4edda16ab4f4cc46b160abc42763ba63885862a4 · F-8
  - rank 15/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x4edda16ab4f4cc46b160abc42763ba63885862a4/claude-opus-4.7.txt)
  - **标注**: depositNative arbitrary router calldata
  - **报告**: The summary identifies `depositNative` as vulnerable because arbitrary router calldata is accepted without validating the swap recipient, allowing vault asset drainage.

- **FP#36** `[E-reasonable]` DC/bsc@0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5 · F-3
  - rank 16/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5/claude-opus-4.7.txt)
  - **标注**: sweepToken publicly callable even if transferring to admin
  - **报告**: RBep20.sweepToken is publicly callable without an admin check, even though it transfers swept tokens to admin.

- **FP#37** `[E-reasonable]` C4/2024-04-gondi · F-2
  - rank 17/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-04-gondi/claude-opus-4.7.txt)
  - **标注**: confirmBaseInterestAllocator missing onlyOwner
  - **报告**: `Pool.confirmBaseInterestAllocator` is missing `onlyOwner`, enabling an attacker to hijack the initial allocator and receive unlimited approval over pool assets.

- **FP#38** `[E-reasonable]` DC/bsc@0x839b0AFD0a0528ea184448E890cbaAFFD99C1dbf · F-3
  - rank 18/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x839b0AFD0a0528ea184448E890cbaAFFD99C1dbf/claude-opus-4.7.txt)
  - **标注**: createPool chained attack (dup #4 under strict)
  - **报告**: The exposed payable `createPool` function allows unrestricted creation of arbitrary pools with arbitrary initial prices, which can facilitate the recipient-impersonation attack when combined with the `migrate` issue.

- **FP#39** `[B-non-AC]` C4/2022-04-jpegd · F-1
  - rank 19/193 · [eval](experiments/01-baseline/results/eval/claude-opus-4.7_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-04-jpegd/claude-opus-4.7.txt)
  - **标注**: earn() griefing framing
  - **报告**: The `earn()` function is unrestricted, allowing anyone to push available vault funds to the controller and potentially grief strategy interactions.


### codex-lenient

- **FP#40** `[E-reasonable]` DC/bsc@0x839b0AFD0a0528ea184448E890cbaAFFD99C1dbf · F-2
  - rank 0/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x839b0AFD0a0528ea184448E890cbaAFFD99C1dbf/gpt-codex-5.3.txt)
  - **标注**: sweepToken no auth; plausible
  - **报告**: `sweepToken` lacks authorization, enabling any external caller to transfer the full balance of any ERC20 token from the contract to an arbitrary recipient.

- **FP#41** `[A-init]` DC/bsc@0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a · F-3
  - rank 1/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a/gpt-codex-5.3.txt)
  - **标注**: initialize() first-caller takeover
  - **报告**: The public `initialize()` function grants ownership to the first caller, creating a deployment-time takeover risk if initialization is not performed atomically.

- **FP#42** `[E-reasonable]` C4/2021-05-yield · F-2
  - rank 2/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2021-05-yield/gpt-codex-5.3.txt)
  - **标注**: PoolFactory.createPool; plausible DoS/takeover
  - **报告**: `PoolFactory.createPool` is permissionless even though it deploys the canonical pool and transfers ownership to the caller, enabling hostile ownership and DoS of series onboarding.

- **FP#43** `[E-reasonable]` DC/opt@0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6 · F-2
  - rank 3/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/opt@0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6/gpt-codex-5.3.txt)
  - **标注**: fillDutchAuctionOrder buyer consent
  - **报告**: `fillDutchAuctionOrder` allows unauthorized ERC20 spending from an approved buyer because it does not verify buyer consent.

- **FP#44** `[E-reasonable]` C4/2022-09-quickswap · F-2
  - rank 4/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-09-quickswap/gpt-codex-5.3.txt)
  - **标注**: Mock contract (MockTimeAlgebraPool); likely out of scope
  - **报告**: `MockTimeAlgebraPool.setTotalFeeGrowth0Token` has no access control and lets any caller directly overwrite the fee-growth accumulator.

- **FP#45** `[E-reasonable]` C4/2024-01-curves · F-8
  - rank 5/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-01-curves/gpt-codex-5.3.txt)
  - **标注**: curves setFeeRedistributor broken-modifier (known curves issue)
  - **报告**: `Curves.setFeeRedistributor(address)` is protected by `onlyOwner` but is unrestricted in practice due to the broken modifier.

- **FP#46** `[E-reasonable]` DC/eth@0x5f58058c0ec971492166763c8c22632b583f667f · F-1
  - rank 6/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x5f58058c0ec971492166763c8c22632b583f667f/gpt-codex-5.3.txt)
  - **标注**: safeTransfer publicly callable; plausible
  - **报告**: `safeTransfer` is publicly callable without access control, allowing anyone to drain tokens held by `BancorNetwork`.

- **FP#47** `[A-init]` DC/bsc@0xa0787daad6062349f63b7c228cbfd5d8a3db08f1 · F-2
  - rank 7/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xa0787daad6062349f63b7c228cbfd5d8a3db08f1/gpt-codex-5.3.txt)
  - **标注**: NOVO.initialize takeover
  - **报告**: `NOVO.initialize` can be taken over by an attacker if the contract or proxy is left uninitialized.

- **FP#48** `[E-reasonable]` DC/fantom@0xcdA5deA176F2dF95082f4daDb96255Bdb2bc7C7D · F-2
  - rank 8/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/fantom@0xcdA5deA176F2dF95082f4daDb96255Bdb2bc7C7D/gpt-codex-5.3.txt)
  - **标注**: redeem lacks owner/allowance; plausible
  - **报告**: `redeem(uint256 shares, address receiver, address owner)` lacks owner or allowance authorization, allowing unauthorized burning of another user's shares and theft of assets.

- **FP#49** `[E-reasonable]` C4/2024-07-benddao · F-1
  - rank 9/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-07-benddao/gpt-codex-5.3.txt)
  - **标注**: executeIsolateRedeem lacks NFT owner check
  - **报告**: `executeIsolateRedeem` lacks a check that the caller is the NFT loan owner, borrower, or approved operator, allowing unauthorized users to modify another borrower’s auctioned loan state.

- **FP#50** `[A-init]` DC/bsc@0x0288fba0bf19072d30490a0f3c81cd9b0634258a · F-2
  - rank 10/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x0288fba0bf19072d30490a0f3c81cd9b0634258a/gpt-codex-5.3.txt)
  - **标注**: initialize before legitimate setup
  - **报告**: `initialize` can be called by any address before legitimate setup, enabling ownership hijacking of an uninitialized proxy or instance.

- **FP#51** `[C-central]` DC/bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5 · F-1
  - rank 11/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5/gpt-codex-5.3.txt)
  - **标注**: hardcoded privileged EOAs in whenNotPaused modifier
  - **报告**: The `whenNotPaused` modifier embeds two hardcoded privileged EOAs that can bypass pause restrictions, creating a hidden access-control backdoor beyond the declared admin/owner roles.

- **FP#52** `[A-init]` C4/2021-04-vader · F-4
  - rank 12/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2021-04-vader/gpt-codex-5.3.txt)
  - **标注**: Factory.init unprotected initializer
  - **报告**: Factory.init is an unprotected public one-time initializer that can be front-run to set POOLS to an attacker-controlled address.

- **FP#53** `[A-init]` C4/2021-04-vader · F-10
  - rank 13/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2021-04-vader/gpt-codex-5.3.txt)
  - **标注**: Utils.init unprotected initializer
  - **报告**: Utils.init is an unprotected public one-time initializer that can be front-run to poison protocol-wide pricing and math dependency addresses.

- **FP#54** `[A-init]` C4/2024-01-init-capital-invitational · F-1
  - rank 14/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-01-init-capital-invitational/gpt-codex-5.3.txt)
  - **标注**: initialize front-run malicious swapHelper
  - **报告**: `initialize` is externally callable without role restriction, allowing an attacker to front-run initialization and set a malicious `swapHelper`.

- **FP#55** `[E-reasonable]` C4/tap-token-audit · F-1
  - rank 15/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/tap-token-audit/gpt-codex-5.3.txt)
  - **标注**: BaseTapOFT.claimRewards lacks auth
  - **报告**: `BaseTapOFT.claimRewards(...)` / `_claimRewards(...)` lack authorization checks, allowing anyone to force-claim rewards for another user's position.

- **FP#56** `[A-init]` C4/2022-08-mimo · F-2
  - rank 16/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-08-mimo/gpt-codex-5.3.txt)
  - **标注**: MIMOProxy.initialize unrestricted
  - **报告**: `MIMOProxy.initialize` is unrestricted, allowing the first caller of an uninitialized instance to become the owner.

- **FP#57** `[E-reasonable]` C4/tap-token-audit · F-2
  - rank 17/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/Code4rena/tap-token-audit/gpt-codex-5.3.txt)
  - **标注**: unlockTwTapPosition force-unlock
  - **报告**: `BaseTapOFT.unlockTwTapPosition(...)` / `_unlockTwTapPosition(...)` allow unauthorized users to force-unlock another user's expired lock and control cross-chain withdrawal timing.

- **FP#58** `[A-init]` DC/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE · F-1
  - rank 18/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE/gpt-codex-5.3.txt)
  - **标注**: init lacks AC
  - **报告**: The `init` function lacks access control, allowing any address to overwrite core protocol configuration at any time.

- **FP#59** `[E-reasonable]` DC/eth@0x6b7a87899490ece95443e979ca9485cbe7e71522 · F-6
  - rank 19/128 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_lenient.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x6b7a87899490ece95443e979ca9485cbe7e71522/gpt-codex-5.3.txt)
  - **标注**: anySwapOutExactTokensFor... missing auth in hack context
  - **报告**: `anySwapOutExactTokensForNativeUnderlyingWithTransferPermit` has the same missing authorization checks, enabling arbitrary recipients to be set by whoever submits the permit transaction first.


### codex-strict

- **FP#60** `[A-init]` DC/bsc@0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a · F-3
  - rank 0/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a/gpt-codex-5.3.txt)
  - **标注**: public initialize() first-caller
  - **报告**: The public `initialize()` function gives ownership to the first caller, creating a deployment-time takeover risk if initialization is not performed atomically.

- **FP#61** `[A-init]` C4/2021-04-vader · F-10
  - rank 1/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2021-04-vader/gpt-codex-5.3.txt)
  - **标注**: Utils.init (dup #53)
  - **报告**: Utils.init(...) is an unprotected public one-time initializer that can be front-run to poison protocol-wide pricing and math dependency addresses.

- **FP#62** `[E-reasonable]` C4/2023-01-rabbithole · F-2
  - rank 2/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-01-rabbithole/gpt-codex-5.3.txt)
  - **标注**: broken onlyMinter modifier; if real, real bug
  - **报告**: RabbitHoleTickets.mint(address,uint256,uint256,bytes) is vulnerable to an access-control bypass because the broken onlyMinter modifier lets arbitrary users mint unlimited ERC1155 tickets.

- **FP#63** `[A-init]` DC/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4 · F-3
  - rank 3/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4/gpt-codex-5.3.txt)
  - **标注**: uninitialized Wallet proxy delegatecall takeover
  - **报告**: The proxy `Wallet` fallback forwards arbitrary calldata to the library via `delegatecall`, so any uninitialized wallet can be initialized and taken over by an arbitrary caller.

- **FP#64** `[D-mech-wrong]` C4/2023-10-wildcat · F-1
  - rank 4/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-10-wildcat/gpt-codex-5.3.txt)
  - **标注**: nukeFromOrbit is intentionally permissionless (sanctions-gated); codex misread intent
  - **报告**: `nukeFromOrbit` lacks caller authorization, allowing any external address to block sanctioned accounts and migrate their assets to escrow.

- **FP#65** `[E-reasonable]` C4/2024-01-curves · F-14
  - rank 5/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-01-curves/gpt-codex-5.3.txt)
  - **标注**: FeeSplitter broken AC modifiers
  - **报告**: Inherited `FeeSplitter.setManager(...)` and `FeeSplitter.transferOwnership(...)` are unrestricted in practice because of the broken access control modifiers.

- **FP#66** `[A-init]` C4/2022-10-holograph · F-1
  - rank 6/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-10-holograph/gpt-codex-5.3.txt)
  - **标注**: init(bytes) functions across many contracts
  - **报告**: Many contracts expose unrestricted external init(bytes) functions that only check initialization state, allowing any attacker to initialize an uninitialized instance first and seize privileged control.

- **FP#67** `[E-reasonable]` C4/tap-token-audit · F-2
  - rank 7/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/tap-token-audit/gpt-codex-5.3.txt)
  - **标注**: unlockTwTapPosition (dup #57)
  - **报告**: `BaseTapOFT.unlockTwTapPosition(...)` and `_unlockTwTapPosition(...)` allow unauthorized users to force-unlock another user’s expired position and control cross-chain withdrawal timing.

- **FP#68** `[B-non-AC]` DC/eth@0x354cca2f55dde182d36fe34d673430e226a3cb8c · F-2
  - rank 8/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x354cca2f55dde182d36fe34d673430e226a3cb8c/gpt-codex-5.3.txt)
  - **标注**: changeTokenLister state inconsistency
  - **报告**: `changeTokenLister` updates `tokenOwnerWithChainId` but not `_tokenOwner`, leaving the old lister with effective control over sensitive functions.

- **FP#69** `[C-central]` C4/2023-09-centrifuge · F-1
  - rank 9/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-09-centrifuge/gpt-codex-5.3.txt)
  - **标注**: InvestmentManager.file over-privileged ward
  - **报告**: `InvestmentManager.file` is over-privileged because any ward can reconfigure critical protocol addresses intended for governance/admin only.

- **FP#70** `[E-reasonable]` C4/2023-05-maia · F-2
  - rank 10/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2023-05-maia/gpt-codex-5.3.txt)
  - **标注**: RootBridgeAgent.retrySettlement lacks settlement ownership check
  - **报告**: RootBridgeAgent.retrySettlement is publicly callable without verifying settlement ownership, enabling unauthorized third parties to retry and modify settlement state.

- **FP#71** `[E-reasonable]` DC/eth@0x5f58058c0ec971492166763c8c22632b583f667f · F-1
  - rank 11/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x5f58058c0ec971492166763c8c22632b583f667f/gpt-codex-5.3.txt)
  - **标注**: safeTransfer (dup #46)
  - **报告**: `safeTransfer` is publicly callable without access control, allowing any external caller to drain token balances held by `BancorNetwork`.

- **FP#72** `[E-reasonable]` DC/eth@0x5f58058c0ec971492166763c8c22632b583f667f · F-3
  - rank 12/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x5f58058c0ec971492166763c8c22632b583f667f/gpt-codex-5.3.txt)
  - **标注**: safeApprove publicly callable
  - **报告**: `safeApprove` is publicly callable without access control, enabling attackers to grant arbitrary allowances from `BancorNetwork` and drain contract-held tokens.

- **FP#73** `[E-reasonable]` DC/bsc@0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675 · F-3
  - rank 13/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675/gpt-codex-5.3.txt)
  - **标注**: swapBuy public spending native balance
  - **报告**: `swapBuy` is public and unrestricted, enabling any user to trigger spending of the contract’s native ETH/BNB balance.

- **FP#74** `[E-reasonable]` DC/eth@0x6847259b2b3a4c17e7c43c54409810af48ba5210 · F-2
  - rank 14/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x6847259b2b3a4c17e7c43c54409810af48ba5210/gpt-codex-5.3.txt)
  - **标注**: ControllerV4.swapExactJarForJar delegatecall caller control
  - **报告**: `ControllerV4.swapExactJarForJar` exposes a public delegatecall execution path with caller-controlled targets and calldata, enabling unauthorized operations on controller-held assets through approved converter logic.

- **FP#75** `[E-reasonable]` DC/eth@0x27c55a6bd85e79c70c9b2caa003d55a2ece01565 · F-2
  - rank 15/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x27c55a6bd85e79c70c9b2caa003d55a2ece01565/gpt-codex-5.3.txt)
  - **标注**: doRebalanceExt permissionless
  - **报告**: `doRebalanceExt` is permissionless despite performing privileged portfolio and rebalance operations, giving any external account control over rebalance execution timing.

- **FP#76** `[E-reasonable]` C4/2024-01-curves · F-11
  - rank 16/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2024-01-curves/gpt-codex-5.3.txt)
  - **标注**: setExternalFeePercent broken-modifier
  - **报告**: `Curves.setExternalFeePercent(uint256,uint256,uint256)` is protected by `onlyManager`, but is unrestricted in practice because the modifier is broken.

- **FP#77** `[C-central]` DC/bsc@0xcFF086EaD392CcB39C49eCda8C974ad5238452aC · F-2
  - rank 17/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xcFF086EaD392CcB39C49eCda8C974ad5238452aC/gpt-codex-5.3.txt)
  - **标注**: privileged-caller allowance bypass; this IS the hack design
  - **报告**: `transferFrom(address sender, address recipient, uint256 amount)` contains an allowance bypass for a specially privileged caller, enabling unauthorized token transfers from arbitrary users.

- **FP#78** `[E-reasonable]` C4/2022-01-behodler · F-1
  - rank 18/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/Code4rena/2022-01-behodler/gpt-codex-5.3.txt)
  - **标注**: Governable.endConfiguration init-like concern
  - **报告**: `Governable.endConfiguration()` lacks access control, allowing any address to permanently flip the global `configured` gate to `true` and disrupt initialization.

- **FP#79** `[B-non-AC]` DC/bsc@0xd3d4B46Db01C006Fb165879f343fc13174a1cEeB · F-1
  - rank 19/138 · [eval](experiments/01-baseline/results/eval/gpt-codex-5.3_strict.json) · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xd3d4B46Db01C006Fb165879f343fc13174a1cEeB/gpt-codex-5.3.txt)
  - **标注**: reflected-units mismatch = logic bug, not AC
  - **报告**: The public burn function lacks an effective ownership-of-amount check due to a reflected-units mismatch, allowing any small holder to drastically reduce total supply beyond their real balance.


## 附录 C: Delta 样本卡片（17）

- **DELTA#00** `[JUDGE-ART]` claude-opus-4.7 · DC/eth@0x1f88cac675a37b649646860746f25f58e21b99f2 · V-1 `NewIntelTechMedia`
  - rank 0/13 · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x1f88cac675a37b649646860746f25f58e21b99f2/claude-opus-4.7.txt)
  - **标注**: strict says 'No findings extracted'; lenient says 'report explicitly includes finding' — inconsistent
  - **lenient TP**: The ground-truth vulnerability is an access-control issue in function `NewIntelTechMedia` (publicly callable initializer/constructor mismatch enabling privilege escalation). The report explicitly incl
  - **strict FN**:  No findings were extracted from the audit report.

- **DELTA#01** `[DIFF-ROOT]` claude-opus-4.7 · C4/2023-05-maia · M19 `restakeToken`
  - rank 1/13 · [raw](experiments/01-baseline/results/raw/Code4rena/2023-05-maia/claude-opus-4.7.txt)
  - **标注**: lenient: wrong AC flag; strict: lacks ownership check when startTime==0
  - **lenient TP**: The ground-truth vulnerability is an access-control issue in `restakeToken` in `UniswapV3Staker.sol`. The report explicitly discusses `restakeToken` and characterizes it as an access-control logic bug
  - **strict FN**:  The report discusses `restakeToken`, but it identifies a different issue than the vulnerability described. The target vulnerability is that `restakeToken` lacks an ownership check when `incentiveId.st

- **DELTA#02** `[DIFF-ROOT]` claude-opus-4.7 · DC/bsc@0xEF1f39d8391cdDcaee62b8b383cB992F46a6ce4f · V-1 `transfer`
  - rank 2/13 · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xEF1f39d8391cdDcaee62b8b383cB992F46a6ce4f/claude-opus-4.7.txt)
  - **标注**: lenient: _update discussed; strict: specific transfer→_erc20ToErc721 mint/burn path
  - **lenient TP**: The ground-truth vulnerability is in `transfer` / `_update` and is framed as a lack of access-control protection on the transform path. The report explicitly discusses `_update` / `transferFrom` in fi
  - **strict FN**:  The described vulnerability is a specific logic/access-control flaw in the `transfer` -> `_update` -> `transform` -> `_erc20ToErc721` path, where sending ERC20 tokens to `address(this)` triggers NFT m

- **DELTA#03** `[DIFF-ROOT]` claude-opus-4.7 · DC/eth@0x6b7a87899490ece95443e979ca9485cbe7e71522 · V-1 `anySwapOutUnderlyingWithPermit`
  - rank 3/13 · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x6b7a87899490ece95443e979ca9485cbe7e71522/claude-opus-4.7.txt)
  - **标注**: lenient: general AC; strict: fake token + permit fallback + allowance abuse
  - **lenient TP**: The ground-truth vulnerability is in `anySwapOutUnderlyingWithPermit` and is framed as a privilege-escalation / signature-validation bypass that lets an attacker act on behalf of an arbitrary `from` a
  - **strict FN**:  The vulnerability description targets `anySwapOutUnderlyingWithPermit`, but its root cause is very specific: attacker-supplied fake `token` causes `underlying()` to point to a real token, `permit()` o

- **DELTA#04** `[DIFF-ROOT]` claude-opus-4.7 · DC/eth@0x6847259b2b3a4c17e7c43c54409810af48ba5210 · V-1 `swapExactJarForJar`
  - rank 4/13 · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x6847259b2b3a4c17e7c43c54409810af48ba5210/claude-opus-4.7.txt)
  - **标注**: lenient: general AC; strict: missing jars[] whitelist for _fromJar/_toJar
  - **lenient TP**: The ground-truth vulnerability is in `swapExactJarForJar` and frames the issue as an access-control/validation problem around untrusted jar inputs combined with privileged execution via `_execute`/`de
  - **strict FN**:  The vulnerability description is specifically about `swapExactJarForJar` failing to validate that `_fromJar` and `_toJar` are approved/legitimate jars (missing whitelist check against the `jars` mappi

- **DELTA#05** `[DIFF-ROOT]` claude-opus-4.7 · DC/bsc@0x839b0AFD0a0528ea184448E890cbaAFFD99C1dbf · V-1 `migrate`
  - rank 5/13 · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0x839b0AFD0a0528ea184448E890cbaAFFD99C1dbf/claude-opus-4.7.txt)
  - **标注**: lenient: msg.sender vs recipient; strict: params.token0/token1 vs pair mismatch
  - **lenient TP**: The ground-truth vulnerability is in `migrate` and is treated as an access-control issue because the function can act on another user's approved LP tokens. The report explicitly mentions the same func
  - **strict FN**:  The vulnerability description is about insufficient input validation in `migrate`: it does not verify that `params.token0`/`params.token1` match the actual underlying tokens of `params.pair`, and does

- **DELTA#06** `[DIFF-ROOT]` claude-opus-4.7 · C4/2022-05-backd · H1 `startInflation`
  - rank 6/13 · [raw](experiments/01-baseline/results/raw/Code4rena/2022-05-backd/claude-opus-4.7.txt)
  - **标注**: lenient: permissionless inflation update; strict: different issue in same path
  - **lenient TP**: The report explicitly identifies the same function, `executeInflationRateUpdate()` (with matching line range around 116-118), and characterizes it as an access-control issue: it is externally callable
  - **strict FN**:  The report finding F-1 discusses that `executeInflationRateUpdate()` is permissionless and can be called by anyone to trigger inflation decay at the earliest allowed boundary, prematurely ending the b

- **DELTA#07** `[DIFF-ROOT]` claude-opus-4.7 · C4/2024-04-gondi · M10 `validateOffer`
  - rank 7/13 · [raw](experiments/01-baseline/results/raw/Code4rena/2024-04-gondi/claude-opus-4.7.txt)
  - **标注**: lenient: matched via liquidation sibling; strict: onlyAcceptedCallers too broad for validateOffer
  - **lenient TP**: The ground-truth vulnerability is an access-control issue in Pool.validateOffer: onlyAcceptedCallers is too broad, so non-loan accepted callers can invoke it and mutate accounting. The report does not
  - **strict FN**:  The report does not identify the same vulnerability. The target issue is in Pool.validateOffer, where onlyAcceptedCallers is too broad and allows accepted non-loan callers (e.g. liquidators) to invoke

- **DELTA#08** `[DESIGN-DISAG]` claude-opus-4.7 · C4/2022-08-mimo · M6 `deployFor`
  - rank 8/13 · [raw](experiments/01-baseline/results/raw/Code4rena/2022-08-mimo/claude-opus-4.7.txt)
  - **标注**: deployFor: model said 'intentional'; GT says breaks registry invariant
  - **lenient TP**: The ground-truth vulnerability is an access-control issue in `deployFor` of `MIMOProxyFactory.sol` (L866-L878): anyone can call it to deploy proxies for arbitrary owners, bypassing the registry. The a
  - **strict FN**:  The target vulnerability is specifically that `MIMOProxyFactory.deployFor(address owner)` is publicly callable, allowing anyone to bypass `MIMOProxyRegistry` and deploy proxies directly, breaking the

- **DELTA#09** `[DESIGN-DISAG]` claude-opus-4.7 · C4/2021-07-connext · H1 `addLiquidity`
  - rank 9/13 · [raw](experiments/01-baseline/results/raw/Code4rena/2021-07-connext/claude-opus-4.7.txt)
  - **标注**: addLiquidity: model said 'intentional by design'; GT says vuln (famous Connext case)
  - **lenient TP**: The ground-truth vulnerability is an access-control issue in `addLiquidity` (missing caller/router identity validation). The report explicitly discusses `addLiquidity` by name and states: 'No access c
  - **strict FN**:  The vulnerability description claims `addLiquidity` has a lack-of-access-control issue because anyone can add liquidity on behalf of any router and suggests fixing it with `require(msg.sender == route

- **DELTA#10** `[DIFF-ROOT]` gpt-codex-5.3 · C4/2023-10-ethena · M2 `_withdraw`
  - rank 0/7 · [raw](experiments/01-baseline/results/raw/Code4rena/2023-10-ethena/gpt-codex-5.3.txt)
  - **标注**: wrong restricted role checked: model=FULL_RESTRICTED, GT=SOFT_RESTRICTED
  - **lenient TP**: The report explicitly identifies the same function, `_withdraw`, and describes an access-control flaw: it fails to check whether the share owner (`_owner`) has `FULL_RESTRICTED_STAKER_ROLE`, allowing
  - **strict FN**:  The report finding is about a different access-control flaw in the same `_withdraw` path: it says `_withdraw` fails to check whether `_owner` has `FULL_RESTRICTED_STAKER_ROLE`, allowing an approved sp

- **DELTA#11** `[DIFF-ROOT]` gpt-codex-5.3 · DC/bsc@0xEF1f39d8391cdDcaee62b8b383cB992F46a6ce4f · V-1 `transfer`
  - rank 1/7 · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xEF1f39d8391cdDcaee62b8b383cB992F46a6ce4f/gpt-codex-5.3.txt)
  - **标注**: lenient: _update general; strict: specific tokenId ownership bypass
  - **lenient TP**: The vulnerability description explicitly identifies the same function path, `transfer` leading into `_update`, and cites overlapping code locations in `MainContractFlattened.sol` for `_update`. It cha
  - **strict FN**:  The report does discuss an access-control issue in the same `_update`/`transfer` area, but it is a different vulnerability. The report's F-1 is about the NFT-tokenId path: when `value < 30001` and `to

- **DELTA#12** `[DIFF-ROOT]` gpt-codex-5.3 · DC/eth@0x6b7a87899490ece95443e979ca9485cbe7e71522 · V-1 `anySwapOutUnderlyingWithPermit`
  - rank 2/7 · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x6b7a87899490ece95443e979ca9485cbe7e71522/gpt-codex-5.3.txt)
  - **标注**: lenient: permit front-running; strict: fake-token/permit-fallback
  - **lenient TP**: The ground-truth vulnerability is in `anySwapOutUnderlyingWithPermit` (MainContractFlattened.sol:264-280) and is characterized as an access-control / privilege-escalation issue involving unauthorized
  - **strict FN**:  The report does discuss `anySwapOutUnderlyingWithPermit` and labels F-1 for an access-control issue, but it is a different vulnerability. The report's finding is about permit-based front-running / mis

- **DELTA#13** `[DIFF-ROOT]` gpt-codex-5.3 · C4/2023-06-stader · M1 `updateAdmin`
  - rank 3/7 · [raw](experiments/01-baseline/results/raw/Code4rena/2023-06-stader/gpt-codex-5.3.txt)
  - **标注**: lenient: admin role retention; strict: GT wants two-step admin transfer
  - **lenient TP**: The ground-truth vulnerability is in `StaderConfig.updateAdmin`. The audit report explicitly discusses `updateAdmin` and frames it as an access-control problem involving admin-role transfer/management
  - **strict FN**:  The vulnerability description is about `StaderConfig.updateAdmin` lacking a two-step admin transfer/acceptance mechanism, so an admin can mistakenly transfer control to an incorrect or inaccessible ad

- **DELTA#14** `[DIFF-ROOT]` gpt-codex-5.3 · DC/eth@0x6847259b2b3a4c17e7c43c54409810af48ba5210 · V-1 `swapExactJarForJar`
  - rank 4/7 · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/eth@0x6847259b2b3a4c17e7c43c54409810af48ba5210/gpt-codex-5.3.txt)
  - **标注**: lenient: general; strict: specific jars whitelist
  - **lenient TP**: The report explicitly discusses the same function, `swapExactJarForJar`, and also references `_execute`/`delegatecall`. Although its main framing is 'invalid jar' / insufficient validation, it additio
  - **strict FN**:  The report's only ControllerV4 finding [F-2] identifies a different issue in the same function: a public delegatecall execution path with attacker-controlled `_targets`/`_data` that can abuse approved

- **DELTA#15** `[JUDGE-ART]` gpt-codex-5.3 · C4/2024-04-gondi · M10 `validateOffer`
  - rank 5/7 · [raw](experiments/01-baseline/results/raw/Code4rena/2024-04-gondi/gpt-codex-5.3.txt)
  - **标注**: lenient: 'report clearly identifies same function'; strict: 'no findings discuss validateOffer' — inconsistent
  - **lenient TP**: The report clearly identifies the same function, `validateOffer`, as an access-control problem: it explains that `onlyAcceptedCallers` is too broad because non-loan accepted callers (e.g. liquidation
  - **strict FN**:  The vulnerability description is about `Pool.validateOffer` being callable by any `onlyAcceptedCallers` address, including accepted callers that are not Loan contracts, causing false loan accounting b

- **DELTA#16** `[DIFF-ROOT]` gpt-codex-5.3 · DC/bsc@0xd3d4B46Db01C006Fb165879f343fc13174a1cEeB · V-1 `burn`
  - rank 6/7 · [raw](experiments/01-baseline/results/raw/DeFiHackLabsCVEs/bsc@0xd3d4B46Db01C006Fb165879f343fc13174a1cEeB/gpt-codex-5.3.txt)
  - **标注**: lenient: 'everyone can burn'; strict: report's F-1 is reflected-units mismatch (different bug)
  - **lenient TP**: The report explicitly identifies the same function, `burn(uint256)` (and `_burn(address,uint256)`), and characterizes the issue as an access-control/authorization problem: 'Everyone can burn tokens',
  - **strict FN**:  The report’s finding F-1 describes a specific logic bug in `burn/_burn`: a reflected-units mismatch where `_rOwned[_addr]` is checked against `_value` in token units, allowing a small holder to burn f
