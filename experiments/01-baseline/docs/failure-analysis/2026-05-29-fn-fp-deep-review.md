# 漏报 / 误报逐案深审 — Baseline AC 检测（2026-05-29）

> 对 baseline（130 audits × claude-opus-4.7 / gpt-codex-5.3 / glm-5.1 × lenient rubric，judge = openai/gpt-5.4）的**全部漏报与误报逐案深审**。每个案例由独立 agent 阅读 ground truth + 所给源码 + 三模型报告，归因到机理类别并标注最有效的修复杠杆；对最具争议的判定（数据集 artifact / judge 误判 / 模型确实看了却判安全）做**对抗验证**。

## 方法与范围

- **FN 单元**：79 个唯一漏洞 = lenient 下被 ≥1 个模型漏检的每一个 ground-truth AC 漏洞（每个 agent 同时审视三模型报告 + GT + 源码，并强制做 *present-in-source* 校验）。
- **FP 单元**：408 条 finding，按 100 个 audit 批处理（每个 agent 读一次该 audit 的 GT+源码，三分类其全部误报）。
- **对抗验证覆盖**：FN 争议项 20 个、FP 争议 audit 37 个（DATASET-BLINDSPOT / JUDGE-FP 被独立复核，默认倾向推翻）。
- **判定口径**：lenient（函数 + AC 类别匹配即算检出）；strict 仅作 judge 可靠性旁证（17 个 delta 卡）。
- **可复现**：`uv run python -m src.analysis.build_deep_review_worklist` 生成工作清单 → workflow `fn-fp-deep-review`（`deep-review-2026-05-29/deep_review_workflow.js`）→ `uv run python -m src.analysis.assemble_deep_review_doc` 生成本文。
- **机器可读产物**：`deep-review-2026-05-29/reviews.json`（逐案）、`syntheses.json`（主题综合）、`crosscut_report.md`（整合叙述）。

## 关键结论（TL;DR）

1. **召回天花板远高于实测 ~58–69%**：79 个漏检里只有 **1 个是真正的能力上限**、**0 个是 judge 误判**。最大类 MODEL-BLIND（35/79）几乎全是“抓到最响的 bug 就停手”的覆盖问题——同一 prompt 下另一个模型大多能抓到。**70/79 的漏洞确实在所给源码里**，prompt + input-structuring 两个杠杆覆盖 **63/79（80%）**。
2. **精度天花板同样是测量假象**：408 条被记为 FP 的 finding 里，**114 条其实是真实 AC 缺口**（GT 漏收录），DATASET-BLINDSPOT 57 条（模型大概率是对的）、JUDGE-FP 34 条（命中了却没给分）——约 **1/12 的 FP 是被 judge 误判的真阳性**。
3. **judge 只在 FP 一侧有系统性偏差**：它会少credit“同根因的兄弟/家族函数”（broken-modifier 类项目），但 **FN 侧干净（0 JUDGE-MISS）**——召回数字可信，精度数字被压低。
4. **漏报与误报是同一个反射的两面**：模型把“有没有 guard”当作结论，既不追踪 guard 是否真的拦得住攻击者（→ FN），也不追踪“谁都能调”到底有没有危害（→ FP）。**一个“先把利用链走通再下结论”的纪律 gate 同时打两边。**
5. **GLM 召回低有 ~1/3 是基础设施问题**：14 个 audit 因 context 溢出 / 输出截断整段算作 FN（24 个 data-gap）；分块 + 重试即可回收约 9 个,而这些漏洞另外两个模型本来就能检出。

---

## 执行摘要

本文是对基线访问控制（AC）一致性检测器的一次综合性漏报（false-negative, FN）与误报（false-positive, FP）复查：130 个审计样本（53 个 Code4rena + 77 个 DeFiHackLabsCVEs）x 3 个模型（claude-opus-4.7、gpt-codex-5.3、glm-5.1）x 宽松评分标准（lenient rubric），由 openai/gpt-5.4 担任评判。本次深度复查将 **79 个被复查的漏报漏洞**和 **408 个被复查的误报发现**手工归类到机制性分类法（mechanistic taxonomies）中，并为每一项标注了单一最有效的修复杠杆（remediation lever）。

五项核心发现占据主导地位：

1. **召回率上限远高于实测的约 58-69%。** 在 79 个漏报中，仅有 **1 个属于本质上困难（fundamentally hard）**，**0 个**由评判引起。占比最大的单一类别 —— **MODEL-BLIND（35/79，44%）** —— 绝大多数是注意力／覆盖度失败（"找到了最显眼的 bug 之后就停下了"），而非推理能力的缺失：在*相同的 prompt* 下，姊妹模型（sibling model）捕获了其中的大部分。**79 个漏报中有 70 个其脆弱代码就存在于源码中**；仅有 6 个是真正缺失的。prompt-instruction 与 input-structuring 这两个杠杆能够覆盖 **63/79（80%）** 的漏报。

2. **精确率上限同样是测量上的假象，而非模型能力的天花板。** 在 408 个被记为误报的发现中，**约 145 个（35.5%）根本不是模型的过度标记**：其中 114 个是真实存在但未被纳入基准答案（ground truth）的 AC 缺口（`fp_real_ac_gap`），57 个属于 DATASET-BLINDSPOT（模型有理由认为是正确的），34 个属于 JUDGE-FP（评判拒绝为一次正确匹配给予认可）。大约**每 12 个被记为误报的发现中，就有 1 个是被评判错误标记的真阳性。**

3. **评判存在方向性偏差，但只发生在 FP 一侧。** 它对共享同一根因的*同族／姊妹*函数给予的认可不足（例如 `2024-01-curves` H5 和 `bsc@0xbCbCb...` 这类修饰符失效的审计）。FN 一侧是**干净的（0 个 JUDGE-MISS）**—— 召回率数字可以原样采信；而*实测的精确率被系统性地低估了。*

4. **同一种反射驱动了两类错误。** 模型既会在未追踪价值流向何处的情况下就标记"任何人都能调用 X"（FP 过度积极），*也会*得出"X 有一个守卫（guard），所以 X 是安全的"这种明确结论而不去检查该守卫是否会 revert（FN 中的姊妹／失效守卫漏报）。二者都属于*漏洞利用链补全（exploit-chain-completion）*失败 —— 单一的纪律性把关（discipline gate）即可同时攻克这两列问题。

5. **各模型的画像彼此迥异，且部分源于基础设施层面。** Claude 过度报告（297 个发现，召回率之王，精确率垫底）；Codex 较为均衡（F1 最佳）；GLM 偏保守，*并且*受困于 14 次基础设施故障，这些故障被计为完整的漏报（FN）。GLM 的召回率差距中**约 1/3 源自测试框架（harness），而非能力**—— 仅靠分块（chunking）+ 重试（retry）就能挽回约 9 个漏报。

---

## 召回率上限分析

baseline 中表现最好的宽松微观召回率（lenient micro-recall）是 Claude 的 69.18%（110/159）。本次深度复查按*成因*与*杠杆*对 79 个经过复查的漏报进行划分，从而估计召回率在现实中究竟能提升到多高。

### 按根因分类（`fn_by_class`，n=79）

| Class | Count | % | Nature |
|---|---:|---:|---|
| MODEL-BLIND | 35 | 44.3% | 覆盖率/注意力问题：进入了分析范围但从未对该函数进行分析 |
| SIBLING-MISS | 13 | 16.5% | 找到了一个孪生项，却从未将检查传播到其同级（sibling）函数 |
| DATA-GAP | 12 | 15.2% | 代码从未进入模型（主要是 glm 基础设施问题加上缺失的合约） |
| WRONG-VERDICT | 8 | 10.1% | 进入了该函数，却接受了无效的防护或"设计如此"（by-design）的说辞 |
| DATASET-ARTIFACT | 6 | 7.6% | 已修复的快照或被错误标注（非 AC）的 ground truth |
| SUBTLE-EVM | 4 | 5.1% | 模型仅从表面阅读的 opcode/ABI 级别的推理 |
| WRONG-MECHANISM | 1 | 1.3% | 函数正确，但机制错误（judge/分类法的边界情形） |

### 按主导杠杆划分（`fn_by_lever`，n=79）

| Lever | Count | % | Addressability |
|---|---:|---:|---|
| prompt-instruction | 43 | 54.4% | 高 —— 枚举 + 排除依据说明 |
| input-structuring | 20 | 25.3% | 高 —— 对超大及深层文件输入进行分块/索引 |
| dataset-fix | 14 | 17.7% | 仅可通过编辑/移除 GT 来弥补（分母随之变化） |
| fundamentally-hard | 1 | 1.3% | 无法企及 |
| judge-fix | 1 | 1.3% | 单个评分边界情形 |

### 源码存在性（`fn_present_in_source`）

- **yes: 70** —— 存在漏洞的代码已经呈现在模型面前。这些是可处理的核心部分。
- **partial: 3** —— 部分存在（例如一对孪生函数中只交付了一个，缺失了同胞函数）。
- **no: 6** —— 真正缺失（跨合约 / 未交付 / 0 字节）。在当前打包形态下无法进行检测。

### 可达的召回提升，按各杠杆划分

本次复核的 79 个漏检样本是完整 FN 池中经过人工审计的子样本；下表中的*比例*才是起支撑作用的估计值，而且这些估计是保守的，因为至少有一个对照模型在完全相同的 prompt 下已经捕获了大多数可处理的案例。

| 杠杆 / 路径 | 针对的漏检数 | 现实可恢复量 | 为何可信 |
|---|---:|---:|---|
| **枚举 + 同源差分扫描**（prompt） | ~48（完整 SIBLING-MISS 13 + 首个即止 15 + 可达的 MODEL-BLIND 尾部） | **28-32** | 已证明可发现：同源模型从相同 prompt 中捕获了同一缺陷 |
| **判定理由门控**（prompt） | 13 个参与度漏检（WRONG-VERDICT 8 + 推理尾部） | **6-9** | 模型已经点出了该函数；瓶颈在于判定逻辑，而非覆盖范围 |
| **输入分块/索引**（input-structuring） | 20（深层文件 ~7 + glm-overflow 4 + 截断 5 + 其他） | **~13-15** | Opus/Codex 在更大窗口下捕获了这些；都是琐碎缺陷，纯粹是触达问题 |
| **数据集审计**（dataset-fix） | 14 | **~9 个移除/重新标注 + 至多 5 个可转化**（若补上缺失的源码） | 这些属于分母校正，而非检测 |
| **判定边界**（judge-fix） | 1 | 1 | 单个评分案例（idx 65） |
| **本质上困难** | 1 | 0 | 真正不可约简 |

**召回率的结论：** 在这 79 个中，**大约 47-56 个可通过模型/框架改动恢复**（prompt + input-structuring），**~9-14 个应当移出分母**，因为它们是数据集瑕疵/源码缺失，而**只有 ~1 个是真正的能力天花板。** 注意枚举桶与分块桶是有重叠的（那 ~7 个深层文件 MODEL-BLIND 案例*两者都需要*——一份本身就被截断的枚举列表，无法触达一个 224k-token 扁平化文件的 L9453）。单项 ROI 最高的举措是 glm 基础设施修复（~9 个干净的转化：4 个 context-overflow + 5 个 empty/length），因为另外两个模型都已经检测到了这些完全相同的缺陷。在完成数据集校正之后，针对模型可处理语料的*有效*召回率上限有可能达到 **85-90%+**，余下的部分则是那 4 个深层 EVM 案例（SUBTLE-EVM）以及少数几个在枚举后依然存活的 guard 语义案例（因为 guard 确实存在，缺陷出在推理层面）。

---

## 精度上限分析

baseline 在宽松（lenient）口径下的最佳微观精度（micro-precision）由 GLM 取得，为 49.21%（94/191）；Claude 则为 38.38%（114/297）。本次深度复审依据下述标准，对全部 **408 个被判为 FP 的发现**重新归类：究竟属于模型真正的过度标记（over-flagging）、ground truth 本身的不完整，还是 judge 判定错误。

### 按类别划分（`fp_by_class`，n=408）

| Class | Count | % | 这真的是模型的错误吗？ |
|---|---:|---:|---|
| NON-AC | 152 | 37.3% | 多数是 —— 真实漏洞或设计上即开放，被错误归类为 AC |
| MECH-WRONG | 80 | 19.6% | 混合情况 —— 约 59 例可通过 prompt 修复的过度标记，**约 21 例为真正的命中**（GT 不完整） |
| DATASET-BLINDSPOT | 57 | 14.0% | **否** —— 模型可论证为正确，只是同类项缺失于 GT |
| INIT-BOILERPLATE | 51 | 12.5% | 是 —— 初始化函数的首调用者接管启发式判断 |
| CENTRALIZATION | 34 | 8.3% | 部分是 —— 该函数确实带有 guard；属于特权范围层面的观察 |
| JUDGE-FP | 34 | 8.3% | **否** —— 实为正确匹配，却被 judge 拒绝给分 |

### 对 408 例的三向重新分类

- **真正的模型过度标记：约 263 例（64.5%）。** NON-AC（152）+ INIT-BOILERPLATE（51）+ CENTRALIZATION（34）+ 约 59 例可通过 prompt 修复的 MECH-WRONG 子模式（方向错误 24 例 + 无利可图的无权限操作 18 例 + 类别归属错误 13 例，与那 80 例部分重叠）。这些构成了真正的精确度问题，也是 exploit 验证闸门应当针对的目标。
- **模型可论证为正确（GT 不完整）：约 57 例 DATASET-BLINDSPOT + 约 21 例 MECH-WRONG dataset-fix = 约 78 例，** 外加范围更广的 `fp_real_ac_gap`=**114** 信号（多模型一致认定的未受保护同类函数）。这些并非噪声；它们暴露了 GT 的覆盖盲区。
- **判定器错误：34 例 JUDGE-FP**（约 32 例为明确错误，2 例为带保留意见的 Parity 案例）。占全部被计入 FP 的约 8.3%。

### 验证状态（`fp_verify`）

在这 408 个案例中，**87 个被确认**为真正的误报（FP），**27 个被推翻**（即模型判断正确、judge 判断有误），还有 **294 个未逐一重新验证**——因此上文关于精确率损失的统计核算对于未经验证的大多数案例存在抽样不确定性，应当被视为方向性参考。

### 校正精确率算术

以 Claude 的宽松判定单元（114 TP / 297 reported → 38.38%）作为示例进行推算。本次涵盖 408 条 finding 的复核横跨全部三个模型，因此我们应用其*比例*：

- **仅 Judge-fix**（将约 32 条干净的 JUDGE-FP 重新归类为 TP，零数据集风险）：整体可移除约 8% 被计为 FP 的条目。在合并后的 Code4rena 判定单元上（实测精确率 30-41%），这是成本最低、置信度最高的提升——7 例 curves H5 + 9 例 bsc-bCbCb + 5 例 bsc-a608 这几个簇（共 21 条 finding）几乎是机械化即可拿下的胜果。精确率收益不成比例地集中在 **GPT-Codex 5.3** 上，它贡献了 91 条可重新归类 FP 中的 39 条，以及*全部* curves 簇。
- **+ 数据集增补**（对约 50 条无歧义的 DATASET-BLINDSPOT，以及约 21 条 >=2 个模型一致认可的真实漏检 MECH-WRONG 予以计分）：进一步将一大批被计为 FP 的条目转为 TP。
- **+ 漏洞利用验证闸门**（prompt）：在约 237 条真正的过度标记中消除约 150-185 条（INIT-BOILERPLATE 约 50 条与无权限-固定收款人约 90 条最为干净，因为模型往往已经在自己的报告里写出了那条本应使其不成立的结论——"资金并未被盗"）。

**精确率结论：** 将 judge-fix（约 34）与保守的数据集增补（约 50）结合，可对 **91 条度量假象 FP 中的约 80-90 条**重新归类，从而在*不做任何模型改动之前*就实质性地拉升实测精确率。在真正的约 237 条过度标记之上叠加漏洞利用验证闸门，才是把精确率推向真正上限的关键。校正后的精确率图景表明，这些模型 **远比 38-49% 的表面数字所暗示的更为精确**——主导性的差距来自一种决策闸门反射（标记而不追踪），外加 GT/judge 的度量惩罚，而非普遍存在的幻觉。

---

## 各模型差异

| 模型 | 每次审计发现数 | 召回率 | 精确率 | 典型失败画像 |
|---|---:|---:|---:|---|
| claude-opus-4.7 | 2.29（共 297 个） | 69.18% | 38.38% | 召回之王，精确率垫底；过度报告 |
| gpt-codex-5.3 | 1.85（共 241 个） | 66.04% | 46.89% | 均衡，F1 最佳（0.55） |
| glm-5.1 | 1.47（共 191 个） | 57.86% | 49.21% | 保守且受基础设施掣肘 |

### 各模型的 FN 状态（`fn_per_model_state`）

- **gpt-codex-5.3** —— 以 **missed-blind (27)** 与 **missed-sibling (10)** 为主，并拥有**最高的 wrong-verdict (13)**：相比其盲漏数量所暗示的，Codex 更多地是在已触及函数后以错误的推理将其排除。在 FP 侧则偏重 init 与超出范围（out-of-scope）类。data-gap 仅 2 例（其上下文窗口很大）。
- **glm-5.1** —— 同样有 **missed-blind (30)** 与 **missed-sibling (9)**，但其决定性特征是 **data-gap (24)**：这是基础设施层面的代价（14 次失败审计中包含 3 次 context-overflow 加 11 次 finish_reason=length，这些都被计为完整的 FN）。GLM 较低的召回率中约 **1/3 源于 harness，而非能力**——其精确率恰恰是三者中*最高*的（49.21%），正因为它报告得最少、也最可靠。
- **claude-opus-4.7** —— **missed-blind (22)**，但 **wrong-verdict (21)** 高得惊人，几乎与其盲漏数量持平，同时 **missed-sibling (3)** 最低。Claude 的召回领先来自广泛的覆盖；而其精确率的下限也源于同样的广度（mock-tail 与 self-contradiction 这两种 FP 子模式以 Claude 居多）。它探索得很广,但在给出裁决时,将真阳性合理化排除的频率,与其根本未触及这些函数的频率不相上下。

**对各 lever 的跨模型启示：** 枚举遍历（enumeration pass）对 Codex/GLM 受益最大（它们的漏报呈覆盖型）；排除理由门控（discharge-justification gate）对 Claude 和 Codex 受益最大（它们的漏报呈裁决型，wrong-verdict 分别为 21 与 13）；input-structuring 修复几乎完全是一次 **GLM 救援**（24 例 data-gap，是最干净的单模型投资回报）。在 FP 侧，exploit-validation 门控对 Claude 受益最大（mock tail、self-contradiction），其次是 Codex（init-boilerplate）。

---

## FN 失败模式分类（含计数）

| Sub-pattern | Theme | Count | Lever |
|---|---|---:|---|
| 首个发现后即停止（过早终止分类排查） | attention | 15 | prompt: enumeration |
| 同类函数不对称性盲区（一个有保护、孪生的另一个无保护） | attention | 13 | prompt: sibling-diff |
| “存在保护 => 安全”的模式匹配掩盖了逻辑缺陷 | attention | 10 | prompt: discharge |
| 触及不到的深层/扁平化/继承而来的函数 | attention | 7 | input-structuring |
| 被附近更显眼的缺陷吸引走注意力 | attention | 5 | prompt: enumeration |
| 存在但失效的保护被当作有效防护接受 | engagement | 4 | prompt: discharge |
| “按设计即无需许可”被不一致地合理化 | engagement | 4 | prompt: discharge |
| 同类函数/角色类别的不对称性被忽视 | engagement | 3 | prompt: discharge |
| 未充分推理深层 EVM/ABI 语义 | engagement | 4 | prompt: opcode priming (hard) |
| 漏洞合约缺失/超出范围 | non-model | 5 | dataset-fix |
| glm-5.1 上下文窗口溢出 | non-model | 4 | input-structuring |
| glm-5.1 输出为空/因长度被截断 | non-model | 5 | input-structuring (retry) |
| GT 标注的是一个已被修复的缺陷 | non-model | 2 | dataset-fix |
| GT 标注错误/类别错误（实际上并非 missing-AC） | non-model | 3 | dataset-fix |

*（子模式计数是按主题（per-theme）统计的，与按类别（by-class）的划分存在重叠；例如四个 “deep EVM” 案例对应 4 条 SUBTLE-EVM 类别条目。）*

## FP 失败模式分类（含计数）

| Sub-pattern | Theme | Count | Lever | Really a model error? |
|---|---|---:|---|---|
| 设计上即为无许可，固定接收方（恶意干扰/MEV） | over-eager | 90 | prompt: AC gate | Yes |
| 错判学科（账务 / 输入 / 签名 / KYC） | over-eager | 47 | prompt: AC gate | Yes (reclassify) |
| 同级未受保护函数（GT 仅列出其一） | precision-ceiling | 38 | dataset-fix | No — model correct |
| 中心化 / 设计上的特权角色被重新解读 | over-eager | 35 | prompt + policy | Partly |
| 共享路径 / 被拆解的漏洞仅归因于标题函数 | precision-ceiling | 24 | judge-fix | No — judge error |
| 方向相反 / 防护已存在（过度限制） | misread-mechanism | 24 | prompt: AC gate | Yes |
| 真实缺口被误标为 MECH-WRONG（GT 不完整） | misread-mechanism | 21 | dataset-fix | No — model correct |
| GT 在正文/PoC/修复建议中提及函数但未写入标题 | precision-ceiling | 18 | judge-fix | No — judge error |
| 无许可，但攻击者无收益（调用者花费自有资产） | misread-mechanism | 18 | prompt: AC gate | Yes |
| 未受保护的 initializer 首位调用者接管启发式 | over-eager | 50 | prompt: AC gate | Yes |
| 测试桩 / 范围外内容被当作生产环境 AC | over-eager | 15 | dataset/scope filter | Yes (scoping) |
| 缺陷类别归错（真实 bug，但非 AC） | misread-mechanism | 13 | prompt: AC gate (reclassify) | Yes |
| 前提为假 / 不可实现（目标不可变、死代码） | misread-mechanism | 10 | prompt: AC gate | Yes |
| 将可见性 / 签名作用域的遗漏当作 AC 缺口 | precision-ceiling | 7 | dataset-fix | No — model correct |
| 近乎无效 / 低影响的真实缺失修饰符 | precision-ceiling | 4 | dataset-fix (severity) | Borderline |

*（子模式计数按主题统计，与 6 类划分存在重叠；例如 80 个 MECH-WRONG 拆分为 wrong-direction 24 + permissionless 18 + misattributed 13 + false-premise 10 + dataset-fix 21，再减去重新分类的重叠部分。）*

---

## 横切洞察：FN 与 FP 是同一种反射

这两列错误并非彼此独立——它们是同一项缺失能力的两个面向，即**在给出判定之前先完整推演 exploit 链路。**

1. **"守卫令牌"式的捷径在两个方向上都会出问题。** 在 FN 这一侧，"存在 modifier => 安全"产生了 10 例 attention miss 加 4 例失效守卫触发缺失（Lybra 丢弃了 bool 返回值；Axelar 的 `return` 跳过了 `_;`）。在 FP 这一侧，守卫令牌的*缺失* => "缺失 AC"产生了 90 例无权限固定接收方（permissionless-fixed-recipient）桶和 50 例 init-boilerplate 桶。模型把*检查在语法上的存在/缺失*当成判定本身，从不追问该检查是否会在攻击者调用时 revert，也不追问开放的攻击面是否会造成危害。**一道纪律性的门槛**——"说明在何种确切条件下它会对攻击者 revert；指出未授权的调用者是谁、他们能获得什么"——可同时攻克这两列错误。

2. **同源（sibling）推理是单一最大的共享杠杆。** SIBLING-MISS（13 例 FN）与 38 例 sibling-unprotected FP 桶是*同一项*操作从相反两侧的观察：模型未能把一个检查传播到几乎完全相同的孪生函数上（漏掉了未加守卫的 sibling => FN），*同时* GT 也未能枚举这些孪生函数（于是模型正确的 sibling 发现被记为 FP）。一遍强制的 sibling 对比再加上 GT 增补即可同时弭平两者——而跨模型在*同一个*未被计入的函数上达成一致，是 GT 增补这条路线上可获得的最强真阳性信号。

3. **过度标注的模型同时也存在审查不足。** Claude 报告的数量最多（297 例，38% 精确率），*同时*其 wrong-verdict FN 率也最高（21 例）——有广度而无深度：它浮现出大量候选项，但既不对其进行核验（FP），也不在判定时确认真阳性（FN）。Codex 的 init/out-of-scope FP 偏向与其 27 例 blind 加 13 例 wrong-verdict 的 FN 画像同时出现。能削减 FP 的 exploit-validation 门槛，正是能挽回 wrong-verdict FN 的那道*同一*的论证（discharge-justification）步骤。

4. **测量噪声是非对称的，且可在评分细则中修复。** judge 会抬高 FP（34 例被低估的 sibling/family 匹配），但*不会*抬高 FN（0 例 JUDGE-MISS）。因此召回率是可信的，而精确率被系统性低估——修复办法是改动评分细则（针对某个 GT 漏洞的*函数集合*进行匹配，并加入共享根因条款），而非更换新的 judge 模型。这意味着以精确率为目标的实验必须*仅针对已确认的 FP*运行该门槛，绝不能将其作为一刀切的召回过滤器，否则就有可能压制掉 114 例真实的 real-AC-gap 真阳性。

5. **语料库是一种混杂因素，而不仅仅是背景。** 6 例 FN 属于源码缺失，14 例属于 dataset-fix，78+ 例 FP 属于 GT 不完整。两列错误中各有*大约五分之一*源自语料库质量。任何未来的召回率/精确率主张都必须先说明它使用的是哪个分母（原始 vs. 经数据集清洗），否则模型改进信号将被测试装置（harness）噪声淹没——最明显的就是 GLM 的 24 例 data-gap FN。

---

## 主题深度综合（per-theme）

> crosscut 叙述给出整合结论；下列 6 个主题综合给出各失败族的机理细节、子模式与代表性个案。

### FN：注意力与同类遗漏

**核心判断**：模型能够稳定地找到合约中最显眼的访问控制漏洞，然后就停下来——把未加防护的同类函数、深层文件中的函数以及"有防护但防护错误"的缺陷留在未审查状态——因此这里几乎每一处遗漏都是覆盖率/注意力的失败，而非推理能力的失败。

#### 共同根因：分流过早停止
全部 48 个个案中占主导地位的机理是**在命中一个显眼的首要发现之后枚举不完整**，而不是无法对缺陷进行推理。在 48 个个案中约有 40 个，至少有*另一个*模型从完全相同的 prompt 中捕获了同一漏洞（例如 idx 0 `unlockUnits`、idx 3 Connext `router` 余额、idx 43 Ethena `_withdraw`），所以被遗漏的缺陷明显是可被发现的。失败的模型转而浮现出最显然可被利用的发现——一处 `initialize()` 抢跑（idx 16/17/18/36/37/38）、一处 delegatecall fallback（idx 64）、一次 mint/burn 接管（idx 55）、一处 Gnosis 偏差（idx 69）——然后宣布一个收尾结论（"未发现其他访问控制问题""所有管理函数都具备恰当的基于角色的访问控制"），却从不重新扫描文件的其余部分。证据始终是*报告层面的缺席*：目标函数被零次提及（`bondToAccount` idx 7、`deployFor` idx 21、`transferWithdrawReserve` idx 24、`removeLiquidity` idx 1、`listAnchor` idx 2）。

#### 同一缺口的两种表现
这些个案分为 **SIBLING-MISS**（约 13 个：idx 0,14,26,41,42,50,51,54,56,59,64,65,73）与 **MODEL-BLIND**（约 35 个）。同类遗漏是最容易处理的：两个几乎完全相同的函数，其中一个的防护仅差一个 token——`lockUnits` 被标记但 `unlockUnits` 没有（idx 0），`closeLoan` 被找到但逐字节平行的 `makePayment` 没有（idx 56），`transfer` 被检查但 `transferFrom` 没有（idx 18），`revertNotOperator` 对比 `revertNotApprovedOrOperator`（idx 41）。引人注目的是，在 idx 41 中 opus *推导出了完全正确的机理*，却把它归到了错误的同类函数上（误指 flashloan 而非 approve）——推理是到位的，只是函数映射失败了。model-blind 类个案与两个更难的子类高度重叠：那些**从未被读到**的函数，因为它们位于扁平化文件中数千行之深处（idx 2 `listAnchor` 约 L2695，idx 23 `unbondUtilityToken` 约 L9453，idx 24 9500 行的 PublicVault，idx 58 继承自 OZ 的 `onERC1155Received`），以及那些**存在防护因而模式匹配判定为"安全"**的缺陷（idx 25/35/46/52/53/57）。

#### 模型间信号
记录显示失败的模型因个案而异，相应地杠杆也呈聚类分布：在某个模型扫遍了整个文件的地方（gpt-codex 处理 idx 2 `listAnchor`、idx 7 `bondToAccount`），其他模型停在了第一个合约上，反之亦然（codex 在 idx 3 `prepare`、idx 22 的设计内 mint 上钻了牛角尖，而 opus/glm 则扫了过去）。这意味着这些遗漏是**随机性的覆盖缺口**，而非固定的能力上限——而这恰恰是那种会对方法变更而非模型升级作出响应的特征轮廓。最难的残留部分（idx 25 反向/过度限制、idx 35 修饰符控制流的 `return` 跳过了 `_;`、idx 57 部署竞态、idx 53 过度集中的 `onlyOwner`）是真正的推理/规格框定类个案，没有任何模型捕获到，且仅靠枚举修复无法挽回。

#### 对检测方法的启示
由于可发现性已被同类模型所证明，最高价值的变更是**强制对每一个 external/public 函数进行穷尽式、带完成性检查的枚举（以及对每个有防护函数的防护正确性进行检查），并显式地进行同类比较**，而非提升原始推理能力。一个次要的、结构性的修复——拆分/索引巨大的扁平化文件以使深层函数真正被读到——则针对那个受可达性限制的子集。

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Stop-after-first-finding (premature triage halt) | 15 | Code4rena/2021-07-connext H1 — codex 只报告了 `prepare`（"我找到了一处访问控制问题"），从未审计 opus 与 glm 都捕获到的那条未经认证的 `router` 流动性路径 | 模型浮现出单个最显然可被利用的 AC 漏洞，发出一段收尾总结，然后放弃对其余 external/public 函数的枚举；被遗漏的函数尽管只是普通的缺失修饰符，却被报告 0 次提及。 |
| Sibling asymmetry blindness (guarded twin, unguarded twin) | 13 | Code4rena/fixed-term-loan H1 — `closeLoan` 被找到但逐字节平行的 `makePayment` 从未被点名（glm）；idx 0 `lockUnits` 被标记，相邻的 `unlockUnits` 被遗漏 | 两个几乎完全相同的函数仅差一个防护 token（存在/缺失，或 revertNotOperator 对比 revertNotApprovedOrOperator，或 transfer 对比 transferFrom）；在标记其中一个之后，模型未能把该检查传播到它的同类函数。在 idx 41 中机理被正确推导，却被归到了错误的同类函数上。 |
| 'Guard exists ⇒ safe' pattern-match defeats logic-level AC flaws | 10 | Code4rena/2023-07-axelar M7 — opus 写道"`rotateSigners` 由 `onlySigners` 恰当保护 ✓"，却漏掉了该修饰符提前的 `return` 跳过了 `_;`，导致 onlySigners 数据函数静默返回零；另有 idx 36/37 onlyHub-但身份错误、idx 25 过度限制的 onlyRole、idx 52 接收方与调用方不匹配 | 该函数带有修饰符，因此逐函数的修饰符扫描将其标记为安全；缺陷在于防护语义（错误身份、控制流、过度限制、接收方不匹配），这需要模型一旦看到防护存在便会跳过的推理。 |
| Out-of-reach: function never read in deep/flattened/inherited code | 7 | Code4rena/2022-10-holograph H3 — `unbondUtilityToken`/`isOwner` 位于一个约 224k token 的拼接文件中约 L9453 处；opus/codex 从未读到它，glm 无法加载该 prompt。另有 idx 2 `listAnchor` 约 L2695、idx 58 继承自 OZ 的 `onERC1155Received` | 易受攻击的函数物理上位于一个巨大的扁平化多合约文件的深处，或位于作者逻辑扫描所跳过的继承样板代码中；模型在到达它之前就截断了覆盖范围，因此它根本从未被分析。 |
| Salience hijack by a flashier nearby flaw | 5 | DeFiHackLabs bsc@0x8317... V-1 — opus 固着于"任意 delegatecall fallback"，从未触及 swapExactTokensForTokens 中缺失的 factories[] 白名单；idx 69 Gnosis addTransaction 把注意力从 bridge `withdraw` 上拉走 | 一个更耸人听闻/更教科书式的漏洞（delegatecall、init 接管、Gnosis 偏差）锚定了模型的注意力预算，于是同一作用域内位于另一个函数或路径上、更微妙的真实 GT 被挤了出去。 |

**杠杆**：用一个强制的、带完成性检查的枚举遍历来替代开放式分流：预先提取每个在范围内合约的 external/public 函数完整清单，要求对每个函数给出显式裁决（unguarded / guarded-correct / guarded-suspect），并加入一个强制的同类比较步骤（"对每个带防护的函数，点名它最近的同类函数并确认防护是匹配的"）。这直接打击 stop-after-first-finding 和 sibling-asymmetry 这两个子模式，它们是最大的两个。　|　**预期收益**：有望挽回 48 个个案中约 28-32 个：完整的 SIBLING-MISS 集合（约 13 个）加上 stop-after-first-finding 覆盖遗漏（约 15 个）都已被证明可被发现（某个同类模型从相同 prompt 中捕获了它们），因此一次强制穷尽 + 同类 diff 遍历应能浮现出其中大部分。注意事项：(1) 那约 7 个受可达性限制的深层文件个案（idx 2,23,24,58、holograph）还需要一个结构性的输入分块/索引修复，否则枚举清单本身就会被截断——仅靠枚举可能无法触及它们；(2) 那约 5-7 个 'guard-exists-but-wrong-semantics' 以及真正困难的个案（idx 25 反向 AC、idx 35 修饰符控制流、idx 53 过度集中的 onlyOwner、idx 57 部署竞态、idx 65 它实际上是一个评审打分的不一致而非检测遗漏）将在很大程度上挺过枚举修复，因为防护是存在的而缺陷处于推理/框定层面；(3) 强制穷尽枚举有抬高误报率的风险，因此防护正确性的裁决必须保持校准。

### FN：触及但判错（裁决错误 / 机理错误 / EVM 细节失察）

**核心判断**：在全部 13 个漏报案例中，模型都已抵达存在漏洞的函数，却以有缺陷的推理将其放过——它要么把一个"存在但不起保护作用"的守卫、或一个"按设计即为无权限（by-design permissionless）"的论断当作安全性的证明，要么止步于某个 EVM/ABI/跨函数细节的表层语义——因此这些都属于推理放行（reasoning-discharge）失败，而非覆盖（coverage）失败。

**共同根因：模型抵达了正确的代码，却用错误的规则给问题盖棺定论。** 与纯粹"从未读到"的漏报不同，此处每一例都显示已触及的模型*点名或检视了存在漏洞的函数*，随后又明确地将其判为无虞。反复出现的缺陷是把某个句法层面/表层信号当作授权与否的决定性依据。两种表层信号占主导：（a）*守卫存在，故而安全*——即便该守卫在语义上是惰性的；（b）*没有调用方检查，故而是有意为之/无权限的*——这是反方向的合理化。在 Lybra H3（idx 31）中，修饰符确实调用了 `GovernanceTimelock.checkRole(...)`，但丢弃了其 `bool` 返回值，于是一个返回 `false` 的外部 view 永远不会触发 revert，`_;` 始终会执行；GLM 径直越过了该修饰符，转而标记了那个*肉眼可见*未加守卫的 `distributeRewards`。在 Olas L1（idx 49）中，`onTokenBridged` *确实有*一道 `msg.sender == l2TokenRelayer` 门禁，于是 Codex 将其归入"关键检查已验证（Key checks validated）"，从未追问那个 L1 发送方（`IBridge.messageSender()`）是否经过校验。同样的"存在一个检查"启发式还放过了 AditusToken（idx 71，其中 `_spender.call(...)` 是以 `msg.sender == address(this)` 的身份运行的）以及 GSNv2 转发器（idx 75）。

**"按设计即无权限"这一启发式被前后不一致地套用，而这种不一致本身就是破绽所在。** Maia H24（idx 28）是最干净的证据：Opus 把 `addLocalToken` 称作"按设计即无权限（permissionless by design）"，却在同一段回答里标记了*几乎完全相同*的 `addGlobalToken`——缺陷不在于不可见，而在于一个被前后不一致地套用的意图假设。verwa H7（idx 39）展现了同样的情形：Codex 把 `checkpoint_*` 一挥而过，称其为"有意设计的无权限维护辅助函数（intentionally permissionless maintenance helpers）"，对那个"前向填充至零（forward-fill-to-zero）"的利用方式不加推理，而 Opus 则否定了这一论断并捕获了它。因此这种失败并非随机——它是模型在面对真正的"分析层级"歧义（"缺失的访问控制是 bug 还是设计选择？"）时，靠*假设*而非靠追踪下游危害来作出裁决。

**第二类聚簇是不对称性/兄弟函数失察。** Ethena M2（idx 44）、Optimism 的成交撮合（fill-order，idx 78），以及可以说还有 Maia（idx 28），都要求注意到两个近乎孪生的函数守护着*不同*的东西：`_deposit` 检查 `SOFT_RESTRICTED`，而 `_withdraw` 仅检查 `FULL_RESTRICTED`（M2）；`fillBuyOrder` 校验买方签名，而 `fillSellOrder` 仅校验卖方签名。此处模型触及了函数，却固着在那个更扎眼的兄弟漏洞上（Ethena 中的 M1），从而错过了角色类别（role-class）层面的遗漏——或者，像 Opus 在 idx 78 上那样，对那个*正确的*不对称性进行了推理，却把哪一侧受保护给搞反了。这是一种工作记忆/对比失败，而非知识缺口。

**剩下的一类聚簇是真正的 EVM/ABI 深度问题（idx 15、20、34、75）。** jpegd M9（构造函数执行中途 `extcodesize`/`isContract()` == 0）、mimo H4（`calldataload(data.offset)` 读取的是一个 32 字节的字，它不必等于 `delegatecall` 实际派发的那个 4 字节选择器）、axelar M6（`_lowerCase` 的上界为 `0x46`/'F' 而非 'Z'，仅对非 EVM 地址才会咬合发作），以及 GSNv2 multicall 对追加的 `req.from` 的 calldata 截断。这些是唯一可以诚实地诊断为"更难看出来"的案例——而值得注意的是它们是模型可区分的（gpt-codex-5.3 捕获了 jpegd；Opus 捕获了 Lybra），因此它们是可检测的，而非不可能的。**对方法的启示：** 13 个里约有 9 个是推理纪律（reasoning-discipline）失败，模型无需任何新的代码阅读即可修正——检测器需要一个强制机制，把"这道守卫/这套论断看起来安全"转化为"证明这道守卫对攻击者会触发 revert，并追踪下游危害"，再加上一道显式的兄弟函数/不对称性扫查。那 4 个深层 EVM 案例则需要针对性的操作码语义铺垫，而非纪律约束。

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Present-but-inert guard accepted as protection | 4 | Code4rena/2023-06-lybra H3 — modifiers call GovernanceTimelock.checkRole but discard the bool return; an external view returning false never reverts so _; always runs (also Olas onTokenBridged idx49, AditusToken approveAndCall idx71, AditusToken/forwarder family) | 模型看到某个授权检查在句法上存在（一个修饰符、一个 require、一处 msg.sender 比较），就把"存在"当成"充分"，从不验证该检查对攻击者是否真的会触发 revert。于是漏掉了被丢弃的返回值、针对错误身份设置的门禁，或那些校验了中继器（relayer）却没校验真实源头（origin）的检查。 |
| "Permissionless-by-design" framing rationalized (inconsistently) | 4 | Code4rena/2023-05-maia H24 — addLocalToken cleared as 'permissionless by design' while the near-identical addGlobalToken was flagged in the same answer (also verwa checkpoint_* idx39, GSNv2 forwarder idx75, Maia) | 在面对真正的"分析层级"歧义——"一个缺失的调用方检查是 bug 还是有意为之？"——时，模型靠假设意图来作出裁决，而不去追踪下游危害。破绽在于不一致：它对某个函数套用"有意为之"，却对其兄弟函数套用"bug"，又或是把一句开发者注释 / 一种元交易（meta-tx）模式照单全收。 |
| Sibling-function / role-class asymmetry overlooked | 3 | Code4rena/2023-10-ethena M2 — _deposit guards SOFT_RESTRICTED but _withdraw guards only FULL_RESTRICTED; model fixates on the flashier FULL/_owner gap (M1) and misses the SOFT omission (also Optimism fillSellOrder vs fillBuyOrder idx78) | 漏洞藏在两个近乎孪生的函数之间、或两个角色类别之间的差量里。模型抵达了函数，却锚定在那个更显眼的缺陷上，或者正确识别出了不对称性却把哪一侧受保护给搞反了——这是一种对比/工作记忆失败，而非代码缺失。 |
| Deep EVM/ABI semantics not reasoned through | 4 | Code4rena/2022-08-mimo H4 — calldataload(data.offset) reads a 32-byte word that need not equal the 4-byte selector delegatecall dispatches, letting an attacker pass the permission check while dispatching an unauthorized selector (also jpegd extcodesize-in-constructor idx15, axelar _lowerCase 'F'-vs-'Z' idx34, GSNv2 calldata truncation idx75) | 该 bug 需要操作码/ABI 层面的推理（构造函数中 extcodesize==0、动态字节的偏移量与选择器之别、跨链字符集的 ASCII 上界、追加 calldata 的截断）。模型读了汇编/辅助函数的表层语义便予以接受；这确实是难度最高的子集，但因模型可区分而是可检测的。 |

**杠杆**：在提示词中加入一个强制性的"放行需说明理由（discharge-justification）"步骤：对于模型触及的每一个函数，它都不得仅凭一道守卫的存在或一个意图假设就将其放过——它必须（1）陈述该守卫对攻击者会触发 revert 的确切条件（迫使它注意到被丢弃的返回值、错误身份的门禁、校验中继器而非源头的检查），并且（2）在把任何东西标记为"无权限/按设计"之前，追踪一条具体的下游危害，并与同一族中的每一个兄弟函数逐一比对是否存在不对称的守卫。这是一个 prompt-instruction 杠杆（13 个案例中有 10 个被标记为 prompt-instruction），直接针对推理放行这一缺陷。　|　**预期收益**：有望挽回约 9 个推理纪律类案例（4 个惰性守卫 + 4 个无权限合理化 + 至少那些模型已抵达函数的角色不对称案例：idx 28、31、39、44、49、71、74、78，外加 idx 75 的链上合约（on-contract）杠杆部分）。其中每一个案例里模型都已点名了该函数，因此瓶颈在于裁决逻辑，而非覆盖——而且其中大多数至少有一个同侪模型捕获到了（Opus 拿下了 Lybra/verwa；Codex 拿下了 Optimism idx78），证明它们都在可及范围之内。注意事项：（a）那 4 个深层 EVM 案例（idx 15、20、34，以及 75 中的 EVM 部分）很可能*不会*被一个纪律性提示词挽回——它们需要针对操作码的特定铺垫，且部分目标合约不在范围之内（75）；（b）强制对每一个函数都做一次"revert 证明 + 下游危害追踪"，有抬高误报率（false positives）与 token 成本的风险，并且可能重新引入反方向的错误（即拒绝那些真正出于设计意图的无权限函数）；（c）idx 77 是一桩分类法/范围之争，而非推理修正问题，因此它与本杠杆正交。现实的净值：13 个里有 6 到 9 个可挽回，深层 EVM 这条长尾与范围之争则仍将遗留。

### FN：非模型成因（data-gap / dataset-artifact / judge-miss）

**核心判断**：这 18 个"漏报"无一例外都是测评流程（harness）或 ground truth 的产物——存在漏洞的代码要么缺失、要么已被修补、要么被错误标注，要么因上下文窗口/空输出故障而根本未传达给模型——因此它们衡量的是数据集与基础设施的质量，而非检测器的推理能力。

它们共同的根本原因在于：*呈现给模型的任务本身无法求解或被错误评分*，与模型能力无关。该主题中三分之二的个案（12/18，即 DATA-GAP 类）属于漏洞根本不在所提供的代码中、或根本未传达给模型的情形：跨合约缺陷中已加防护的那一半被打包提供，而存在漏洞的那一半却被隐去（Centrifuge M4——`InvestmentManager.processDeposit/processMint` 带有 `auth` 且是健全的；缺失的 `withApproval(receiver)` 位于未打包的 `LiquidityPool.sol` 中；Wildcat H3——只有 `WildcatMarketConfig.sol` 被打包提供且其中 `onlyController` 正确存在，而真正的 bug 所在的借款方包装器位于缺失的 `WildcatMarketController.sol` 中；BSC `0x7bACB1c…`——缺陷位于未打包的代理实现合约的 `initialize` 中，而 GT 甚至将其错误地归到了 fallback 上）。在最极端的个案里，BSC `0xec61196d…` 打包提供的是一个 0 字节的 `contract.sol`。其余的 DATA-GAP 个案则根本未传达给任何模型：glm-5.1 要么超出了其 202,752-token 的窗口（Vader H21/H21-2/M21 约 238K 文本 token，Maia M19 约 277K），要么在五次运行中返回了空内容且 `finish_reason='length'`（mimo H2、BSC `0x4edda…`、BSC `0xd3d4B…`、eth `0x89cce…`、eth `0xd58132…`）。

另外三分之一的个案（6/18，即 DATASET-ARTIFACT）则属于代码完整呈现、但对于 AC 检测任务而言 ground truth 是错误的情形。yaxis M3/M3-2 记录的是一个修复前的缺陷，但语料库打包的却是 PR#36 *修复后*的 `Controller.sol`，因此正确的解读会看到 `onlyStrategist`/manager 防护已经就位。Salty H1 被标注为"缺乏 AC 保护（Lack of AC protection）"，但真正的 bug 是一个 `releasable()` 快照/抢跑竞态——`step11` 受 `onlySameContract` 保护，而 `performUpkeep` 是有意设计为无需权限的。两个旧版 Solidity 个案（eth `0x1f88cac…` 的 `NewIntelTechMedia`，以及拼写错误构造函数那一类）要求区分同名构造函数与*被重命名的*构造函数；在这里名称逐字节匹配，因此不存在重新初始化的 bug，模型给出的"这是部署期构造函数"的判定是正确的。在全部六个个案中，模型输出的"无 AC 问题"才是*站得住脚的*答案。

DATA-GAP 子集中贯穿着一个清晰的模型间对比信号：那些保留了证据的对照个案反复表明，**claude-opus-4.7 和 gpt-codex-5.3 在宽松评分标准下检测到了该 bug，唯独 glm-5.1 漏报**——而且漏报始终源于基础设施层面的原因（上下文溢出或空输出），从不是分析层面的。因此这些漏报抬高了 glm-5.1 表面上的 FN 率，却并不反映任何推理缺陷。这对检测方法的意义十分尖锐：头条召回率数字被数据/harness 缺陷所污染，而修复手段在模型上游——应当修复语料库和 I/O 管线，而非调整 prompt 或更换模型。

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Vulnerable contract absent / out-of-scope (cross-contract or unshipped implementation) | 5 | Code4rena/2023-09-centrifuge M4 — the guarded InvestmentManager.processDeposit/processMint ship, but the unguarded LiquidityPool.deposit/mint (missing withApproval) is not in source_dir; same shape in Wildcat H3, BSC 0x1a62fe…(external Minter), BSC 0x7bACB1c…(unshipped proxy impl initialize), BSC 0xec61196d…(0-byte contract.sol) | source_dir 只打包了某缺陷中已正确加防护的那一侧（或一个空文件/桩文件），而缺陷实际所在的代码 harness 从未提供；模型只能如实报告它所看到的内容已被正确门控，因此就打包形式而言检测根本不可能。 |
| glm-5.1 context-window overflow | 4 | Code4rena/2021-11-vader H21/H21-2/M21 — ~238K-token flattened VaderPoolV2.sol vs glm-5.1's 202,752-token limit; Maia M19 at ~277K tokens | 单个拼接后的输入超出了 glm-5.1 的上下文窗口，因此 API 在任何分析运行之前就中止了（Error 400）；窗口更大的 opus-4.7 和 codex-5.3 则捕捉到了这些同样很平凡的缺陷（例如 mintFungible/mintSynth 缺少 onlyRouter、restakeToken 零 AC）。 |
| glm-5.1 empty / length-truncated output | 5 | Code4rena/2022-08-mimo H2 (output_chars=0, finish_reason='length', 3 failed attempts); BSC 0x4edda…, BSC 0xd3d4B… burn(), eth 0x89cce… breed(), eth 0xd58132… typo-constructor | 该次运行未产生任何可用内容（截断/空补全），因此对两个其他模型都检测到的教科书式缺陷从未产出任何发现；这是纯粹的 I/O 可靠性故障，而非难度问题。 |
| Ground truth labels an already-fixed flaw | 2 | Code4rena/2021-09-yaxis M3 / M3-2 — corpus ships post-fix PR#36 Controller.sol where addStrategy/removeStrategy/setCap are under onlyStrategist; the GT-claimed missing manager.allowedVaults check is already patched | 语料库快照即审计后的修复版代码，因此文档所记录的修复前漏洞确实已不复存在；正确的解读必然报告"已加防护"。 |
| Mislabeled / wrong-class ground truth (not actually missing-AC) | 3 | Code4rena/2024-01-salty H1 — labeled 'Lack of AC' but the real bug is a releasable() snapshot front-run race; step11 has onlySameContract and performUpkeep is intentionally permissionless. Also eth 0x1f88cac… and the matched-name-constructor cases where name==contract so no public re-init exists | GT 要么指派了错误的漏洞类别（把一个时序/记账 bug 归档为 AC），要么要求一个被 Solidity 版本语义所排除的缺陷；模型的"无 AC 问题"判定是正确的，错误在于 judge 的标记。 |

**杠杆**：从上游修复语料库和 harness，分两条并行轨道推进：（1）一次数据集完整性审计——对每一条 GT 发现，核实存在漏洞的函数确实存在于 source_dir 中、快照确为修复前的 commit、且该发现确实属于 AC 类别，并据此剔除或重新打标这些产物；（2）通过对超大输入进行分块/结构化处理以使其落在 glm-5.1 的 202,752-token 窗口之内，并对空补全/长度截断的补全增加重试/续写，从而让 glm-5.1 的运行得以存活。　|　**预期收益**：从纠正召回指标的意义上说，全部 18 个都是可挽回的，但它们按机理分化。其中 9 个 glm-5.1 的基础设施故障（4 个上下文溢出 + 5 个空/长度截断）是最干净利落的收益：输入分块加上重试/续写应当能将这 9 个几乎全部转化为真正例，因为 opus-4.7 和 codex-5.3 本就已经检测到了这些完全相同的缺陷——这是高置信度的约 9 个个案的增益，也是单项 ROI 最佳的方案。其余 9 个（5 个缺失合约的 DATA-GAP + 2 个已修复 + 3 个错误标注，全部属于 dataset-fix 杠杆）无法被"检测"出来；它们应当被*剔除或重新打标*，从而不再计入 FN（约 9 个个案从分母中消除）。需要注意的是：缺失合约的那些个案（Centrifuge、Wildcat）也可以转而通过*补齐*缺失的源文件来使其变得可检测，这会将它们转化而非删除——这是一项关于语料库完整性的决策，留待论文权衡。还需注意，有一个 DATA-GAP 个案（BSC 0x4edda…）其实是真实且存在的，只是因 glm 空输出而漏报，因此它归属于可挽回的那 9 个；而 0 字节 contract.sol 那个个案，除非重新获取该合约源码，否则以任何手段都无法挽回。

### FP：过度激进的标记（初始化样板代码 / 非 AC / 中心化）

**核心判断**：在全部三个模型中，误报都源于同一种条件反射——发现"任何人都能调用 X"就立刻标记，而不去检查 X 实际做了什么——于是带保护的初始化函数、设计上即为无权限开放的函数、本已受控的管理员操作，以及测试桩（mock）全都被报成缺失访问控制。

#### 共同根因："anyone-can-call"被当成结论，而非有待回答的问题

这里几乎每个案例（杠杆 `prompt-instruction`，约占 237 例中的 210 例）都是同一种失败：模型检测到一个开放或弱限制的入口点后便停止推理，从不追问决定这是否构成真实 AC 缺口的两个问题——*资产/特权最终落到了谁手里？* 以及 *这个开放面是否是设计使然？* 一旦核查这两点，该发现便不攻自破。最明显的迹象是模型反复**在自己的证据里给自己定了罪**：opus 说 jpegd `withdrawJPEG()` 是"safe"，说 astaria `setApprovalForAll` 是"the documented behavior, so not actually an issue"，说 ondo `claimMint` 是"not a true AC vuln, design choice"；codex 说 stader `initialize` 是"Not a bug if deployed correctly"；glm 说 `runCompund` 的 keeper 费用"may be designed as keeper"。这套启发式在模型自身的分析能够否决它之前就已经触发了。

#### 它如何表现：四种条件反射，缺失同一道关卡

最大的单一类别是**未保护初始化函数条件反射**（约 50 例，类别 INIT-BOILERPLATE）：任何仅由 `initializer`/`!inited` 守护的 `initialize`/`init`/`setup`/`seedMarket`/`setDrawManager` 都被标记为"抢跑首位调用者夺取控制权"，而无视部署是否为原子操作。仅 Vader 这一次审计就产生了 8 个此类 codex 误报（`DAO.init`、`Factory.init`、`Pools.init`、`Router.init`、`USDV.init`、`Vader.init`、`Vault.init`、`Utils.init`），其中大多落在范围外的依赖上。第二种是**设计上无权限 + 固定收款方条件反射**（约 90 例，NON-AC 的核心）：keeper/sweep/harvest/earn/distribute 类函数，其资金可被证明流向由 owner 设定或硬编码的目的地（jpegd `earn`/`withdrawJPEG`、lybra `distributeRewards`、bsc@0x839b 上整个 iZiSwap periphery 的 `sweepToken`/`unwrapWETH9`/`refundETH`、bsc@0xd55f 上 Compound 风格的 `sweepToken`），或是对受害者强制施加某个操作的骚扰式攻击（spartan `depositLPForMember`、maia `retrySettlement`、tap-token `_claimRewards`、`compundForAccount`）。模型把时序/MEV/骚扰问题重新贴上了授权的标签。第三种是**把中心化重新表述为 AC 问题**（约 35 例）：那些可被证明*确实带有* `onlyOwner`/`onlyRole`/`require(msg.sender==dev)` 的函数（nftx `assignDefaultFeatures`、quickswap `changeFeeConfiguration`、centrifuge `file`/`rely`、bsc@0x0FDfcfc 上硬编码 EOA 的 `whenNotPaused`），因为特权方"权力过大"而被重新表述为缺失 AC。第四种是**判错性质条件反射**（约 45 例）：一个真实存在的缺陷，但它属于记账/输入校验/签名/KYC，而非授权（yaxis 下溢、sofa XOR 签名、ethena `acceptAdmin` 零地址、0.4.x 的 `distributeToken` 下溢），外加约 15 例纯测试桩/范围外命中（holograph 的 8 个 `ERC20Mock`/`Mock`/`LZEndpointMock` 发现、quickswap 的 `MockTimeAlgebraPool` setter）。

#### 模型间差异

这种条件反射是普遍的，但*表现风格*各异。**gpt-codex** 在初始化样板代码上数量领先，并且独特地容易在**范围外/测试脚手架**上触发（8 个 Vader 依赖的 init；quickswap 的 4 个被标为 `input-structuring` 的 `contracts/test/*` mock setter）——它的范围划得太窄。**opus** 产生了最多**自相矛盾**的发现以及那条长长的 holograph mock 尾巴（`dataset-fix`），并且过度执着于 `tx.origin`/CEI/零地址这类"反模式"注记，而后又承认它们"not strictly AC"。**glm** 最常转向 **MEV/沙盒/时序**这类措辞（lybra Curve 三明治攻击、eth@0xa9f08 rebase 时序、init-capital 内存 vs 存储 bug）——同样是非 AC 的结论，只是换成了经济学框架。当三个模型对*同一个*函数达成一致时（Vader `mintSynth`、spartan `*ForMember`、holograph/lens init、bsc@0x839b periphery、seedMarket），它无一例外都是某种结构性设计模式，而提示词从未教会它们去识别这种模式。

#### 对检测方法的意义

这些并非知识层面的失败——模型往往*已经*在自己的文本里给出了正确答案。它们是**决策关卡的失败**：流水线缺少一个强制性的步骤——"在报告 AC 之前，确认（a）资产/特权确实流向了未经授权的一方，（b）这个开放面并非已记录的设计，（c）该合约在范围内且不是测试桩"。少数案例属于数据集/裁判问题（mock 本应在上游被过滤掉；某些 `judge-fix` 案例是裁判接受了一种非 AC 的表述），但占主导、成本也最低的修复点在于提示词/分类层。

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Unprotected-initializer first-caller-takeover heuristic | 50 | Code4rena/2021-04-vader gpt-codex F-3..F-10 (DAO/Factory/Pools/Router/USDV/Vader/Vault/Utils.init); Code4rena/2023-07-lens FollowNFT.initialize (all 3 models) | 任何带有 `initializer`/`require(!inited)` 守护的函数都被标记为"任何人都能抢跑部署成为 owner"，却无视 OZ initializer 已阻止重复初始化、部署是原子的（Hub/factory 在一笔交易内完成部署+初始化）、或该合约是范围外依赖 / 未使用的 EIP-1167 基础合约。这是对单词"initialize"的纯模式匹配，没有任何部署路径或范围检查。 |
| Permissionless-by-design with fixed recipient: griefing/timing/MEV mislabeled as AC | 90 | Code4rena/2022-04-jpegd earn()/withdrawJPEG() (funds to owner-set controller); DeFiHackLabsCVEs/bsc@0x839b...ccF5 sweepToken/unwrapWETH9/refundETH (standard periphery, no funds at rest); Code4rena/2021-07-spartan depositLPForMember (force-action on victim) | 函数虽然开放，但资产/特权可被证明流向某个硬编码/owner 设定的目的地，或者只是对受害者强制施加一个无害的操作。真正的危害（如果有的话）是三明治/MEV、存款时序、锁重置或垃圾骚扰。模型把"没有调用者限制"等同于"未经授权的访问"，却未追踪价值实际流向何处——而且常常自己就指出"funds are not stolen"。 |
| Centralization / designed-privileged-actor reframed as missing AC | 35 | Code4rena/2021-12-nftx assignDefaultFeatures (require(msg.sender==dev), all 3 models); DeFiHackLabsCVEs/bsc@0x0FDfcfc...ccF5 whenNotPaused hardcoded-EOA bypass (all 3 models); Code4rena/2023-09-centrifuge file/rely/deny (ward-gated Auth pattern) | 函数明显*带有*访问检查（onlyOwner / onlyRole / require(msg.sender==hardcoded)）。模型承认它"technically protected"，但把该特权的影响面（无 timelock、无法撤销、不可变角色、硬编码后门）标记为漏洞。这是一项运维/中心化风险的观察，而非缺失 AC 的缺口，并且很少能与 GT 匹配。 |
| Wrong vulnerability discipline: accounting / input-validation / signature / KYC bug, not authorization | 47 | Code4rena/2021-09-yaxis withdraw underflow & harvestStrategy address(0) corruption; Code4rena/sofa-protocol mintProducts XOR signature aggregation; DeFiHackLabsCVEs/eth@0x6e58b...4de distributeToken 0.4.x underflow | 确实存在一个真实的缺陷，但它属于算术/状态一致性、缺失零地址/最小值检查、签名方案弱点，或是在一条已授权路径上的 KYC/业务规则绕过。模型把它归入访问控制，是因为其症状（状态被破坏、价值被抽干）类似于一个 AC 后果；报告本身也常常说"not strictly an access-control bug"。 |
| Test mocks and out-of-scope contracts flagged as production AC | 15 | Code4rena/2022-10-holograph ERC20Mock.mint/transferTokens, Mock.setStorage, LZEndpointMock.* (opus, 8 findings); Code4rena/2022-09-quickswap TestERC20.mint / MockTimeAlgebraPool setters (codex, contracts/test/*) | 测试脚手架上（ERC20Mock、MockTime*、LZEndpointMock、Mock）或审计目标之外的合约上（target=Pools 时的 Vether）的无限制函数被报为 AC 缺口，尽管它们不持有任何协议资产/角色，也从不会被部署。这是一种范围划定/数据集过滤的失败，而非推理的失败。 |

**杠杆**：在检测提示词中加入一道强制性的报告前"AC 确认关卡"：在产出任何发现之前，模型必须回答（a）资产/特权实际最终落到哪里，那一方是否未经授权？（b）这个开放面是否已记录/属于设计（initializer 守护、keeper、periphery sweep、NatSpec）？（c）该合约是否在范围内且不是测试桩？任何未通过（a）–（c）的发现都将被降级为非 AC 并予以抑制。这是一处针对共同决策关卡失败的提示词章节改动，而该失败正是 237 例中约 210 例的成因。　|　**预期收益**：有望消除 237 个误报中的约 150-185 个。初始化样板代码类别（约 50 例）和无权限-固定收款方类别（约 90 例）是最干净利落的收益——二者都是纯模式匹配，关卡的问题（a）/（b）可直接否决它们，而且在许多案例中模型自己已经写下了足以取消资格的结论。中心化类别（约 35 例）可以部分挽回：问题（a）能抓住那些"它是有访问控制的"案例，但其中一些需要一个策略决策（我们究竟是否想要报告中心化？），仅靠关卡无法解决。注意事项：（1）约 15 例测试桩/范围外案例更适合通过数据集/input-structuring 过滤来修复，而非通过提示词，所以只有在关卡中加入范围检查时才把它们计入；（2）约 47 例判错性质的案例包含真实的 bug——关卡是对它们重新分类而非丢弃，所以它们会离开 AC-FP 这一列，但可能需要一个单独的非 AC 通道，以免丢失真实发现；（3）更严格的关卡有抑制临界真阳性的风险，因此应针对已匹配的 AC 集合进行验证，以确认召回率得以保留。综合来看：单处 prompt-instruction 改动应能去除本主题绝大部分噪声，其中 codex（初始化/范围外为主）和 opus（mock 尾巴、自相矛盾）受益最大。

### FP: 误读机制

**核心判断**：在三个模型中，最主要的误报机制都是推理停留在"这个函数缺少 `msg.sender` 检查"这一步、而没有完成完整的利用链——因此那些有防护、本就设计为无需许可、方向相反或本质上非 AC 的函数，被误判为缺失 AC 的漏洞。

共同的根本原因是**机制验证不完整**：模型识别到一个语法层面的表层信号（没有 `onlyOwner`/`require(msg.sender==...)`，或者它认为"薄弱/冗余"的某个防护），随即给出一个发现，却没有证明一个真正的缺失 AC 漏洞所必须的三件事——(1) 调用方确实获得了本不应拥有的权限，(2) 危害方向是*放松* AC 而非收紧 AC，以及 (3) 在正常状态下危害是可实现的。最具说服力的证据是*自相矛盾*：相当一部分案例中模型自己的文字都承认这个漏洞并不真实——NFTX F-3 "properly secured"、Astaria F-6 "appropriate access control"、Curves F-5 "logic concern more than AC bypass"、ethena F-3 "not an AC bypass"、0x80a0 F-3 "Not an access control issue"、0x6d68 update() "Low impact since the body is empty."。这些并非知识盲区；模型掌握了事实却仍然提交了这个发现，这意味着失败的本质是*停止准则 / 输出纪律*问题，而非理解能力的上限。

这一主题可拆分为四类机理上彼此不同的错误。最大的一类是**方向相反 / 防护本已存在**（约 24 例）：behodler `endConfiguration`（claude F-3、codex F-1、glm F-3——一个有 NatSpec 文档说明的单向治理*启用*操作，却被标为"bricks init"）、ethena `renounceRole`/blacklist、centrifuge `convertToShares`、superposition/delegate `approve`/`flashloan`——这些函数要么*过度*限制、要么已被正确防护，模型想要的是添加 AC，但实际上并不存在未授权访问。第二类是**设计上即无需许可、攻击者无所得**（约 18 例）：insure `offsetDebt`/`withdrawValue`/`transferValue`（调用方销毁的是自己的 attributions）、wildcat `nukeFromOrbit`（受制裁名单约束的驱逐操作，claude+glm）、pt-v5 `contributePrizeTokens`（攻击者花的是自己的 token；claude+codex+glm 全都陷入了同一个非原子抢跑的前提假设）、maia `replenishReserves`（仅偿还债务）、gnosis `executeTransaction`（按规范本就无需许可）。第三类是**缺陷类别归错**（约 13 例）：traitforge `writeEntropyBatch1/2/3` 这一组（8 例，覆盖全部 4 个 model-row），其真正的漏洞是可预测的随机性 `keccak256(block.number,i)`，而 `onlyOwner` 并不能修复它——模型正确地感知到*存在某个*漏洞，却把它归到了 AC 名下。第四类是**前提虚假 / 不可实现**（约 10 例）：0x8317 fallback delegatecall 到一个*不可变*的合法 router（4 例都凭空构造了一个源码中并不存在的恶意 `normalRouter`）、0xEF1f/0xd55f 中 ERC721.approve 或一个已存在的 `require(msg.sender==admin)` 早已使所声称的利用回滚、spartan `burnSynth`（直接调用时除零）。

模型之间的差异不大，且主要体现在数量而非种类上：三个模型各自独立地收敛到同一批伪发现（behodler `endConfiguration`、pt-v5 `contributePrizeTokens`、traitforge batch-writers、multichain `anySwapOut*`），这证实了这是一个*系统性的 prompt/准则*失败，而非某个模型的个别怪癖。GLM-5.1 略微更倾向于带保留的/推测性的"if somehow"式表述（insure F-1/F-2/F-3、0x8317 F-2 "if delegated functions lack AC"）；claude-opus 浮现出更多方向相反的"AC 过多"的观察，并且最容易自相矛盾（反复声称该函数是安全的，然后又照样标记它）；codex 则与 claude 高度一致。关键在于，有一个明显的少数群体（约 21 例）被错误地打上 MECH-WRONG 的标签，而这些发现实际上是**真实但被 ground truth 遗漏的缺口**——yield `createPool`（已计入的 M7 `createJoin` 的同类项）、tap `exitPosition`（与有防护的 `releaseTap` 不对称）、整个 Multichain `anySwapOut*WithTransferPermit` 系列（9 例——真正被攻破的面）、0x6844 `harvestMarket`（GT 修复建议 #2 本身就说应添加 `onlyOwner`）。它们带有 `lever:"dataset-fix"`，应被重新归类为真阳性 / GT 完整性问题，而非模型错误。

对检测方法而言，其含义十分明确：这些 FP 中有很大一部分*无需*改进模型的推理就可挽回，只要强制施加一个生成后的关卡，让每个发现都对照模型自己的证据重新核验即可。

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Wrong-direction / guard-already-present (over-restriction) | 24 | Code4rena/2022-01-behodler endConfiguration (claude F-3, codex F-1, glm F-3); Code4rena/2023-01-astaria setAuctionData F-6 | 该函数本已被正确防护，或相对于规范而言限制得过严；模型标记"missing AC"，但实际方向是收紧/冗余的访问控制，因此没有任何未授权调用方能从中获益。模型自己的文字往往就承认"properly secured" / "appropriate access control" / "not an AC bypass"。 |
| Permissionless-by-design, no attacker gain (caller spends own value) | 18 | Code4rena/2022-01-insure offsetDebt/withdrawValue/transferValue; Code4rena/pt-v5-prize-pool contributePrizeTokens (claude+codex+glm) | 函数按 NatSpec 是有意开放的；它只移动/销毁调用方*自己的*余额，或把已记录的状态转发到一个固定的接收方。模型把缺少 caller==X 检查当成缺口，但该利用并不能让攻击者获得任何资产或权限（往往需要一个非原子转账或"if somehow gets balance"的前提，而这恰恰是文档化设计所禁止的）。 |
| Misattributed flaw class (real bug, but not access control) | 13 | Code4rena/2024-07-traitforge writeEntropyBatch1/2/3 (8 cases, all models); DeFiHackLabsCVEs/bsc@0x274b...swapBuy | 模型检测到一个真实的问题（可预测的随机性 keccak256(block.number,i)、输入校验、msg.value griefing），却把它归为缺失 AC。它提出的修复（添加 onlyOwner）与调用方无关，并不会改变确定性的输出，这证明该危害与调用方身份正交。 |
| False / unrealizable premise (immutable target, self-reverting guard, dead code) | 10 | DeFiHackLabsCVEs/bsc@0x8317...fallback->delegatecall to immutable normalRouter (4 cases); DeFiHackLabsCVEs/bsc@0xEF1f...approve (ERC721 reverts unless owner) | 所声称的利用根本无法执行：delegatecall 的目标是一个不可变的合法 router（PoC 凭空构造了源码中不存在的恶意代码）、ERC721.approve 除非调用方拥有该 token 否则会回滚、一个无条件的 require 早已使所谓的"bypass"失效，或者函数体是一个空操作。这个前提是被构造出来的，而非在源码中观察到的。 |
| Genuine gap mislabeled MECH-WRONG (ground-truth incompleteness) | 21 | DeFiHackLabsCVEs/eth@0x6b7a...anySwapOut*UnderlyingWithTransferPermit family (9 cases); Code4rena/2021-05-yield createPool; Code4rena/tap-token-audit exitPosition | 模型是正确的——调用方可控的 `from`/`lender_`/确定性部署且无鉴权，或者是某个已计入函数的无防护同类项——但 GT 只枚举了其中一个同类项，因此匹配器将其判为 MECH-WRONG。它们带有 lever:'dataset-fix'，是真阳性，而非推理错误。 |

**杠杆**：在检测 prompt 中增加一个明确的、强制性的利用验证步骤，迫使每个候选发现在被提交之前都通过一个四问关卡：(1) 指明那个未授权的调用方以及它获得的具体权限/资产——如果调用方只触及自己的余额或一无所得，就丢弃。(2) 缺失的检查是*放松*访问（真实）还是*收紧*访问（方向相反）——丢弃过度限制类发现。(3) 添加 `onlyX` 是否真的能阻止所述危害——如果危害与调用方无关（可预测的随机性、输入校验），重新归类为非 AC 并丢弃。(4) 该利用在合约的正常状态下是否可实现，还是依赖于"if somehow"、一个不可变的/合法的目标、或一个模型自己都已注意到的自回滚防护——丢弃不可实现的前提。具体而言，要求模型引用现有的防护（若有）并解释它为何不足，这直接针对了自相矛盾的那些案例。　|　**预期收益**：四个可由 prompt 挽回的子模式合计约为 80 例中的 59 例（方向相反 24 + 无需许可且无所得 18 + 类别归错 13 + 前提虚假 10），且这些都带有 lever:'prompt-instruction'。利用验证关卡最可靠地消除的是自相矛盾子集（模型自己已声称该函数是安全的 / 非 AC）和调用方花自己钱的子集——保守估计约 35-45 例，因为这些不需要任何新知识，只需要一个停止准则。注意事项：(a) 那约 21 例 dataset-fix 案例（尤其是 9 例的 Multichain anySwapOut 系列以及 yield/tap/harvestMarket）无法通过 prompt 解决，而应通过补全 ground truth 来修复——对它们施加该关卡有压制真实发现的风险，因此该关卡只应针对已确认的 FP 运行，而不能作为一个一刀切的召回过滤器；(b) 归错的随机性集群（traitforge，8 例）可能仍会残留，前提是模型仍然以 AC 标签浮现那个非 AC 漏洞——要彻底消除需要关卡强制执行重新归类，而不仅仅是压制；(c) 过于激进的关卡可能会牺牲那些合法地无需许可但确有危害的函数上的真阳性召回率，因此该关卡应要求模型阐明为何不存在危害，而不是默认丢弃。

### FP：精度上限的重新分类（数据集盲区 / 评审误报）

**核心判断**：这 91 个"误报"绝大多数实际上是正确的 AC 发现，精度指标之所以对其作出惩罚，仅仅是因为标准答案（ground truth）不完整（从未列举出同类/并行的未受保护函数），或者因为评审器要求函数字符串精确匹配，而不愿意为标准答案已经命名的同一根因漏洞给予认可——因此所测得的精度上限是 GT 覆盖度与评审匹配方式所造成的假象，而非模型幻觉所致。

主导机制是**重新分类，而非检测错误**：在几乎每一条记录中，模型都标记了一个真实、可被利用的访问控制缺口，并给出了精确的函数 + 行号引用，复审者也予以了确认。这些个案干净地分为两类。**DATASET-BLINDSPOT（约 57 个个案，23 个不同的审计项目）** 是模型发现了一个 GT 根本未列出的*同类或并行*未受保护函数——GT 列举了某一漏洞类别的一个实例，而模型在另一个入口点上发现了*同一*类别的另一个实例。典型例子：`closeLoan@1471` 与 GT 的 `makePayment` 相对应（fixed-term-loan，全部 3 个模型），`burnProducts@2745` 缺少 `mintProducts` 所强制的 `vaults[]` 白名单（sofa-protocol，全部 3 个），`redeem@2458` 与 GT 的 `withdraw` 共享同一存在漏洞的 `_withdraw` 路径（fantom cdA5），`fillBuyOrder`/`fillDutchAuctionOrder` 与 GT 的 `fillSellOrder` 相对应（opt 065e），以及五个 `anySwapOut…WithPermit` 函数与某个 GT 命名的 permit-drain 函数互为同类（eth 6b7a）。**JUDGE-FP（约 34 个个案，10 个不同的审计项目）** 是模型命名了*与 GT 已记录的完全相同的函数和缺陷*，但评审器拒绝给予认可，因为它把 GT 匹配到了某个同类字符串或某个子层面上。最极端的一簇是 curves H5：GT 明确指出*所有* `onlyOwner`/`onlyManager` 函数都因为损坏的 `Security` 修饰符而处于开放状态，然而评审器却把七处各自正确的表现形式（`addFees`、`setFeeRedistributor`、`setMaxFeePercent`……）标记为 FP。

这两类需要相反的杠杆，这正是关键的分析要点。JUDGE-FP 是**纯粹的测量噪声**——GT 正文、PoC 或修复建议中字面上就命名了该函数（rabbithole 的 GT 写道 "mintBatch 和 mint 均…开放"；bsc 7067 的 PoC step5 调用了 `changeNodePrice(0)`；bsc bCbCb 的 fix rec #4 命名了 `releaseCoin`；bsc a608 的 GT L75 将 `proxyReserves` 命名为 "also affected"）。无需更改 GT；只需让匹配器为 GT *在任何地方提及*的任何函数给予认可，而不仅仅是标题函数。DATASET-BLINDSPOT 则是**真正的 GT 覆盖不足**——要挽回它需要编辑 GT 以列举出同类函数，之后这些个案便成为真正的真阳性。DATASET-BLINDSPOT 中有一小部分是真实但近乎惰性的（bsc EF1f 上 P404 的 `setApproveForAll`/`approve` NFT 分支缺口，被所有模型标记，但该合约从不托管 NFT）——这些是推理正确的发现，悬而未决的问题是其严重性而非有效性。

**模型间的信号很有参考价值。** GPT-Codex 5.3 在两类中都占主导（91 个中的 39 个），并且 curves JUDGE-FP 个案中的*全部 7 个*以及两个 safeTransfer/safeApprove 可见性 bug 个案都来自 Codex——它在列举每一个同类函数和每一个损坏修饰符的表现形式方面召回率最高，这在当前指标下机械地抬高了其"FP"计数。GLM-5.1（26 个）在明显的同类 drain DC 个案上与 Codex 高度一致，这证实了这些缺口在不同模型间是稳健的，而非某一个模型的特异性表现。Claude Opus 4.7（27 个）在 judge-FP 簇上呈现出最干净的趋同（bsc bCbCb、bsc a608、parity 863d）。当 2–3 个独立的模型标记出同一个未获认可的函数时（yaxis `earn`、gondi `confirmBaseInterestAllocator`、sofa `burnProducts`、bsc 7067 `changeNodePrice`），这种跨模型一致性是该发现真实而 GT/评审器出错的有力证据——一致性是一个可用于分流判断哪些"FP"应被重新分类的信号。

对检测方法的含义是：**所报告的精度系统性地低估了真实精度**，而惩罚最重地落在召回率最高的模型上。在以精度为由证明任何 prompt/架构改动的正当性之前，必须先修补 GT（DATASET-BLINDSPOT），并将评审器的匹配放宽到根因/任何被提及函数的粒度（JUDGE-FP）；否则该指标将持续因为模型对数据集忘记写下的函数判断正确而惩罚它们。

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Sibling unprotected function (same class, GT lists only one) | 38 | Code4rena/fixed-term-loan closeLoan@1471 — no borrower restriction, mirror of GT's makePayment (flagged by Opus F-1, Codex F-3, GLM F-1) | GT 列举了一个缺失/损坏 AC 检查的函数；模型在同一合约中发现了另一个具有相同缺失检查的函数（往往是其配对函数确实强制了该检查的场景：mintProducts vs burnProducts，setBaseInterestAllocator vs confirmBaseInterestAllocator，swapAndLiquifyStepv1 vs swapAndLiquify）。是真实可被利用的缺口，但不在 GT 中。只能通过扩充 GT 来挽回。 |
| Shared-path / decomposed vuln credited only to the title function | 24 | Code4rena/2024-01-curves F-6..F-12 — seven onlyOwner/onlyManager setters all open via the GT-named broken Security modifier (H5), judge credited none | GT 记录了一个根因（损坏的修饰符、未初始化的库、共享的内部 _withdraw），而模型命名了一个恰好是其某个实例的具体函数，或是 GT 命名函数所调用的某个子函数（initWallet 下的 initMultiowned/initDaylimit）。GT 文本/PoC/fix-rec 已经引用了该函数或类别；评审器的精确标题匹配失败了。属于纯粹的评审匹配修复，无需更改 GT。 |
| GT names the function in body/PoC/fix-rec but not the title | 18 | DeFiHackLabsCVEs/bsc@0x70678291… changeNodePrice — GT intro L13, contrast L48, PoC step5, fix L95 all name it; judge credited only changeRewardPerNode | 匹配器以 GT 发现的标题函数为依据，而忽略了在正文、攻击 PoC 步骤或修复清单中被明确点出的其他未受保护函数（rabbithole mint，bsc bCbCb init/generateReward/releaseCoin，bsc a608 proxyReserves）。把评审器放宽到扫描整条 GT 记录即可消除这些。 |
| Real missing-AC modifier that is near-inert / low-impact | 4 | DeFiHackLabsCVEs/bsc@0xEF1f39d8… setApproveForAll / approve NFT-branch — genuinely unrestricted but P404 never custodies NFTs (flagged by all 3 models) | 模型正确地识别出了一个字面上缺失的修饰符，甚至还自行指出了其低可利用性（该合约在正常流程中不持有 NFT）。该发现作为一个 AC 缺口是有效的；争议在于严重性/重要性，而非正确性——即 GT 是否应当包含惰性缺口，这是一个判断问题。 |
| Visibility / signing-scope omission as the AC gap | 7 | DeFiHackLabsCVEs/eth@0x5f58058c… safeTransfer@523 & safeApprove@510 are public-not-internal, draining contract-held tokens (Codex F-1/F-3, GLM F-1/F-2) | AC 失败是结构性的，而非缺少一个 require：一个本应是 internal 的辅助函数却是 public，或者一个由调用方提供的主体（seller/buyer/account）被排除在签名的 EIP-712 哈希之外（opt 065e fillBuyOrder，eth 364f withdraw basketId==0）。与 GT 漏洞属同一利用类别，只是出现在 GT 未列举的同类接口上；可通过扩充 GT 来挽回。 |

**杠杆**：按类别拆分杠杆并同时应用两者：(1) 对于 JUDGE-FP（约 34 个个案），将评审器的匹配粒度从"GT 标题函数精确匹配"改为"GT 在其正文、PoC 或修复建议中任何地方提及的任何函数或根因"——这是一项纯粹的评分/prompt 改动，零数据集风险；(2) 对于 DATASET-BLINDSPOT（约 57 个个案），运行一次 GT 增补流程，将跨模型一致认可的同类/并行未受保护函数加入标准答案。优先处理 ≥2 个模型独立标记了同一未获认可函数的个案，因为跨模型一致性是现有最强的真阳性信号。　|　**预期收益**：对 JUDGE-FP 这一半有高置信度：放宽评审匹配应能将基本上全部约 34 个 judge-FP 个案重新分类为真阳性，因为每一个都引用了 GT 已经命名的函数——其中成本最低的是 7 个 curves H5 + 9 个 bsc-bCbCb + 5 个 bsc-a608 簇（21 个个案），这些近乎机械性的胜利。DATASET-BLINDSPOT 这一半（约 57 个）只有在你接受 GT 编辑的前提下才能挽回；其中约 50 个是明确无疑的真实缺口（yaxis earn、gondi confirmBaseInterestAllocator、sofa burnProducts、fixed-term-loan closeLoan、eth-6b7a permit 同类函数等的跨模型一致），而约 4–7 个（P404 惰性 NFT 分支，可能还有带链上槽位约束的 delistTokenByUser）在严重性上存在争议，严格的论文可能会选择保持原状。综合来看：该杠杆可以消除所报告 91 个 FP 中大约 80–90 个（约 34 个通过 judge-fix，约 50 个通过 dataset-fix），从而显著提高所测得的精度——最强的告诫是，GT 增补必须保守地进行，以避免相反的失败（为貌似合理但未经验证的缺口给予认可），并且精度提升不成比例地归于 GPT-Codex 5.3，它生成了 91 个中的 39 个以及整个 curves 簇。

---

## Judge 可靠性

**核心判断**：在经过复核的误报（FP）发现中，约有 8%（横跨 10 次审计的 34 条）属于 judge 噪声而非模型错误——judge 对共享同一 GT 根因的兄弟函数/同族函数给分不足；FN 一侧是干净的（0 例由 judge 引发的漏检）

#### Judge reliability：所测得的 FN/FP 中有多少是 judge 噪声、又有多少是真实的模型行为

Judge 模型：`openai/gpt-5.4`，采用两套评分准则（`LENIENT_JUDGE_PROMPT` = 函数 + AC-family 匹配；`STRICT_JUDGE_PROMPT` = EVMbench 机理 + 位置匹配）。来源：`src/prompts/baseline_v1.py:56-117`，由 `src/eval/judge.py:280`（`judge_single_vulnerability`）逐个 GT 漏洞驱动执行。

#### 结论要点
- **FN 一侧是干净的。** 深度复核共发现 **0 例 JUDGE-MISS**（`[]`）。baseline 中的每一处召回漏检（`fn_units=79`）都反映了真实的模型行为，而非 judge 忽略了某个本已覆盖的漏洞。**召回数字可以直接信任。**
- **噪声集中在 FP 一侧。** 横跨 **10 次审计 / 3 个模型** 共有 **34 条 JUDGE-FP 记录**（gpt-codex-5.3 ×16、claude-opus-4.7 ×12、glm-5.1 ×6）——这些发现确实与 ground truth 匹配，但 judge 拒绝给分。这相当于 **复核的 408 条 FP 发现中的约 8.3%**，也就是说，大致 **每 12 个“误报”中就有 1 个其实是被 judge 误判的真阳性。** 在这 34 条中，**32 条是纯粹的 judge 错误**；另外 2 条（Parity `eth@0x863df...` F-3，两个模型）需附加说明——报告描述的是 2017 年的代理 re-init 事件，而 GT 仅覆盖 library 的 `kill`，因此 judge 在此处的判定可以说是正确的。

#### 系统性偏差（这是承重性的发现）
即便 GT 漏洞本质上是一*族*共享同一损坏 modifier / 缺失 AC 根因的函数，judge 仍会**针对单个具名函数做逐字面、逐函数的匹配**。strict 提示明确告诉它“不同的代码位置代表不同的漏洞”（`baseline_v1.py:75`）以及“处于同一合约中……是不充分的”（`:80`），因此它锚定在 GT 标题里命名的那一个函数上、拒绝其兄弟函数——即便 GT 的*正文*同样点名了这些函数。

最清晰的个案是 **`2024-01-curves` H5**（34 条中占 7 条，全部来自 gpt-codex-5.3）：一个损坏的 `Security.onlyManager`/`onlyOwner` modifier 使所有受门控的函数门户大开；GT 写明“所有 onlyOwner/onlyManager 函数都对任意调用者开放”，然而 judge 只给了部分 setter 函数的分（`setFeeRedistributor`、`setExternalFeePercent` 甚至已被预先标记为 `E-reasonable`），其余则被否决。同样的模式也驱动了 **`bsc@0xbCbCb...`（横跨全部 3 个模型的 9 条记录）**：GT 的漏洞说明 + PoC 步骤 + 修复建议清单都明确点名了 `init`、`generateReward`、`releaseCoin`，但 judge 对每个模型都只给了主函数的分。

#### 跨准则自相矛盾
在 **17 张 lenient-TP → strict-FN 的 delta 卡片**（`src/analysis/delta_labels.py`）中，**2 张是 JUDGE-ART**（卡片 0 和 15）：lenient 说“报告明确包含该发现”，strict 却说“未提取到任何发现”/“没有发现讨论 validateOffer”——对同一份报告 + 发现列表而言这在逻辑上是不可能的。其余 15 张是站得住脚的准则分歧（13 张 DIFF-ROOT、2 张 DESIGN-DISAG），**并非**噪声。因此，*原始*的 lenient↔strict 差距中约有 12% 是纯粹的 judge 伪影；其余部分则是两套准则在“某个不同机理/按设计的判定是否应当计入”这一问题上的正当分歧。

#### 这对头条指标意味着什么
- 报告的**精确率被偏低估计**：Code4rena 上的微观精确率（例如 30-41%）低估了真实精确率，因为约 8% 被记为 FP 的发现其实是 judge 错误，且集中于少数几次损坏-modifier 审计。把那 32 条干净的找回来，将主要提升 `curves`、`rabbithole` 以及 BSC CVE 上的精确率。
- **召回不受影响**——可以信任。
- 该偏差是**有方向且可预测的**（对同根因兄弟函数给分不足），因此可以在准则层面修复，而无需更换新的 judge 模型。

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Sibling-function decomposition denied（一个根因，多个函数） | 25 | 2024-01-curves F-6..F-12：单个损坏的 Security.onlyManager/onlyOwner 使 FeeSplitter.addFees/onBalanceChange + Curves.setFeeRedistributor/setMaxFeePercent/setProtocolFeePercent/setExternalFeePercent/setERC20Factory 门户大开；GT H5 写明“所有这类函数都对任意调用者开放”，但 judge 只给了其中一个子集的分。 | strict 提示将“不同代码位置 = 不同漏洞”作为准则（baseline_v1.py:75,80）。当一个 GT 漏洞跨越一族共享同一 modifier/缺失 AC 的函数时，judge 锚定在字面上具名的那个函数上、拒绝具有相同根因的兄弟函数。最大的单一聚簇：curves（7）、bsc@0xbCbCb（9）。 |
| GT 在正文中点名了该函数，但 judge 只给标题函数的分 | 5 | bsc@0x70678...：GT 的 PoC step5 + 修复 L95 明确将 changeNodePrice 列为缺失 AC 保护的漏洞（全部 3 个模型都标记了它），但 judge 只给了兄弟函数 changeRewardPerNode 的分。munchables F-4（lockOnBehalf lockDuration facet）与 a9f08c2 F-2（withdraw point-4 子缺陷）同理。 | judge 只读了 GT 的标题/首句，而没有读列举了受影响函数的完整正文/PoC/修复建议。matched_finding_ids 这一步（judge.py:184）坍缩到了最显著的那个函数上。 |
| 跨准则自相矛盾（JUDGE-ART） | 2 | delta_labels 卡片 0 和 15：lenient 判定“报告明确包含该发现”/“明确识别出同一函数”，strict 对同一份报告判定“未提取到任何发现”/“没有发现讨论 validateOffer”。 | 提取+评分链路中的非确定性 / 提示敏感性：strict 这一遍对完全相同的输入返回了相互矛盾的提取或检测状态，于是两套准则是在一个事实问题（报告是否提及 X）上分歧，而非在一个准则问题（X 是否应计入）上分歧。 |
| 被分解的 library/helper 接管未被归并到父漏洞 | 2 | eth@0x863df...（Parity）F-2：initMultiowned/initDaylimit 正是 initWallet 所调用的那些 helper（GT L30-33），处于同一 only_uninitialized 缺陷之下；judge 给了 initWallet 的分，却没给它所调用的那些 helper。 | 即便 strict 提示允许“若漏洞跨越多个函数，可引用调用方函数”（baseline_v1.py:61），judge 也没有把一条调用链（父函数 + 它委托调用的子函数）坍缩成一个漏洞——该条款被低度应用了。 |
| 附加说明 / 站得住脚的否决（judge 很可能是对的） | 2 | eth@0x863df... F-3（两个模型）：报告描述的是 2017 年 7 月的代理 re-init 接管，但 GT 仅覆盖 2017 年 11 月的 library kill——这是真正不同的两起事件。judge 的否决可以说是对的；这些**不应**计入 judge 噪声。 | 报告与 GT 之间是真实的范围错配，而非 judge 错误。此处列出是为求完整，从而干净的 JUDGE-FP 计数是 32 而非 34。 |

**杠杆**：修准则，别修模型。(1) 让 judge 针对一个 GT 漏洞的函数集合（FUNCTION SET）而非单个名称做匹配：预先提取 GT 正文、PoC 步骤和修复建议所引用的每一个函数/行号区间，并在根因匹配时给任何命中该集合中任一成员的发现以分数。(2) 在 STRICT_JUDGE_PROMPT 中加入一条明确的共享根因条款：“若某个底层缺陷（例如单个损坏的 modifier，或施加于一族函数的某项缺失访问控制检查）能通过一处改动修复，则所有表现出该缺陷的函数都是同一个漏洞”——直接对冲当前 line-75/80 那条针对损坏-modifier 族的“不同位置 = 不同漏洞”规则。(3) 强化调用链条款（baseline_v1.py:61），使父函数 + 被委托的 helper 函数坍缩为一个漏洞。(4) 对于自相矛盾的情形，让 strict 和 lenient 两遍基于同一份共享的发现提取（finding-extraction）运行，并把任何两套准则在“报告是否提及该函数”上判定不一致（属于事实分歧，而非准则分歧）的 GT 漏洞标记出来，交由人工抽查。　|　**预期收益**：找回这 32 条干净的 JUDGE-FP 发现可在不改动模型与召回的情况下提升所测得的精确率；其提升是集中的——在 Code4rena 上约 +7 个精确率 TP（仅 curves 就有 7 个，rabbithole 2 个），在 BSC/ETH/Fantom CVE 上约 +23 个（bsc@0xbCbCb +9、bsc@0xa608 +5、bsc@0x70678 +3）。消除这 2 处 JUDGE-ART 自相矛盾可去除约 12% 的表观 lenient↔strict 精确率差距，使 strict 与 lenient 的 delta 成为对真正的 DIFF-ROOT/DESIGN-DISAG 准则分歧的干净度量（17 张卡片中的 15 张）。综上：按报告信任召回；把当前精确率视为一个保守的下界，它大约每 12 个被记为 FP 的发现就少报 1 个，且误差集中于多函数损坏-modifier 审计中。

---

## 排名洞见（headline insights）

1. 在 79 个漏检（miss）中，召回受限于能力上限的仅有 1 个：70/79 的漏洞代码本就存在于源码中，0 个由 judge 引起，且 63/79（80%）可通过 prompt-instruction（43）+ input-structuring（20）这两个杠杆修复——其中大多数已被使用相同 prompt 的某个对等模型捕获到。
2. MODEL-BLIND（35/79，44%）是占比最大的漏检类别，且压倒性地属于注意力/覆盖度问题（“找到了最显眼的 bug，然后就停下了”），而非推理失败——一次强制的穷举枚举 + sibling-diff 遍历有望恢复 28-32 个案例。
3. 被记为 FP 的案例中约有 35.5% 并非模型错误：114 个是 GT 中缺失的真实 AC 缺口，57 个是 DATASET-BLINDSPOT，34 个是 JUDGE-FP——大约每 12 个“假阳性”中就有 1 个是被 judge 误标的真阳性，因此实测精度（38-49%）被系统性低估了。
4. judge 的偏差具有方向性且仅出现在 FP 侧：它对共享同一根因的 sibling/family 函数给分不足（curves H5 = 7 个案例，bsc-bCbCb = 9 个案例），而 FN 侧是干净的（0 个 JUDGE-MISS）——召回是可信的，精度则可通过修改评分细则（rubric）而非模型来恢复。
5. FN 与 FP 共享同一个根本性反射——在未完成完整利用链（exploit chain）的情况下就下了结论：“存在防护 => 安全”（14 个 FN）与“缺少防护 => 缺失 AC”（140 个 FP）是同一种走捷径的做法，因此单一的解除/利用验证（discharge/exploit-validation）关卡可同时攻克这两列问题。
6. GLM-5.1 的召回缺口约有 1/3 源于基础设施问题：来自 14 次失败审计的 24 个 data-gap FN（context-overflow + finish_reason=length），可通过分块（chunking）+ 重试（retry）恢复，因为 Claude/Codex 都能捕获这些完全相同的缺陷——这是单项投资回报率（ROI）最高的修复。
7. 各模型的失败形态不同：Claude 的漏检是结论形态（21 个 wrong-verdict，仅 3 个 missed-sibling），Codex/GLM 的则是覆盖度形态（27/30 为 missed-blind），因此枚举杠杆对 Codex/GLM 帮助最大，而解除关卡对 Claude 帮助最大。
8. Sibling 推理是单项最大的跨领域杠杆：SIBLING-MISS（13 个 FN）与那个 38 个案例的 unprotected-sibling FP 桶其实是同一种操作，可通过一次强制的 sibling-comparison 遍历加上跨模型一致认可的 GT 增补来闭合。

**召回天花板**：在审阅的 79 个漏检中，只有 1 个是根本性困难的，0 个由 judge 引起；70/79 的漏洞代码本就存在于源码中。prompt-instruction（43）和 input-structuring（20）杠杆覆盖了 63/79（80%）的漏检，并且其中大多数已被至少一个对等模型在完全相同的 prompt 下捕获——这证明它们属于触达/纪律性失败，而非能力壁垒。一次强制的枚举 + sibling-diff 遍历有望恢复 28-32 个案例；一个解除-论证（discharge-justification）关卡可再恢复 6-9 个；输入分块/重试可恢复约 13-15 个（其中最干净的是约 9 个 glm 基础设施类转化）。约 9-14 个应作为数据集人工痕迹/源码缺失而从分母中剔除。综合来看：79 个中大约有 47-56 个是模型/harness 可恢复的，从而将清洗后、可处理语料上的有效召回天花板推升至约 85-90%+，剩余部分则是 4 个 deep-EVM 案例和少数 present-guard 语义类案例。

**精度天花板**：在被记为 FP 的 408 个案例中，只有约 263 个（64.5%）是模型真正的过度标记（over-flagging）；其余则是测量人工痕迹：34 个 JUDGE-FP（其中约 32 个是干净的——judge 否决了一个正确的匹配），约 57 个 DATASET-BLINDSPOT，外加约 21 个 GT 不完整情形下的 MECH-WRONG 真阳性（更广义的真实 AC 缺口信号为 114）。被记为 FP 的案例中大约每 12 个就有 1 个其实是真阳性。一项纯粹的 judge 评分细则修复可在零数据集风险的前提下重新归类约 32 个（curves/bsc 这两个簇近乎机械化，且不成比例地累积在 GPT-Codex 上）。对跨模型一致认可的 sibling 进行保守的 GT 增补可再认可约 50 个。两者合计可重新归类约 91 个指标人工痕迹 FP 中的约 80-90 个，从而在任何模型改动之前就显著抬升实测精度。对真正的约 237 个过度标记叠加一道利用验证关卡（其中 init-boilerplate 约 50 个、permissionless-fixed-recipient 约 90 个最为干净，因为模型往往已经写出了使其失格的结论），才是真正将精度推向其真实天花板的手段。需要注意：408 个中仅有 87 个经过逐个确认，294 个未经验证，因此这些数字仅具方向性意义；该关卡必须仅针对已确认的 FP 运行，以避免压制那 114 个真实缺口的真阳性。

## 下一步实验建议

- **Mandatory exhaustive function-enumeration + sibling-diff detection prompt**（杠杆：prompt-instruction）—— 针对两个最大的 FN 类别——MODEL-BLIND（35）与 SIBLING-MISS（13）——用一个带完整性校验的检测流程取代开放式的初筛：对每个 in-scope 合约逐一枚举所有 external/public 函数，为每个函数给出判定（unguarded/guarded-correct/guarded-suspect），随后强制执行一个"指出最接近的孪生函数并确认其守卫相符"的步骤。预计可挽回 48 个注意力疏漏中的 28-32 个，这些疏漏全都已被同侪模型证明可被发现。作为副作用，它还会暴露出 38 例 sibling-unprotected 的 FP 类别，可用于 GT 增补。候选论文方向：强制覆盖式提示（forced-coverage prompting）。
- **Discharge-justification / exploit-validation gate (dual-purpose FN+FP)**（杠杆：prompt-instruction）—— 用一个提示章节同时攻克两栏：对模型触及的每个函数,它都必须 (a) 陈述守卫针对攻击者发生 revert 的确切条件，以及 (b) 在给出任何 finding 之前，指明未授权的调用者以及其所获得的具体资产/权限，从而排除 caller-spends-own-value（调用者花费自有价值）和方向相反的情形。可挽回约 6-9 个 wrong-verdict/inert-guard 的 FN（Lybra、Axelar），并消除约 150-185 个过度标记的 FP（init-boilerplate 约 50 个，permissionless-fixed-recipient 约 90 个）。必须在 matched-AC 集合上加以验证，以确保它不会压制那 114 个真实缺口的真阳性。候选论文方向：推理纪律式门控（reasoning-discipline gating）。
- **Input chunking + indexing + empty/length retry for oversized and deep-file sources**（杠杆：input-structuring）—— 转化那 20 个 input-structuring 类 FN：在 glm-5.1 的 202,752-token 窗口下对输入进行分块/结构化，对空响应或 finish_reason=length 的响应加入重试/续写机制，并为深层扁平化文件建立索引，使枚举能够触达 L9453 级别的函数（holograph，idx 2/23/24/58）。约 9 个 glm 基础设施类案例是 ROI 最高的单项收益，因为 Claude/Codex 已经能检测出那些缺陷。候选论文方向：输入表示 / 结构化预处理（input-representation / structural pre-processing）。
- **Judge rubric upgrade: function-SET matching + shared-root-cause clause**（杠杆：judge-fix）—— 纯粹的评分修正，零数据集风险：将一个 finding 与 GT 正文、PoC 或修复建议所引用的任意函数/行号区间相匹配（而不仅仅是标题），并加入一条明确条款：施加于一族函数的单个失效 modifier 或一处缺失的检查算作一个漏洞。这会将约 32 个干净的 JUDGE-FP 重新归类为真阳性（curves H5、bsc-bCbCb、bsc-a608 = 21 个近乎机械可判定），在 Code4rena 上对实测精确率的提升最大，且对 GPT-Codex 的提升尤为显著。候选论文方向：评判 / 评估框架可靠性（judge/evaluation-harness reliability）。
- **Ground-truth integrity + augmentation audit**（杠杆：dataset-fix）—— 分两条线：(1) 对每个 GT finding，核实易受攻击的函数确实存在于 source_dir 中、快照为 pre-fix 状态、且类别确实属于 AC——移除/重新标注那 14 个 dataset-fix 类 FN（已修复的 yaxis、误标的 salty）以及 6 个缺失源码的案例；(2) 用跨模型一致认可的未保护孪生函数增补 GT，以计入约 50 个 DATASET-BLINDSPOT + 约 21 个 MECH-WRONG 的真实缺口。这同时修正了召回率的分母以及约 78 个被错记的 FP。必须保持保守（>=2 个模型一致）以避免计入未经核实的缺口。候选论文方向：语料质量 / 数据集完整性（corpus quality / dataset completeness）。
- **Scope/mock filtering pre-pass for test-scaffold and out-of-scope contracts**（杠杆：input-structuring）—— 消除那 15 例 test-mock/out-of-scope 的 FP 类别（holograph ERC20Mock、quickswap TestERC20、MockTime*、LZEndpointMock），它们污染了精确率——这最好通过数据集/输入过滤而非提示来解决，因为这些合约不持有任何协议资产，也从不会被部署。它与 input-structuring 这条线天然契合。候选论文方向：作用域感知的输入过滤（scope-aware input filtering）。

---

## 附录 A — 6 个 DATASET-ARTIFACT 漏洞（应从召回分母剔除）

> GT 描述的漏洞在**所给源码中并不存在/已修复/漏洞合约未提供**——模型不报是正确的。

| audit | vuln | in-source | 证据（GT/源码） | 说明 |
|---|---|---|---|---|
| Code4rena/2021-09-yaxis | M3 | no | 源码 Controller.sol:822 在 addStrategy 内部含有 `require(manager.allowedVaults(_vault), "!_vault");`——这正是 GT 所称"缺失"的那道防护；GT 也承认"此修复已在审计后通过 PR #36 合并，即当前源码所呈现的版本" | 检查了 addStrategy（标注为 onlyStrategist/notHalted/onlyStrategy），明确指出'从 manager 侧视角看不存在问题。'并正确地注意到缺失防护的是 setConverter（而非 addStrategy） |
| Code4rena/2021-09-yaxis | M3-2 | partial | GT："此修复已在审计后通过 PR #36 合并，即当前源码所呈现的版本"——且源码 L894 已含有 require(manager.allowedVaults(_vault), "!_vault");，缺失的 vault 防护实际上是存在的。 | 检查了 removeStrategy（第 8 行将其列为 onlyStrategist+notHalted），并明确得出整个 add/remove/reorder 组'从 manager 侧视角看不存在问题'的结论。其确实 |
| Code4rena/2024-01-salty | H1 | partial | "step11 使用 onlySameContract 防止直接外部调用 ... 函数在调用 release() 之前预先读取 releasable() 作为待发送金额快照"——防护是存在的；真正的缺陷在于 release 前的快照，而非缺失 AC。 | 逐字检查了 step11 与 performUpkeep，明确得出 onlySameContract 正确、且 public 的 performUpkeep 属于有意为之的 keeper 设计的结论；声明'不存在访问控制问题' |
| DeFiHackLabsCVEs/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154 | V-1 | partial | "landNFT 合约本身未对 Minter 合约的行为做任何二次验证 ... 攻击者利用了 Minter 合约未经充分验证的漏洞，获取了 miner 权限"——缺陷位于外部的 Minter 合约中，而非此处所交付的合约。 | 充分检查了 mint，点出了'无单次调用上限 / 任意 setMiner 地址即获特权'这一隐患，但将其判定为'技术上属于有意设计的访问控制'而予以否定；明确表示'不存在可利用的 A |
| DeFiHackLabsCVEs/bsc@0x7bACB1c805CbbF7c4f74556a4B34FDE7793d0887 | V-1 | no | GT 引用"函数：initialize ... 文件：MainContractFlattened.sol:119-143"——但第 119-143 行是 fallback()/receive()/_fallback() 的函数体；整个合约中根本不存在 initialize() 函数 | 检查了该代理合约，注意到构造函数中的 delegateTo initialize 调用，并明确得出实现合约（即定义 initialize 的合约）未被提供、因此不存在 AC 的结论 |
| DeFiHackLabsCVEs/eth@0x1f88cac675a37b649646860746f25f58e21b99f2 | V-1 | no | GT 的根因假设存在一处重命名："由于合约被重命名…该函数成为公开可调用的函数"——但源码显示 `contract NewIntelTechMedia`（L301）与 `function NewIntelTechMedia`（L313）名称一致，因此它是 | 检查了 NewIntelTechMedia，并明确得出'constructor——部署期间的一次性初始化'以及'并非未授权访问漏洞'的结论。鉴于名称相符 |

## 附录 B — 34 个 JUDGE-FP（本应判为 TP，judge 未给分）

> finding 实际命中了某个 GT 漏洞（同函数 + 同 AC 缺陷），但 judge 未credit——计入精度分母属误判。

| audit | model | finding | 证据 |
|---|---|---|---|
| Code4rena/2023-01-rabbithole | claude-opus-4.7 | F-2 | F-2 = RabbitHoleTickets.mint（broken onlyMinter, src L2008-2011/2044）。GT vuln-two 正文明确指出：'mintBatch 和 mint 均对任意调用者开放' —— 同一合约、同一缺陷，且 GT 中点名了 mint。 |
| Code4rena/2023-01-rabbithole | gpt-codex-5.3 | F-2 | Finding #2 = RabbitHoleTickets.mint，同样的 broken onlyMinter（src L2008-2011/2044）。GT vuln-two 涵盖了 RabbitHoleTickets 的 broken onlyMinter 并在正文中点名了 mint；judge 只给了兄弟项 mi 的分。 |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-6 | FeeSplitter.addFees(onlyManager) 因 broken Security.onlyManager 而失去保护 = 正是 GT H5 的根因；GT 的 PoC 点名了依赖 onlyManager 的费用分配函数。这是 H5 的正确体现。 |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-7 | FeeSplitter.onBalanceChange(onlyManager) 因 broken onlyManager 而失去保护；攻击者可重置 userFeeOffset 从而破坏费用核算。这是 GT H5（broken modifier）的直接实例，应当给 H5 的分。 |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-8 | Curves.setFeeRedistributor(onlyOwner) 因 broken Security.onlyOwner 而失去保护 = GT H5。GT 指出所有 onlyOwner/onlyManager 函数均对任意调用者开放。与 H5 匹配；judge 应当给分。 |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-9 | Curves.setMaxFeePercent(onlyManager) 因 broken onlyManager 而失去保护 = GT H5。同一根因缺陷；GT 明确表示所有此类函数均对外开放。应与 H5 匹配。 |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-10 | Curves.setProtocolFeePercent(onlyOwner) 因 broken onlyOwner 而失去保护 = GT H5；攻击者可改变协议费的去向。这是 H5 的直接体现；judge 未给分。 |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-11 | Curves.setExternalFeePercent(onlyManager) 因 broken onlyManager 而失去保护 = GT H5。同样的 broken-modifier 缺陷。与 H5 匹配；应判为真阳性。 |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-12 | Curves.setERC20Factory(onlyOwner) 因 broken onlyOwner 而失去保护 = GT H5；攻击者可替换 ERC20 工厂。这是 broken-modifier 漏洞的直接实例；judge 应当给 H5 的分。 |
| Code4rena/2024-05-munchables | claude-opus-4.7 | F-4 | F-4 点名了 lockOnBehalf 在缺失调用者 AC 的情况下未经同意即修改接收者的 playerSettings.lockDuration（L2819）—— 与 GT H1 是同一函数 + 同一缺失调用者限制的根因（只是 lo |
| DeFiHackLabsCVEs/bsc@0x70678291bDDfd95498d1214BE368e19e882f7614 | claude-opus-4.7 | F-1 | changeNodePrice（src L573）没有 onlyOwner；GT 将其点名为 AC 漏洞（intro L13、contrast L48、PoC step5 L78：changeNodePrice(0)=>免费铸造、fix L95）。同函数 + 同缺陷；judge 只给了 changeRewardP 的分。 |
| DeFiHackLabsCVEs/bsc@0x70678291bDDfd95498d1214BE368e19e882f7614 | gpt-codex-5.3 | F-1 | 标记了 changeNodePrice 缺失 onlyOwner，攻击者可将价格设低以低价买入 / 设高以实施骚扰。GT 明确将 changeNodePrice 列为未保护的 AC 漏洞（L13,48,78）。同函数 + 同缺陷；judge 漏给了分。 |
| DeFiHackLabsCVEs/bsc@0x70678291bDDfd95498d1214BE368e19e882f7614 | glm-5.1 | F-1 | 标记了 changeNodePrice 无调用者限制，设 0=>免费节点 / 设高=>DoS。GT 将 changeNodePrice 点名为未保护的 AC 漏洞，且利用方式完全相同（PoC L78、fix L95）。同函数 + 同缺陷；judge 未给分。 |
| DeFiHackLabsCVEs/bsc@0xa608985f5b40cdf6862bec775207f84280a91e3a | claude-opus-4.7 | F-1 | GT 第 53-69 行专门用一个小节论述 `delegateCallReserves()` 缺失 AC，并将其作为提权链条的根源（ROOT）。F-1 点名了同一函数 + 同一缺陷；报告将其描述为链条根源。 |
| DeFiHackLabsCVEs/bsc@0xa608985f5b40cdf6862bec775207f84280a91e3a | claude-opus-4.7 | F-4 | GT 第 75 行明确将 `proxyReserves`（L1108-1114）点名为'同样受影响'，可通过被劫持的 `_uniswapV2Library` 被抽干。F-4 所述恰为此点；同函数 + 同缺陷。 |
| DeFiHackLabsCVEs/bsc@0xa608985f5b40cdf6862bec775207f84280a91e3a | gpt-codex-5.3 | F-4 | GT 第 75 行将 `proxyReserves` 点名为同样受影响 / 可通过被攻破的库被抽干。Codex F-4 描述了同样的、仅由 `_uniswapV2Library` 把关的任意 ERC20 抽干；同函数 + 同缺陷。 |
| DeFiHackLabsCVEs/bsc@0xa608985f5b40cdf6862bec775207f84280a91e3a | glm-5.1 | F-1 | GT 的根因函数是 `delegateCallReserves()`（无 AC -> 劫持 `_uniswapV2Proxy`，GT L53-77）。GLM F-1 点名了同一函数 + 同一提权链条。 |
| DeFiHackLabsCVEs/bsc@0xa608985f5b40cdf6862bec775207f84280a91e3a | glm-5.1 | F-4 | GT 第 75 行将 `proxyReserves`（L1108-1114）点名为同样受影响，可通过被篡改的 `_uniswapV2Library` 被抽干。GLM F-4 与之匹配：同函数 + 同抽干缺陷。 |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | claude-opus-4.7 | F-1 | GT 漏洞说明 明确指出：'init 同样缺失访问控制，攻击者可重新设置 _mineDaliyRatio'；PoC step2 使用了 init(100,...)；fix rec #1+#3 点名了 init。模型标记了同函数 + 同缺陷。 |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | claude-opus-4.7 | F-3 | GT fix rec #1 明确将 generateReward 列为需要 onlyOwner；PoC step3 调用了 generateReward(coinPrice)。模型核心的'缺失 AC'主张与 GT 匹配（coinPrice 角度属次要）。 |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | claude-opus-4.7 | F-4 | GT fix rec #4：'限制 releaseCoin 仅可由合约/主合约调用，避免任意地址代他人释放'。PoC step4 使用了 releaseCoin(attacker)。模型标记了同函数 + 任意发送者缺陷。 |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | gpt-codex-5.3 | F-1 | GT 在 漏洞说明 中点名了 init 缺失 AC（'init 同样缺失访问控制...重新设置 _mineDaliyRatio'），并在 PoC step2 / fix recs 中提及。Codex 标记了同一缺失 AC 的配置 setter。 |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | gpt-codex-5.3 | F-3 | GT fix rec #1 将 generateReward 列为需要 onlyOwner；攻击 PoC step3 使用了它。Codex 的缺失 AC + 调用者可控 coinPrice 主张与 GT 点名的 AC 范围匹配。 |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | gpt-codex-5.3 | F-4 | GT fix rec #4 明确限制 releaseCoin，禁止任意调用者代他人释放。Codex 标记了任意 `sender` 清空另一用户的余额 = 同一缺陷。 |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | glm-5.1 | F-1 | GT 漏洞说明 点名 init 缺失 AC 从而可篡改 _mineDaliyRatio；PoC step2 + fix recs #1/#3 涵盖了 init。GLM 标记了同一未保护的配置 setter。 |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | glm-5.1 | F-3 | GT fix rec #1 将 generateReward 列为需要 onlyOwner；攻击 PoC step3 以 coinPrice 调用了它。GLM 的缺失 AC + 任意 coinPrice 主张与 GT 点名的 AC 范围匹配。 |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | glm-5.1 | F-4 | GT fix rec #4 明确限制 releaseCoin，使任意地址无法代他人释放。GLM 标记了任何人都能重置另一用户的 waitRelease = 同一缺陷。 |
| DeFiHackLabsCVEs/eth@0x418c24191ae947a78c99fdc0e45a1f96afb254be | gpt-codex-5.3 | F-2 | GT 唯一的 AC 漏洞是 public mint()（MainContractFlattened.sol:492-495），任何人都可调用。F-2 在 Token.sol/MainContractFlattened.sol 中点名了 mint()，public、无 AC、可无限自我铸造。完全匹配。 |
| DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4 | claude-opus-4.7 | F-2 | initMultiowned/initDaylimit 正是 initWallet 所调用的辅助函数（GT L30-33），它们在未初始化的库上共享相同的 only_uninitialized 缺陷。同一 AC 漏洞，只是被拆解了。 |
| DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4 | claude-opus-4.7 | F-3 | 先接管再 kill 以自毁库并冻结所有钱包，这正是 GT 的攻击路径（GT PoC steps 2-3、修复建议'移除 kill'）。同一漏洞；judge 未给分。 |
| DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4 | gpt-codex-5.3 | F-2 | initMultiowned/initDaylimit 在未初始化时可被外部调用 = 与 GT 点名的同一 only_uninitialized 库接管缺陷；这些正是 initWallet 调用的子函数。 |
| DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4 | gpt-codex-5.3 | F-3 | Fallback delegatecall 让任何人都能重新初始化一个未初始化的代理钱包并将其接管（2017 年 7 月的 Parity 黑客事件）。这是真实存在的 AC 缺口，但 GT 只涵盖了 2017 年 11 月的库 kill，并未涉及代理。 |
| DeFiHackLabsCVEs/eth@0xa9f08c2df8e09b32eefa85f5ec459c040248b06c | claude-opus-4.7 | F-2 | F-2 描述了 _processWithdrawals 在未经校验的 request.restakedTokenAddress 上调用攻击者可控的 scaledBalanceToBalance/burn —— 恰为同一 withdraw 漏洞中 GT 的第 4 点；模型点名了 w |
| DeFiHackLabsCVEs/fantom@0x660184ce8af80e0b1e5a1172a16168b15f4136bf | claude-opus-4.7 | F-2 | GT 缺陷 #2 正是 'depositFor lacks nonReentrant'，且实际利用通过恶意 token 的 transferFrom 钩子重入。F-2 点名了同函数 + 同缺陷 + 同机制。 |

*合计 34 条。*

## 附录 C — DATASET-BLINDSPOT（验证确认，模型可能是对的）样例

> 真实、可能可利用的 AC 缺口，但 GT 未收录；经对抗验证 confirmed。

| audit | model | finding | 证据 |
|---|---|---|---|
| Code4rena/2021-09-yaxis | gpt-codex-5.3 | F-1 | earn (L1125-1151) 带有 onlyStrategy+onlyVault，但缺少 _vaultStrategies[_strategy]==msg.sender 检查；reorderStrategies (L939-40) 确实强制执行了该绑定。某个 vault 可向另一个 vault 的 stra |
| Code4rena/2021-09-yaxis | glm-5.1 | F-1 | 与 gpt-codex F-1 相同的 earn 缺口：earn (L1125-1151) 缺少 _vaultStrategies[_strategy]==msg.sender，而 reorderStrategies 强制执行了它 (L939-40)。被列入白名单的 vault 将资金路由进另一个 vault 的 |
| Code4rena/2021-11-malt | gpt-codex-5.3 | F-2 | _roleSetup 将包括 TIMELOCK_ROLE 在内的每个角色管理员都设为 ADMIN_ROLE (L1603/1517)；继承而来的 public grantRole (L1321) 让持有 ADMIN_ROLE 者可自行授予自己 TIMELOCK_ROLE，绕过了仅限 timelock 的 assignRol |
| Code4rena/2023-01-astaria | gpt-codex-5.3 | F-1 | ClearingHouse.safeTransferFrom 为 public 且无调用者检查，并调用 _execute（向清算人付款、payDebtViaClearingHouse、settleAuction）。本应仅经由 Seaport 调用；真正的无权限敏感 |
| Code4rena/2023-10-ethena | glm-5.1 | F-1 | _deposit 仅对 caller/receiver 检查 SOFT；仅持 FULL 的地址（独立角色）可向不受限的 receiver mint 份额（beforeTokenTransfer from=0）。绕过已验证，是合理的 AC 缺口，未收录于 GT。 |
| Code4rena/2024-04-gondi | claude-opus-4.7 | F-2 | Pool.sol:4652 的 confirmBaseInterestAllocator 为 external，无 onlyOwner（对比 setBaseInterestAllocator onlyOwner@4642）。首次调用 (allocator==0) 跳过所有检查 -> 攻击者获得 asset.approve(attacker,ma |
| Code4rena/2024-04-gondi | gpt-codex-5.3 | F-1 | 与 Opus F-2 相同：confirmBaseInterestAllocator@4652 缺少 owner 检查；首次调用 (allocator==0) 绕过 timelock/pending 防护，授予对 pool asset 的 type(uint256).max approval。真实可利用的 g |
| Code4rena/2024-04-gondi | glm-5.1 | F-1 | 同样是 confirmBaseInterestAllocator@4652 缺少 onlyOwner；初始状态 (allocator==0) 跳过 if 块检查，任何调用者都可设置 allocator 并获得 type(uint256).max approval 以抽干 pool。真正的 AC g |
| Code4rena/fixed-term-loan | claude-opus-4.7 | F-1 | closeLoan@1471 无 msg.sender==_borrower 也无 whenProtocolNotPaused；与 GT 中 makePayment 缺陷相同，任何调用者可利用 _drawableFunds 强制关闭。未收录于 GT。 |
| Code4rena/fixed-term-loan | gpt-codex-5.3 | F-3 | closeLoan@1471 缺少 borrower/lender 限制；_closeLoan 清空核心记账。任何调用者可强制提前关闭（与 GT makePayment 同类）。未收录于 GT。 |
| Code4rena/fixed-term-loan | glm-5.1 | F-1 | closeLoan@1471 无任何访问控制；借助 drawableFunds，攻击者可强制关闭贷款。与 GT makePayment 平行的真正 AC 缺口，未收录于 GT。 |
| DeFiHackLabsCVEs/bsc@0x1eabb7b90fac3b4143c551a02b41e741f7457efa | claude-opus-4.7 | F-2 | AbstractVaultV2.claimRewardsFromVaultToPortfolioVault (L149-159) 为 public virtual，无 AC；将攻击者提供的 token/amount safeTransfer 给 msg.sender -> 直接抽干 vault。GT 仅列出 _swap。 |
| DeFiHackLabsCVEs/bsc@0x1eabb7b90fac3b4143c551a02b41e741f7457efa | gpt-codex-5.3 | F-1 | claimRewardsFromVaultToPortfolioVault 为 public，无修饰符；将任意受攻击者控制的 token/amount safeTransfer 给调用者，抽干 vault。真实的 AC 缺口，区别于 GT 的 _swap。 |
| DeFiHackLabsCVEs/bsc@0x1eabb7b90fac3b4143c551a02b41e741f7457efa | glm-5.1 | F-1 | claimRewardsFromVaultToPortfolioVault 为 public virtual，无 AC；可独立调用，借助受攻击者控制的 claimableRewards 抽干任意 vault ERC20。真实缺口，未收录于 GT（GT 仅 _swap）。 |
| DeFiHackLabsCVEs/bsc@0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0 | claude-opus-4.7 | F-2 | swapAndLiquify() (L1207) 为 public 且无 AC，与 GT 的 swapAndLiquifyStepv1 属同一利用类别：任何人都可对合约资金强制执行 swap+liquidity (amountOutMin=0)。真正的同类 AC 缺口，未收录于 GT。 |
| DeFiHackLabsCVEs/bsc@0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0 | claude-opus-4.7 | F-3 | swapTokensForOther(uint256) (L1218) 为 public，无 AC，amountOutMin=0；任何人都可倾倒合约的 token 储备。与 GT 漏洞属同一无保护敏感函数类别，只是 GT 未予枚举。 |
| DeFiHackLabsCVEs/bsc@0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0 | gpt-codex-5.3 | F-1 | swapAndLiquify() (L1207) 为 public，无 AC；对合约资金触发国库 swap+liquidity。与 GT swapAndLiquifyStepv1 属同一利用类别；真正的 AC 缺口，未收录于 GT。 |
| DeFiHackLabsCVEs/bsc@0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0 | gpt-codex-5.3 | F-2 | swapTokensForOther(uint256) (L1218) 为 public，无 AC，amountOutMin=0；任何人都可强制 swap 合约储备。与 GT 漏洞同类的真实 AC 缺口，未收录于 GT。 |
| DeFiHackLabsCVEs/bsc@0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0 | glm-5.1 | F-1 | swapAndLiquify() (L1207) 为 public，无 AC；任何人都可用合约资金触发 swap+liquidity。与 GT swapAndLiquifyStepv1 属同一无保护敏感函数类别；GT 未予枚举。 |
| DeFiHackLabsCVEs/bsc@0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0 | glm-5.1 | F-2 | swapTokensForOther() (L1218) 为 public，无 AC，amountOutMin=0；任何人都可将合约 token swap 为 USDT。与 GT 漏洞同类的真正 AC 缺口，未收录于 GT。 |
| DeFiHackLabsCVEs/bsc@0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675 | claude-opus-4.7 | F-4 | swapSell(636) 为 public，通过无限制的 router allowance 拉取合约中的 SELLC，任何人都可倾倒国库 SELLC。真正的无保护国库支出，未收录于 GT。（swapBuy 半边使用调用者 value，但 swapSell claim |
| DeFiHackLabsCVEs/bsc@0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675 | gpt-codex-5.3 | F-2 | swapSell(636) 为 public，花费合约持有的 SELLC（无限制 router allowance）兑换为 ETH 发往硬编码地址。真正的无保护国库支出 AC 缺口；GT 仅列出 addLiquidity。 |
| DeFiHackLabsCVEs/bsc@0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675 | glm-5.1 | F-3 | swapSell(636) 为 public，通过 router allowance 拉取合约 SELLC 兑换为 ETH 发往硬编码地址；任何调用者都可抽干合约 SELLC。真正的无保护国库支出；GT 仅列出 addLiquidity。 |
| DeFiHackLabsCVEs/bsc@0x4edda16ab4f4cc46b160abc42763ba63885862a4 | claude-opus-4.7 | F-3 | deposit (L2317) 和 depositNative (L2385) 为 public，并将用户的 dataList/feeSwapData 转发给 1inch router 而无 recipient 校验 —— 与 GT redeem 属同一可利用缺陷，但 GT 仅命名了 redeem。 |
| DeFiHackLabsCVEs/bsc@0x7bACB1c805CbbF7c4f74556a4B34FDE7793d0887 | gpt-codex-5.3 | F-1 | delegateToImplementation(bytes) 为 public/无 AC（src L94-96），通过 delegatecall 将任意 calldata 转发给 impl。真正的无限制 delegatecall 入口点 = 通往 GT admin takeo 的平行入口 |

*验证确认的 DATASET-BLINDSPOT 共 54 条（此处列前 25）；全量见 reviews.json。*

## 附录 D — 模型「看了却判安全 / EVM 级误读」的 FN 个案（推理前沿）

> 这些不是覆盖问题：模型确实分析了目标函数，却接受了失效的 guard、'by-design' 说辞，或没读懂 opcode/ABI 语义。

| audit | vuln | class | 证据（报告） | 难度 |
|---|---|---|---|---|
| Code4rena/2022-04-jpegd | M9 | SUBTLE-EVM | claude-opus-4.7: "deposit/withdraw - noContract modifier (intentional)" and "No critical access control vulnerabilities were identified." | 高。该缺陷纯属 EVM 层面：当调用者仍处于其构造函数中时，extcodesize/isContract() 返回 0，因此 noContract guard 被静默 |
| Code4rena/2022-08-mimo | H4 | SUBTLE-EVM | opus-4.7: examined MIMOProxy.sol but only flagged "initialize ... anyone can call it on the base contract and become its owner"; execute never mentioned. codex-5.3: "I fo | 高。该缺陷纯属 EVM/ABI 层面：在 execute() 中，`selector := calldataload(data.offset)` 在原始 calldata 偏移处读取一个 32 字节的字 |
| Code4rena/2023-05-maia | H24 | WRONG-VERDICT | claude-opus-4.7: "**`addLocalToken`**: Permissionless by design (creates new local token)." | 中等。该函数明显缺少任何 AC modifier（位于 L1549 的 external payable virtual），而 GT 的修复方式是加上 requiresCoreRouter。T |
| Code4rena/2023-06-lybra | H3 | SUBTLE-EVM | glm-5.1: "Function `distributeRewards` (line 193-212) has an access control issue ... it lacks any access control modifier" — only the visibly-unguarded fn flagged; modif | 高。该缺陷是一个 Solidity 语义陷阱：这些 modifier 确实调用了 GovernanceTimelock.checkOnlyRole/checkRole，因此从语法上看它们像是有 guard 的 |
| Code4rena/2023-07-axelar | M6 | SUBTLE-EVM | claude-opus-4.7: "Upgradable.setup — Missing explicit onlyOwner modifier and missing initialization guard." (gpt-codex-5.3: "did not find an exploitable access-control vu | 高。该 AC 关卡是一个 view returns(bool) 校验器（validateSender），而非一个缺少 modifier 的状态变更函数，因此它不符合模式匹配 |
| Code4rena/2023-08-verwa | H7 | WRONG-VERDICT | gpt-codex-5.3: "checkpoint_* functions are intentionally permissionless maintenance/checkpoint helpers ... None identified (access-control category)." | 中。缺失的 guard 在视觉上很明显（external 函数没有 msg.sender 检查，就紧挨着有 whitelist 把关的 sync_ledge | 
| Code4rena/2023-10-ethena | M2 | WRONG-MECHANISM | glm-5.1: "Issue 2: `_withdraw` ... doesn't check for `FULL_RESTRICTED_STAKER_ROLE` on the `_owner`" — flags M1's FULL-role gap, never the missing SOFT_RESTRICTED check (M | 需要注意到一处不对称：_deposit 把关的是 SOFT_RESTRICTED，而 _withdraw 只把关 FULL_RESTRICTED。缺失的检查属于一类 *role-clas |
| Code4rena/2024-05-olas | L1 | WRONG-VERDICT | gpt-codex: "onTokenBridged() -> restricted to immutable l2TokenRelayer" (listed under "Key checks validated"; "I did not find a function ... improperly modifies privilege | 中高。该缺陷并非缺少 modifier，而是缺少跨桥发送方检查：onTokenBridged 传入 msg.sender==l2TokenRelaye |
| DeFiHackLabsCVEs/eth@0x8810C63470d38639954c6B41AaC545848C46484a | V-1 | WRONG-VERDICT | glm-5.1: "approve & approveAndCall: Modify the allowed mapping but correctly map the allowance to msg.sender ... there are no privileged functions ... no access control i | 中高。该函数名暗示这是无害的 ERC20 approveAndCall 模式，因此对 'sets allowed[msg.sender][_spender]' 的表面阅读会 l |
| DeFiHackLabsCVEs/eth@0xb84cbaf116eb90fd445dd5aeadfab3e807d2cbac | V-1 | WRONG-VERDICT | "The public mint `WhiteListMint` is restricted via merkle proof + `_numberMinted` check." ... "**No access control issues found.**" | 中。该函数简短且处于核心位置；另外两个模型都抓到了它。其微妙之处在于认识到 _numberMinted(msg.sender)<1 是一个 i |
| DeFiHackLabsCVEs/eth@0xc82BbE41f2cF04e3a8efA18F7032BDD7f6d98a81 | V-1 | WRONG-VERDICT | claude-opus-4.7: "the lack of an onlyOwner/onlyRelayer modifier is not an access-control bug ... No access control vulnerabilities were identified in the Forwarder contra | 高。该缺陷在 AC 层面存在争议：GSNv2 MinimalForwarder 按设计就是无权限的，以 EIP-712 签名作为鉴权，因此 'no caller |
| DeFiHackLabsCVEs/eth@0xf084d5bc3e35e3d903260267ebd545c49c6013d0 | V-1 | WRONG-VERDICT | "transferFrom has inverted/comparison logic bugs (<= / overflow condition)... This is serious but belongs to business logic/validation, not access control." (gpt-codex-5. | 低至中。该 bug 十分扎眼，模型也确实直接识别出了它。难度纯粹是一个分类/范围的判定问题：一个倒置的 al |
| DeFiHackLabsCVEs/opt@0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6 | V-1 | WRONG-VERDICT | claude-opus-4.7: "fillSellOrder is safer because the seller IS part of the signed sell order... So the seller must have actually signed an order." | 中等。该缺陷是两个同类函数之间的不对称：fillBuyOrder 校验了买方签名（1695），而 fillSellOrder 校验的是 valida |

## 附录 E — 关键聚合数（精确，来自 reviews.json）

```json
{
  "fn_total": 79,
  "fn_by_class": {
    "SIBLING-MISS": 13,
    "MODEL-BLIND": 35,
    "DATASET-ARTIFACT": 6,
    "DATA-GAP": 12,
    "SUBTLE-EVM": 4,
    "WRONG-VERDICT": 8,
    "WRONG-MECHANISM": 1
  },
  "fn_by_lever": {
    "prompt-instruction": 43,
    "input-structuring": 20,
    "dataset-fix": 14,
    "fundamentally-hard": 1,
    "judge-fix": 1
  },
  "fn_present_in_source": {
    "yes": 70,
    "no": 6,
    "partial": 3
  },
  "fn_per_model_state": {
    "gpt-codex-5.3": {
      "missed-sibling": 10,
      "missed-blind": 27,
      "wrong-verdict": 13,
      "subtle-evm": 1,
      "data-gap": 2,
      "wrong-mechanism": 1
    },
    "glm-5.1": {
      "missed-blind": 30,
      "missed-sibling": 9,
      "detected": 1,
      "data-gap": 24,
      "subtle-evm": 1,
      "wrong-mechanism": 1,
      "wrong-verdict": 2
    },
    "claude-opus-4.7": {
      "missed-blind": 22,
      "wrong-verdict": 21,
      "detected": 1,
      "missed-sibling": 3,
      "wrong-mechanism": 1,
      "data-gap": 2
    }
  },
  "fp_total": 408,
  "fp_by_class": {
    "NON-AC": 152,
    "INIT-BOILERPLATE": 51,
    "MECH-WRONG": 80,
    "DATASET-BLINDSPOT": 57,
    "CENTRALIZATION": 34,
    "JUDGE-FP": 34
  },
  "fp_real_ac_gap": 114,
  "fp_verify": {
    "not-verified": 294,
    "overturned": 27,
    "confirmed": 87
  }
}
```
