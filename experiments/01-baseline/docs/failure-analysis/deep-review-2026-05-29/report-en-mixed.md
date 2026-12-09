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

## Executive Summary

This is an integrated false-negative (FN) and false-positive (FP) review of the baseline access-control (AC) consistency detector: 130 audits (53 Code4rena + 77 DeFiHackLabsCVEs) x 3 models (claude-opus-4.7, gpt-codex-5.3, glm-5.1) x lenient rubric, judged by openai/gpt-5.4. The deep review hand-classified **79 reviewed missed vulnerabilities** and **408 reviewed false-positive findings** into mechanistic taxonomies, each tagged with the single most effective remediation lever.

Five findings dominate:

1. **The recall ceiling is far above the measured ~58-69%.** Of 79 misses, only **1 is fundamentally hard** and **0 are judge-induced**. The largest single class — **MODEL-BLIND (35/79, 44%)** — is overwhelmingly attention/coverage failure ("found the loudest bug, then stopped"), not reasoning incapacity: a sibling model caught most of these from the *same prompt*. **70/79 misses have the vulnerable code present in source**; only 6 are genuinely absent. Prompt-instruction and input-structuring levers address **63/79 (80%)** of misses.

2. **The precision ceiling is also a measurement artifact, not a model wall.** Of 408 charged FPs, **~145 (35.5%) are not model over-flagging at all**: 114 are real AC gaps missing from ground truth (`fp_real_ac_gap`), 57 are DATASET-BLINDSPOT (model arguably correct), and 34 are JUDGE-FP (judge denied credit for a correct match). Roughly **1 in 12 charged FPs is a true positive the judge mislabeled.**

3. **The judge is directionally biased but only on the FP side.** It under-credits *family / sibling* functions sharing one root cause (broken-modifier audits like `2024-01-curves` H5 and `bsc@0xbCbCb...`). The FN side is **clean (0 JUDGE-MISS)** — recall numbers can be trusted as-is; the *measured precision is biased low.*

4. **The same reflex drives both error types.** Models flag "anyone can call X" without tracing where value goes (FP over-eagerness) *and* clear "X has a guard, so X is safe" without checking the guard reverts (FN sibling/inert-guard misses). Both are *exploit-chain-completion* failures — a single discipline gate attacks both columns.

5. **Per-model profiles are distinct and partly infrastructural.** Claude over-reports (297 findings, recall king, precision floor); Codex is balanced (best F1); GLM is conservative *and* crippled by 14 infra failures that count as full FNs. GLM's recall gap is **~1/3 harness, not capability** — chunking + retry alone recovers ~9 misses.

---

## Recall Ceiling Analysis

The baseline's best lenient micro-recall is Claude's 69.18% (110/159). The deep review partitions the 79 reviewed misses by *cause* and *lever* to estimate how high recall can realistically go.

### Partition by root cause (`fn_by_class`, n=79)

| Class | Count | % | Nature |
|---|---:|---:|---|
| MODEL-BLIND | 35 | 44.3% | Coverage/attention: reached scope but never analyzed the function |
| SIBLING-MISS | 13 | 16.5% | Found one twin, never propagated the check to its sibling |
| DATA-GAP | 12 | 15.2% | Code never reached the model (mostly glm infra + absent contracts) |
| WRONG-VERDICT | 8 | 10.1% | Reached function, accepted inert guard / "by-design" framing |
| DATASET-ARTIFACT | 6 | 7.6% | Already-fixed snapshot or mislabeled (not-AC) ground truth |
| SUBTLE-EVM | 4 | 5.1% | Opcode/ABI-level reasoning the model read only at the surface |
| WRONG-MECHANISM | 1 | 1.3% | Right function, wrong mechanism (judge/taxonomy edge) |

### Partition by primary lever (`fn_by_lever`, n=79)

| Lever | Count | % | Addressability |
|---|---:|---:|---|
| prompt-instruction | 43 | 54.4% | High — enumeration + discharge-justification |
| input-structuring | 20 | 25.3% | High — chunking/indexing oversized & deep-file inputs |
| dataset-fix | 14 | 17.7% | Recoverable only by editing/removing GT (denominator change) |
| fundamentally-hard | 1 | 1.3% | Out of reach |
| judge-fix | 1 | 1.3% | Single scoring edge |

### Source presence (`fn_present_in_source`)

- **yes: 70** — the vulnerable code was in front of the model. These are the addressable core.
- **partial: 3** — partially present (e.g. one twin shipped, sibling not).
- **no: 6** — genuinely absent (cross-contract / unshipped / 0-byte). Detection impossible as packaged.

### Achievable recall lift, per lever

The 79 reviewed misses are a hand-audited sub-sample of the full FN pool; the *proportions* below are the load-bearing estimate, and they are conservative because at least one peer model already caught most addressable cases from the identical prompt.

| Lever / track | Misses targeted | Realistic recovery | Why credible |
|---|---:|---:|---|
| **Enumeration + sibling-diff pass** (prompt) | ~48 (full SIBLING-MISS 13 + stop-after-first 15 + reachable MODEL-BLIND tail) | **28-32** | Proven-discoverable: sibling model caught the same flaw from the same prompt |
| **Discharge-justification gate** (prompt) | 13 engagement misses (WRONG-VERDICT 8 + reasoning tail) | **6-9** | Model already named the function; bottleneck is verdict logic, not coverage |
| **Input chunking/indexing** (input-structuring) | 20 (deep-file ~7 + glm-overflow 4 + truncation 5 + others) | **~13-15** | Opus/Codex caught these with larger windows; trivial flaws, pure reach problem |
| **Dataset audit** (dataset-fix) | 14 | **~9 removed/re-labeled + up to 5 convertible** if missing source is added | These are denominator corrections, not detections |
| **Judge edge** (judge-fix) | 1 | 1 | Single scoring case (idx 65) |
| **Fundamentally hard** | 1 | 0 | Genuinely irreducible |

**Bottom line on recall:** of the 79, **roughly 47-56 are recoverable by model/harness changes** (prompt + input-structuring), **~9-14 should leave the denominator** as dataset artifacts/absent-source, and **only ~1 is a true capability wall.** Note that the enumeration and chunking buckets overlap (the ~7 deep-file MODEL-BLIND cases need *both* — an enumerated list that is itself truncated will not reach L9453 of a 224k-token flattened file). The single highest-ROI move is the glm infra fix (~9 clean conversions: 4 context-overflow + 5 empty/length), because both other models already detect those exact flaws. After dataset correction, the *effective* recall ceiling on the model-addressable corpus is plausibly **85-90%+**, with the residual being the 4 deep-EVM cases (SUBTLE-EVM) and a handful of guard-semantics cases that survive enumeration because the guard is present and the flaw is reasoning-level.

---

## Precision Ceiling Analysis

The baseline's best lenient micro-precision is GLM's 49.21% (94/191); Claude sits at 38.38% (114/297). The deep review re-partitions all **408 charged FP findings** by whether they are genuine model over-flagging, ground-truth incompleteness, or judge error.

### Partition by class (`fp_by_class`, n=408)

| Class | Count | % | Is it really a model error? |
|---|---:|---:|---|
| NON-AC | 152 | 37.3% | Mostly yes — real bug or open-by-design, mis-filed as AC |
| MECH-WRONG | 80 | 19.6% | Mixed — ~59 prompt-fixable over-flags, **~21 are true positives** (GT incomplete) |
| DATASET-BLINDSPOT | 57 | 14.0% | **No** — model arguably correct, sibling absent from GT |
| INIT-BOILERPLATE | 51 | 12.5% | Yes — initializer first-caller-takeover heuristic |
| CENTRALIZATION | 34 | 8.3% | Partly — function HAS a guard; breadth-of-privilege observation |
| JUDGE-FP | 34 | 8.3% | **No** — correct match the judge denied credit |

### Three-way reclassification of the 408

- **Genuine model over-flagging: ~263 (64.5%).** NON-AC (152) + INIT-BOILERPLATE (51) + CENTRALIZATION (34) + the ~59 prompt-recoverable MECH-WRONG sub-patterns (wrong-direction 24 + permissionless-no-gain 18 + misattributed-class 13, partially overlapping the 80). These are the legitimate precision problem and the proper target of an exploit-validation gate.
- **Model arguably correct (GT incomplete): ~57 DATASET-BLINDSPOT + ~21 MECH-WRONG dataset-fix = ~78,** plus the broader `fp_real_ac_gap`=**114** signal (cross-model-agreed unprotected siblings). These are not noise; they expose GT coverage holes.
- **Judge error: 34 JUDGE-FP** (~32 clean, 2 caveated Parity cases). ~8.3% of all charged FPs.

### Verification status (`fp_verify`)

Of the 408, **87 were confirmed** real FPs, **27 were overturned** (model was right / judge wrong), and **294 were not individually re-verified** — so the precision-loss accounting above carries sampling uncertainty on the unverified majority and should be read as directional.

### Corrected-precision arithmetic

Take Claude's lenient cell (114 TP / 297 reported → 38.38%) as the worked example. The 408-finding review spans all three models, so we apply the *proportions*:

- **Judge-fix alone** (reclassify ~32 clean JUDGE-FP as TP, zero dataset risk): removes ~8% of charged FPs across the board. On the pooled Code4rena cells (measured 30-41% precision) this is the cheapest, highest-confidence lift — the 7-case curves H5 + 9-case bsc-bCbCb + 5-case bsc-a608 clusters (21 findings) are near-mechanical wins. Precision gain accrues disproportionately to **GPT-Codex 5.3**, which generated 39 of the 91 reclassifiable FPs and *all* of the curves cluster.
- **+ Dataset augmentation** (credit ~50 unambiguous DATASET-BLINDSPOT + ~21 MECH-WRONG real gaps where >=2 models agree): converts a further large block of charged FPs to TPs.
- **+ Exploit-validation gate** (prompt): eliminates ~150-185 of the ~237 genuine over-flags (INIT-BOILERPLATE ~50 and permissionless-fixed-recipient ~90 are the cleanest, since the model frequently already writes the disqualifying conclusion — "funds are not stolen" — in its own report).

**Bottom line on precision:** combining judge-fix (~34) and conservative dataset augmentation (~50) could reclassify **roughly 80-90 of the 91 metric-artifact FPs**, lifting measured precision materially *before any model change*. Layering the exploit-validation gate on the genuine ~237 over-flags is what moves precision toward a true ceiling. The corrected precision picture is that the models are **substantially more precise than the headline 38-49% suggests** — the dominant gap is a decision-gate reflex (flag-without-tracing) plus a GT/judge measurement penalty, not pervasive hallucination.

---

## Per-Model Differences

| Model | Findings/audit | Recall | Precision | Signature failure profile |
|---|---:|---:|---:|---|
| claude-opus-4.7 | 2.29 (297 total) | 69.18% | 38.38% | Recall king, precision floor; over-reports |
| gpt-codex-5.3 | 1.85 (241 total) | 66.04% | 46.89% | Balanced, best F1 (0.55) |
| glm-5.1 | 1.47 (191 total) | 57.86% | 49.21% | Conservative + infra-crippled |

### FN state by model (`fn_per_model_state`)

- **gpt-codex-5.3** — dominated by **missed-blind (27)** and **missed-sibling (10)**, plus the **highest wrong-verdict (13)**: Codex reaches functions but discharges them with flawed reasoning more than its blind misses suggest. Init/out-of-scope-heavy on the FP side. Only 2 data-gap (window is large).
- **glm-5.1** — **missed-blind (30)** and **missed-sibling (9)**, but the defining feature is **data-gap (24)**: this is the infrastructure tax (3 context-overflow + 11 finish_reason=length across the 14 failed audits, which count as full FNs). GLM's lower recall is **~1/3 harness, not capability** — its precision is the *best* of the three (49.21%) precisely because it reports the least and most reliably.
- **claude-opus-4.7** — **missed-blind (22)** but a strikingly high **wrong-verdict (21)**, near-tied with its blind misses, and the **lowest missed-sibling (3)**. Claude's recall lead comes from broad coverage; its precision floor comes from the same breadth (the mock-tail and self-contradiction FP sub-patterns are Claude-heavy). It explores widely but rationalizes away true positives at verdict time as often as it fails to reach them.

**Cross-model implication for the levers:** the enumeration pass benefits Codex/GLM most (their misses are coverage-shaped); the discharge-justification gate benefits Claude and Codex most (their misses are verdict-shaped, 21 and 13 wrong-verdict); the input-structuring fix is almost entirely a **GLM rescue** (24 data-gap, the cleanest single-model ROI). On the FP side the exploit-validation gate benefits Claude most (mock tail, self-contradiction) and Codex (init-boilerplate).

---

## FN Failure-Mode Taxonomy (with counts)

| Sub-pattern | Theme | Count | Lever |
|---|---|---:|---|
| Stop-after-first-finding (premature triage halt) | attention | 15 | prompt: enumeration |
| Sibling asymmetry blindness (guarded twin, unguarded twin) | attention | 13 | prompt: sibling-diff |
| "Guard exists => safe" pattern-match defeats logic flaw | attention | 10 | prompt: discharge |
| Out-of-reach deep/flattened/inherited function | attention | 7 | input-structuring |
| Salience hijack by a flashier nearby flaw | attention | 5 | prompt: enumeration |
| Present-but-inert guard accepted as protection | engagement | 4 | prompt: discharge |
| "Permissionless-by-design" rationalized inconsistently | engagement | 4 | prompt: discharge |
| Sibling-function / role-class asymmetry overlooked | engagement | 3 | prompt: discharge |
| Deep EVM/ABI semantics not reasoned through | engagement | 4 | prompt: opcode priming (hard) |
| Vulnerable contract absent / out-of-scope | non-model | 5 | dataset-fix |
| glm-5.1 context-window overflow | non-model | 4 | input-structuring |
| glm-5.1 empty / length-truncated output | non-model | 5 | input-structuring (retry) |
| GT labels an already-fixed flaw | non-model | 2 | dataset-fix |
| Mislabeled / wrong-class GT (not actually missing-AC) | non-model | 3 | dataset-fix |

*(Sub-pattern counts are per-theme tallies and overlap the by-class partition; e.g. the four "deep EVM" cases map to the 4 SUBTLE-EVM class entries.)*

## FP Failure-Mode Taxonomy (with counts)

| Sub-pattern | Theme | Count | Lever | Really a model error? |
|---|---|---:|---|---|
| Permissionless-by-design, fixed recipient (griefing/MEV) | over-eager | 90 | prompt: AC gate | Yes |
| Wrong-discipline (accounting / input / signature / KYC) | over-eager | 47 | prompt: AC gate | Yes (reclassify) |
| Sibling unprotected function (GT lists only one) | precision-ceiling | 38 | dataset-fix | No — model correct |
| Centralization / designed-privileged-actor reframed | over-eager | 35 | prompt + policy | Partly |
| Shared-path / decomposed vuln credited only to title fn | precision-ceiling | 24 | judge-fix | No — judge error |
| Wrong-direction / guard-already-present (over-restriction) | misread-mechanism | 24 | prompt: AC gate | Yes |
| Genuine gap mislabeled MECH-WRONG (GT incomplete) | misread-mechanism | 21 | dataset-fix | No — model correct |
| GT names fn in body/PoC/fix-rec but not title | precision-ceiling | 18 | judge-fix | No — judge error |
| Permissionless, no attacker gain (caller spends own value) | misread-mechanism | 18 | prompt: AC gate | Yes |
| Unprotected-initializer first-caller-takeover heuristic | over-eager | 50 | prompt: AC gate | Yes |
| Test mocks / out-of-scope flagged as production AC | over-eager | 15 | dataset/scope filter | Yes (scoping) |
| Misattributed flaw class (real bug, not AC) | misread-mechanism | 13 | prompt: AC gate (reclassify) | Yes |
| False / unrealizable premise (immutable target, dead code) | misread-mechanism | 10 | prompt: AC gate | Yes |
| Visibility / signing-scope omission as the AC gap | precision-ceiling | 7 | dataset-fix | No — model correct |
| Near-inert / low-impact real missing modifier | precision-ceiling | 4 | dataset-fix (severity) | Borderline |

*(Sub-pattern tallies are per-theme and overlap the 6-class partition; e.g. the 80 MECH-WRONG split across wrong-direction 24 + permissionless 18 + misattributed 13 + false-premise 10 + dataset-fix 21 minus reclassified overlap.)*

---

## Cross-Cutting Insights: FN and FP Are the Same Reflex

The two error columns are not independent — they are two faces of one missing capability, **completing the exploit chain before committing to a verdict.**

1. **The "guard token" shortcut cuts both ways.** On the FN side, "a modifier is present => safe" produces 10 attention misses + 4 inert-guard engagement misses (Lybra discards the bool return; Axelar's `return` skips `_;`). On the FP side, the *absence* of a guard token => "missing AC" produces the 90-case permissionless-fixed-recipient and 50-case init-boilerplate buckets. The model treats the *syntactic presence/absence of a check* as the verdict, never asking whether the check reverts for an attacker or whether the open surface causes harm. **One discipline gate** — "state the exact condition under which this reverts for an attacker; name the unauthorized caller and what they gain" — attacks both columns simultaneously.

2. **Sibling reasoning is the single largest shared lever.** SIBLING-MISS (13 FN) and the 38-case sibling-unprotected FP bucket are the *same* operation viewed from opposite sides: the model fails to propagate a check across near-identical twins (missing the unguarded sibling => FN) *and* the GT fails to enumerate the same twins (so the model's correct sibling finding is charged as FP). A forced sibling-comparison pass plus GT augmentation closes both — and cross-model agreement on the *same* un-credited function is the strongest available true-positive signal for the GT-augmentation track.

3. **The same models that over-flag also under-examine.** Claude reports the most (297, 38% precision) *and* has the highest wrong-verdict FN rate (21) — breadth without depth: it surfaces many candidates but neither vets them (FP) nor commits to true positives at verdict time (FN). Codex's init/out-of-scope FP skew co-occurs with its 27 blind + 13 wrong-verdict FN profile. The exploit-validation gate that cuts FPs is the *same* discharge-justification step that recovers wrong-verdict FNs.

4. **Measurement noise is asymmetric and fixable in the rubric.** The judge inflates FPs (34 under-credited sibling/family matches) but does *not* inflate FNs (0 JUDGE-MISS). So recall is trustworthy while precision is biased low — and the fix is a rubric change (match against a GT vuln's *function set*, add a shared-root-cause clause), not a new judge model. This means precision-focused experiments must run the gate *only against confirmed FPs*, never as a blanket recall filter, or they risk suppressing the 114 real-AC-gap true positives.

5. **The corpus is a confound, not just a backdrop.** 6 FN are absent-source, 14 are dataset-fix, 78+ FP are GT-incompleteness. Roughly **a fifth of both error columns is corpus quality.** Any future recall/precision claim must first state which denominator it uses (raw vs. dataset-cleaned), or the model-improvement signal will be swamped by harness noise — most visibly GLM's 24 data-gap FNs.

---

## 主题深度综合（per-theme）

> crosscut 叙述给出整合结论；下列 6 个主题综合给出各失败族的机理细节、子模式与代表性个案。

### FN: attention & sibling misses

**核心判断**：Models reliably find the loudest access-control bug in a contract and then stop — leaving unguarded siblings, deep-file functions, and "guard-exists-but-wrong" flaws unexamined — so almost every miss here is a coverage/attention failure rather than a reasoning-capability failure.

#### Shared root cause: triage stops too early
The dominant mechanism across all 48 cases is **incomplete enumeration after a salient first hit**, not inability to reason about the flaw. In ~40 of 48 cases at least one *other* model caught the same vuln from the identical prompt (e.g. idx 0 `unlockUnits`, idx 3 Connext `router` balance, idx 43 Ethena `_withdraw`), so the missed flaw is demonstrably discoverable. The failing model instead surfaces the most exploit-obvious finding — an `initialize()` front-run (idx 16/17/18/36/37/38), a delegatecall fallback (idx 64), a mint/burn takeover (idx 55), a Gnosis-deviation (idx 69) — declares a wrap-up ("No other access control issues were found", "all administrative functions have proper role-based access control"), and never re-sweeps the rest of the file. The evidence is consistently a *report-level absence*: the target function has zero mentions (`bondToAccount` idx 7, `deployFor` idx 21, `transferWithdrawReserve` idx 24, `removeLiquidity` idx 1, `listAnchor` idx 2).

#### Two flavors of the same gap
The cases split into **SIBLING-MISS** (~13: idx 0,14,26,41,42,50,51,54,56,59,64,65,73) and **MODEL-BLIND** (~35). Sibling-misses are the most tractable: two near-identical functions where one guard differs by a single token — `lockUnits` flagged but `unlockUnits` not (idx 0), `closeLoan` found but byte-parallel `makePayment` not (idx 56), `transfer` checked but `transferFrom` not (idx 18), `revertNotOperator` vs `revertNotApprovedOrOperator` (idx 41). Strikingly, in idx 41 opus *derived the exact mechanism* but pinned it on the wrong sibling (flashloan instead of approve) — the reasoning was present, only the function-mapping failed. The model-blind cases overlap heavily with two harder sub-classes: functions that were **never reached** because they sit thousands of lines deep in flattened files (idx 2 `listAnchor` ~L2695, idx 23 `unbondUtilityToken` ~L9453, idx 24 9500-line PublicVault, idx 58 inherited OZ `onERC1155Received`), and flaws where a **guard exists so pattern-matching says "safe"** (idx 25/35/46/52/53/57).

#### Model-to-model signal
The records show the failing model varies by case and the levers cluster accordingly: where one model swept the whole file (gpt-codex on idx 2 `listAnchor`, idx 7 `bondToAccount`) the others stopped at the first contract, and vice-versa (codex tunneled on idx 3 `prepare`, idx 22 mint-by-design, while opus/glm swept on). This implies the misses are **stochastic coverage gaps**, not a fixed capability ceiling — which is exactly the profile that responds to method changes rather than model upgrades. The hardest residue (idx 25 inverted/over-restriction, idx 35 modifier-control-flow `return` skipping `_;`, idx 57 deploy-race, idx 53 too-centralized `onlyOwner`) are genuine reasoning/spec-framing cases that no model caught and that an enumeration fix alone will not recover.

#### Implication for the detection method
Because discoverability is proven by sibling models, the highest-value change is **forcing exhaustive, completion-checked enumeration of every external/public function (and every guarded function's guard-correctness), with explicit sibling-comparison**, rather than improving raw reasoning. A secondary, structural fix — splitting/indexing giant flattened files so deep functions are actually reached — addresses the reach-bound subset.

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Stop-after-first-finding (premature triage halt) | 15 | Code4rena/2021-07-connext H1 — codex reports only `prepare` ("I found one access-control issue") and never audits the unauthenticated `router` liquidity path that opus & glm both caught | Model surfaces the single most exploit-obvious AC bug, emits a closing summary, and abandons enumeration of remaining external/public functions; the missed function has 0 report mentions despite being a plain missing-modifier. |
| Sibling asymmetry blindness (guarded twin, unguarded twin) | 13 | Code4rena/fixed-term-loan H1 — `closeLoan` found but byte-for-byte-parallel `makePayment` never named (glm); idx 0 `lockUnits` flagged, adjacent `unlockUnits` missed | Two near-identical functions differ by one guard token (present/absent, or revertNotOperator vs revertNotApprovedOrOperator, or transfer vs transferFrom); after flagging one, the model fails to propagate the check to its sibling. In idx 41 the mechanism was correctly derived but attributed to the wrong sibling. |
| 'Guard exists ⇒ safe' pattern-match defeats logic-level AC flaws | 10 | Code4rena/2023-07-axelar M7 — opus writes "`rotateSigners` is properly protected by `onlySigners` ✓", missing that the modifier's early `return` skips `_;` so onlySigners data-functions silently return zero; also idx 36/37 onlyHub-but-wrong-identity, idx 25 over-restrictive onlyRole, idx 52 recipient-vs-caller mismatch | The function carries a modifier, so a per-function modifier sweep marks it safe; the flaw is in guard semantics (wrong identity, control-flow, over-restriction, recipient mismatch), which requires reasoning the model skips once it sees a guard present. |
| Out-of-reach: function never read in deep/flattened/inherited code | 7 | Code4rena/2022-10-holograph H3 — `unbondUtilityToken`/`isOwner` live ~L9453 in a ~224k-token concatenated file; opus/codex never read it, glm couldn't load the prompt. Also idx 2 `listAnchor` ~L2695, idx 58 inherited OZ `onERC1155Received` | The vulnerable function physically sits far down a giant flattened multi-contract file or inside inherited boilerplate that author-logic scans skip; the model truncates coverage before reaching it, so it is never analyzed at all. |
| Salience hijack by a flashier nearby flaw | 5 | DeFiHackLabs bsc@0x8317... V-1 — opus fixates on the "arbitrary delegatecall fallback" and never reaches the missing factories[] whitelist in swapExactTokensForTokens; idx 69 Gnosis addTransaction pulls attention from bridge `withdraw` | A more spectacular/textbook bug (delegatecall, init-takeover, Gnosis deviation) anchors the model's attention budget, so the subtler real GT on a different function or path in the same scope is crowded out. |

**杠杆**：Replace open-ended triage with a mandatory, completion-checked enumeration pass: extract the full list of external/public functions per in-scope contract up front, require an explicit per-function verdict (unguarded / guarded-correct / guarded-suspect), and add a forced sibling-comparison step ("for each function with a guard, name its nearest twin and confirm the guard matches"). This directly attacks the stop-after-first-finding and sibling-asymmetry sub-patterns, which are the two largest.　|　**预期收益**：Plausibly recovers ~28-32 of 48 cases: the full SIBLING-MISS set (~13) plus the stop-after-first-finding coverage misses (~15) are all proven-discoverable (a sibling model caught them from the same prompt), so a forced exhaustive + sibling-diff pass should surface most. Caveats: (1) the ~7 reach-bound deep-file cases (idx 2,23,24,58, holograph) also need a structural input-chunking/indexing fix or the enumerated list itself will be truncated — enumeration alone may not reach them; (2) the ~5-7 'guard-exists-but-wrong-semantics' and genuinely-hard cases (idx 25 inverted AC, idx 35 modifier control-flow, idx 53 too-centralized onlyOwner, idx 57 deploy-race, idx 65 which is actually a judge-scoring inconsistency not a detection miss) will largely survive an enumeration fix since the guard is present and the flaw is reasoning/framing-level; (3) forcing exhaustive enumeration risks raising false-positive rate, so the guard-correctness verdicts must stay calibrated.

### FN: engagement failures (wrong verdict / mechanism / subtle EVM)

**核心判断**：Across all 13 misses the model reached the vulnerable function but discharged it with flawed reasoning — accepting a present-but-non-protective guard or a "by-design permissionless" framing as proof of safety, or stopping at the surface semantics of an EVM/ABI/cross-function subtlety — so these are reasoning-discharge failures, not coverage failures.

**Shared root cause: the model gets to the right code and then closes the question with the wrong rule.** Unlike pure "never-read-it" misses, every case here shows the engaged model *naming or examining the vulnerable function* and then affirmatively clearing it. The recurring defect is treating a syntactic/surface signal as dispositive of authorization. Two surface signals dominate: (a) *a guard is present, therefore safe* — even when the guard is semantically inert; and (b) *no caller check is present, therefore intentional/permissionless* — the inverse rationalization. In Lybra H3 (idx 31) the modifiers literally call `GovernanceTimelock.checkRole(...)` but discard the `bool` return, so an external view returning `false` never reverts and `_;` always runs; GLM read right past the modifier and instead flagged the *visibly*-unguarded `distributeRewards`. In Olas L1 (idx 49) `onTokenBridged` *has* a `msg.sender == l2TokenRelayer` gate, so Codex filed it under "Key checks validated" and never asked whether the L1 sender (`IBridge.messageSender()`) was validated. The same "a check exists" heuristic clears AditusToken (idx 71, the `_spender.call(...)` runs as `msg.sender == address(this)`) and the GSNv2 forwarder (idx 75).

**The "permissionless-by-design" heuristic is applied inconsistently, which is itself the tell.** Maia H24 (idx 28) is the cleanest evidence: Opus called `addLocalToken` "permissionless by design" while flagging the *near-identical* `addGlobalToken` in the same breath — the flaw was not invisibility but an inconsistently-applied intent assumption. verwa H7 (idx 39) shows the same: Codex waved off `checkpoint_*` as "intentionally permissionless maintenance helpers" without reasoning about the forward-fill-to-zero exploit, while Opus rejected the framing and caught it. So the failure is not random — it is the model resolving genuine altitude ambiguity ("is missing AC a bug or a design choice?") by *assumption* rather than by tracing the downstream harm.

**A second cluster is asymmetry/sibling-function blindness.** Ethena M2 (idx 44), Optimism fill-order (idx 78), and arguably Maia (idx 28) all require noticing that two near-twin functions guard *different* things: `_deposit` checks `SOFT_RESTRICTED` but `_withdraw` only `FULL_RESTRICTED` (M2); `fillBuyOrder` validates the buyer sig but `fillSellOrder` validates only the seller's. Here models reach the function but fixate on the more eye-catching sibling gap (M1 in Ethena) and miss the role-class omission — or, like Opus on idx 78, reason about the *correct* asymmetry but invert which side is protected. This is a working-memory/contrast failure, not a knowledge gap.

**The remaining cluster is genuine EVM/ABI depth (idx 15, 20, 34, 75).** jpegd M9 (`extcodesize`/`isContract()` == 0 mid-constructor), mimo H4 (`calldataload(data.offset)` reads a 32-byte word that need not equal the 4-byte selector `delegatecall` dispatches), axelar M6 (`_lowerCase` upper bound `0x46`/'F' vs 'Z', only biting non-EVM addresses), and the GSNv2 multicall calldata-truncation of the appended `req.from`. These are the only cases where "harder to see" is the honest diagnosis — and notably they are model-separable (gpt-codex-5.3 caught jpegd; Opus caught Lybra), so they are detectable, not impossible. **Implication for the method:** ~9 of 13 are reasoning-discipline failures the model could fix with no new code-reading — the detector needs a forcing function that converts "this guard/framing looks safe" into "prove the guard reverts for the attacker AND trace the downstream harm," plus an explicit sibling/asymmetry pass. The 4 deep-EVM cases need targeted opcode-semantics priming rather than discipline.

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Present-but-inert guard accepted as protection | 4 | Code4rena/2023-06-lybra H3 — modifiers call GovernanceTimelock.checkRole but discard the bool return; an external view returning false never reverts so _; always runs (also Olas onTokenBridged idx49, AditusToken approveAndCall idx71, AditusToken/forwarder family) | Model sees an authorization check syntactically present (a modifier, a require, a msg.sender comparison) and treats existence as sufficiency, never verifying the check actually reverts for an attacker. Misses discarded return values, gates on the wrong identity, or checks that validate a relayer but not the real origin. |
| "Permissionless-by-design" framing rationalized (inconsistently) | 4 | Code4rena/2023-05-maia H24 — addLocalToken cleared as 'permissionless by design' while the near-identical addGlobalToken was flagged in the same answer (also verwa checkpoint_* idx39, GSNv2 forwarder idx75, Maia) | Facing the genuine altitude ambiguity 'is a missing caller check a bug or intentional?', the model resolves it by assuming intent rather than tracing downstream harm. The tell is inconsistency: it applies 'intentional' to one function and 'bug' to a sibling, or accepts a dev comment / meta-tx pattern at face value. |
| Sibling-function / role-class asymmetry overlooked | 3 | Code4rena/2023-10-ethena M2 — _deposit guards SOFT_RESTRICTED but _withdraw guards only FULL_RESTRICTED; model fixates on the flashier FULL/_owner gap (M1) and misses the SOFT omission (also Optimism fillSellOrder vs fillBuyOrder idx78) | The vuln lives in the delta between two near-twin functions or two role classes. Models reach the function but anchor on the more salient defect, or correctly identify the asymmetry yet invert which side is protected — a contrast/working-memory failure rather than missing code. |
| Deep EVM/ABI semantics not reasoned through | 4 | Code4rena/2022-08-mimo H4 — calldataload(data.offset) reads a 32-byte word that need not equal the 4-byte selector delegatecall dispatches, letting an attacker pass the permission check while dispatching an unauthorized selector (also jpegd extcodesize-in-constructor idx15, axelar _lowerCase 'F'-vs-'Z' idx34, GSNv2 calldata truncation idx75) | The bug requires opcode/ABI-level reasoning (constructor extcodesize==0, dynamic-bytes offset vs selector, ASCII bound for cross-chain charsets, appended-calldata truncation). Models read the surface semantics of the assembly/helper and accept it; genuinely the highest-difficulty subset, but model-separable so detectable. |

**杠杆**：A mandatory "discharge-justification" step in the prompt: for every function the model touches, it must NOT clear it on the presence of a guard or an intent assumption alone — it must (1) state the exact condition under which the guard reverts for an attacker (forcing it to notice discarded return values, wrong-identity gates, relayer-not-origin checks), and (2) before labeling anything "permissionless/by-design," trace one concrete downstream harm and compare against every sibling function of the same family for asymmetric guards. This is a prompt-instruction lever (10/13 cases tagged prompt-instruction) targeting the reasoning-discharge defect directly.　|　**预期收益**：Plausibly recovers the ~9 reasoning-discipline cases (4 inert-guard + 4 permissionless-rationalization + at least the role-asymmetry ones where the model already reached the function: idx 28, 31, 39, 44, 49, 71, 74, 78, plus idx 75's on-contract lever). Each of these has the model already naming the function, so the bottleneck is verdict logic, not coverage — and at least one peer model caught most of them (Opus got Lybra/verwa; Codex got Optimism idx78), proving they are within reach. Caveats: (a) the 4 deep-EVM cases (idx 15, 20, 34, and the EVM portion of 75) will likely NOT be recovered by a discipline prompt — they need opcode-specific priming and partly out-of-scope target contracts (75); (b) forcing a revert-proof + downstream-harm trace on every function risks inflating false positives and token cost, and may re-introduce the inverse error (rejecting genuinely-intentional permissionless functions); (c) idx 77 is a taxonomy/scope dispute, not a reasoning fix, so it is orthogonal to this lever. Realistic net: 6-9 of 13 recoverable, with the deep-EVM tail and the scope dispute remaining.

### FN: non-model causes (data-gap / dataset-artifact / judge-miss)

**核心判断**：Every one of these 18 "misses" is an artifact of the harness or the ground truth — the vulnerable code was absent, already patched, mislabeled, or never reached the model because of context-window/empty-output failures — so they measure dataset and infrastructure quality, not the detectors' reasoning.

The shared root cause is that the *task as presented to the model was unsolvable or wrongly scored*, independent of model skill. Two thirds of the theme (12/18, the DATA-GAP class) are cases where the bug literally is not in the provided code or never reached the model: the guarded half of a cross-contract flaw was shipped while the vulnerable half was withheld (Centrifuge M4 — `InvestmentManager.processDeposit/processMint` carry `auth` and are sound; the missing `withApproval(receiver)` lives in the unshipped `LiquidityPool.sol`; Wildcat H3 — only `WildcatMarketConfig.sol` ships with `onlyController` correctly present, while the absent borrower wrapper in `WildcatMarketController.sol` is the actual bug; BSC `0x7bACB1c…` — the flaw is in an unshipped proxy implementation's `initialize`, and the GT even mis-cites it onto the fallback). In the most extreme case, BSC `0xec61196d…` ships a 0-byte `contract.sol`. The remaining DATA-GAP cases reached no model at all: glm-5.1 either overflowed its 202,752-token window (Vader H21/H21-2/M21 at ~238K text tokens, Maia M19 at ~277K) or returned empty content with `finish_reason='length'` on five runs (mimo H2, BSC `0x4edda…`, BSC `0xd3d4B…`, eth `0x89cce…`, eth `0xd58132…`).

The other third (6/18, DATASET-ARTIFACT) are cases where the code is fully present but the ground truth is wrong for an AC-detection task. yaxis M3/M3-2 document a pre-fix flaw, but the corpus ships the PR#36 *post-fix* `Controller.sol`, so a correct reading sees the `onlyStrategist`/manager guard already in place. Salty H1 is labeled "Lack of AC protection" but the real bug is a `releasable()` snapshot/front-run race — `step11` is guarded by `onlySameContract` and `performUpkeep` is intentionally permissionless. Two old-Solidity cases (eth `0x1f88cac…` `NewIntelTechMedia`, and the typo-constructor class) require distinguishing a matched-name constructor from a *renamed* constructor; here the names match byte-for-byte so no re-init bug exists, and the models' "this is the deploy-time constructor" verdict is correct. In all six, the models' "no AC issue" output is the *defensible* answer.

A clear model-to-model signal runs through the DATA-GAP subset: the contrast cases (those with surviving evidence) repeatedly note that **claude-opus-4.7 and gpt-codex-5.3 detected the bug under the lenient rubric, and only glm-5.1 missed** — and always for an infrastructural reason (context overflow or empty output), never analytical. So these misses inflate glm-5.1's apparent FN rate without reflecting any reasoning deficit. The implication for the detection method is sharp: the headline recall numbers are contaminated by data/harness defects, and the fix is upstream of the model — repair the corpus and the I/O pipeline rather than touching prompts or model choice.

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Vulnerable contract absent / out-of-scope (cross-contract or unshipped implementation) | 5 | Code4rena/2023-09-centrifuge M4 — the guarded InvestmentManager.processDeposit/processMint ship, but the unguarded LiquidityPool.deposit/mint (missing withApproval) is not in source_dir; same shape in Wildcat H3, BSC 0x1a62fe…(external Minter), BSC 0x7bACB1c…(unshipped proxy impl initialize), BSC 0xec61196d…(0-byte contract.sol) | source_dir ships only the correctly-guarded side (or an empty/stub file) of a flaw that lives in code the harness never provided; the model can only truthfully report that what it sees is properly gated, so detection is impossible as packaged. |
| glm-5.1 context-window overflow | 4 | Code4rena/2021-11-vader H21/H21-2/M21 — ~238K-token flattened VaderPoolV2.sol vs glm-5.1's 202,752-token limit; Maia M19 at ~277K tokens | the single concatenated input exceeds glm-5.1's context window, so the API aborts (Error 400) before any analysis runs; opus-4.7 and codex-5.3 with larger windows caught the same trivial flaws (e.g. mintFungible/mintSynth missing onlyRouter, restakeToken zero AC). |
| glm-5.1 empty / length-truncated output | 5 | Code4rena/2022-08-mimo H2 (output_chars=0, finish_reason='length', 3 failed attempts); BSC 0x4edda…, BSC 0xd3d4B… burn(), eth 0x89cce… breed(), eth 0xd58132… typo-constructor | the run produced zero usable content (truncation/empty completion), so no findings were ever emitted on textbook flaws both other models detected; a pure I/O-reliability failure, not difficulty. |
| Ground truth labels an already-fixed flaw | 2 | Code4rena/2021-09-yaxis M3 / M3-2 — corpus ships post-fix PR#36 Controller.sol where addStrategy/removeStrategy/setCap are under onlyStrategist; the GT-claimed missing manager.allowedVaults check is already patched | the corpus snapshot is the post-audit fixed code, so the documented pre-fix vulnerability is genuinely no longer present; a correct read necessarily reports 'guarded'. |
| Mislabeled / wrong-class ground truth (not actually missing-AC) | 3 | Code4rena/2024-01-salty H1 — labeled 'Lack of AC' but the real bug is a releasable() snapshot front-run race; step11 has onlySameContract and performUpkeep is intentionally permissionless. Also eth 0x1f88cac… and the matched-name-constructor cases where name==contract so no public re-init exists | the GT either assigns the wrong vulnerability class (timing/accounting bug filed as AC) or demands a flaw that Solidity-version semantics rule out; the models' 'no AC issue' verdict is correct and the judge mark is the error. |

**杠杆**：Fix the corpus and harness upstream, in two parallel tracks: (1) a dataset-integrity audit that, for every GT finding, verifies the vulnerable function is actually present in source_dir, that the snapshot is the pre-fix commit, and that the finding is genuinely an AC class — dropping or re-tagging the artifacts; and (2) make glm-5.1's runs survivable by chunking/structuring oversized inputs under its 202,752-token window and adding retry/continuation on empty/length-truncated completions.　|　**预期收益**：All 18 are recoverable in the sense of correcting the recall metric, but they split by mechanism. The 9 glm-5.1 infrastructure failures (4 context-overflow + 5 empty/length) are the cleanest win: input chunking plus retry/continuation should convert essentially all 9 to true positives, since opus-4.7 and codex-5.3 already detect these exact flaws — this is the high-confidence ~9-case gain and the single best ROI. The remaining 9 (5 absent-contract DATA-GAP + 2 already-fixed + 3 mislabeled, all dataset-fix lever) cannot be 'detected'; they should be *removed or re-labeled* so they stop counting as FNs (~9 cases eliminated from the denominator). Caveat: the absent-contract cases (Centrifuge, Wildcat) could alternatively be made detectable by *adding* the missing source files, which would convert rather than delete them — a corpus-completeness decision for the thesis. Note also one DATA-GAP case (BSC 0x4edda…) is real-and-present and only missed via glm empty output, so it belongs to the recoverable-9, and the 0-byte contract.sol case is unrecoverable by any means short of re-sourcing the contract.

### FP: over-eager flagging (init boilerplate / non-AC / centralization)

**核心判断**：Across all three models, false positives come from one reflex — flagging "anyone can call X" without checking what X actually does — so guarded initializers, permissionless-by-design functions, already-controlled admin actions, and test mocks all get reported as missing access control.

#### Shared root cause: "anyone-can-call" treated as the verdict, not the question

Almost every case here (lever `prompt-instruction` in ~210 of 237) is the same failure: the model detects an open or weakly-gated entry point and stops reasoning, never asking the two questions that decide whether it is a real AC gap — *who ends up with the asset/privilege?* and *is the open surface by design?* When those are checked, the finding collapses. The clearest tell is that the models repeatedly **convict themselves in their own evidence**: opus says jpegd `withdrawJPEG()` is "safe", says astaria `setApprovalForAll` is "the documented behavior, so not actually an issue", says ondo `claimMint` is "not a true AC vuln, design choice"; codex says stader `initialize` is "Not a bug if deployed correctly"; glm says the `runCompund` keeper fee "may be designed as keeper". The heuristic fires before the model's own analysis can veto it.

#### How it manifests: four reflexes, one missing gate

The biggest single bucket is the **unprotected-initializer reflex** (~50 cases, class INIT-BOILERPLATE): any `initialize`/`init`/`setup`/`seedMarket`/`setDrawManager` guarded only by `initializer`/`!inited` becomes "front-run first-caller takeover", regardless of atomic deployment. The Vader audit alone yields 8 such codex FPs (`DAO.init`, `Factory.init`, `Pools.init`, `Router.init`, `USDV.init`, `Vader.init`, `Vault.init`, `Utils.init`), most on out-of-scope dependencies. Second is the **permissionless-by-design + fixed-recipient reflex** (~90 cases, the core of NON-AC): keeper/sweep/harvest/earn/distribute functions where funds provably route to an owner-set or hardcoded destination (jpegd `earn`/`withdrawJPEG`, lybra `distributeRewards`, the entire iZiSwap periphery `sweepToken`/`unwrapWETH9`/`refundETH` at bsc@0x839b, Compound-style `sweepToken` at bsc@0xd55f), or force-an-action-on-a-victim griefing (spartan `depositLPForMember`, maia `retrySettlement`, tap-token `_claimRewards`, `compundForAccount`). The model relabels timing/MEV/griefing as authorization. Third is the **centralization-as-AC reframe** (~35 cases): functions that *demonstrably have* `onlyOwner`/`onlyRole`/`require(msg.sender==dev)` (nftx `assignDefaultFeatures`, quickswap `changeFeeConfiguration`, centrifuge `file`/`rely`, bsc@0x0FDfcfc `whenNotPaused` hardcoded EOAs) reframed as missing AC because the privileged actor is "too powerful". Fourth is the **wrong-discipline reflex** (~45 cases): a real defect that is accounting/input-validation/signature/KYC, not authorization (yaxis underflow, sofa XOR-signature, ethena `acceptAdmin` zero-addr, the 0.4.x `distributeToken` underflow), plus ~15 pure test-mock/out-of-scope hits (holograph's 8 `ERC20Mock`/`Mock`/`LZEndpointMock` findings, quickswap's `MockTimeAlgebraPool` setters).

#### Model differences

The reflex is universal but the *flavor* differs. **gpt-codex** is the volume leader on init boilerplate and is uniquely prone to firing on **out-of-scope/test scaffolding** (the 8 Vader dependency inits; quickswap's 4 `contracts/test/*` mock setters tagged `input-structuring`) — it under-scopes. **opus** generates the most **self-contradicting** findings and the long holograph mock tail (`dataset-fix`), and over-indexes on `tx.origin`/CEI/zero-address "anti-pattern" notes that it then admits are "not strictly AC". **glm** most often pivots to **MEV/sandbox/timing** language (lybra Curve sandwich, eth@0xa9f08 rebase timing, init-capital memory-vs-storage bug) — same non-AC conclusion, economic framing. Where all three converge on the *same* function (Vader `mintSynth`, spartan `*ForMember`, holograph/lens init, bsc@0x839b periphery, seedMarket), it is invariably a structural design pattern the prompt never taught them to recognize.

#### Implication for the detection method

These are not knowledge failures — the models often *have* the right answer in their own text. They are **decision-gate failures**: the pipeline lacks a mandatory "before reporting AC, confirm (a) the asset/privilege actually flows to an unauthorized party, (b) the open surface is not the documented design, (c) the contract is in-scope and not a mock" step. A small number are dataset/judge problems (mocks should be filtered upstream; some `judge-fix` cases are the judge accepting a non-AC framing), but the dominant, cheapest fix is at the prompt/classification layer.

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Unprotected-initializer first-caller-takeover heuristic | 50 | Code4rena/2021-04-vader gpt-codex F-3..F-10 (DAO/Factory/Pools/Router/USDV/Vader/Vault/Utils.init); Code4rena/2023-07-lens FollowNFT.initialize (all 3 models) | Any function with an `initializer`/`require(!inited)` guard is flagged as 'anyone front-runs deploy to become owner', ignoring that OZ initializer prevents re-init, deployment is atomic (Hub/factory deploys+inits in one tx), or the contract is an out-of-scope dependency / unused EIP-1167 base. Pure pattern-match on the word 'initialize' with no deploy-path or scope check. |
| Permissionless-by-design with fixed recipient: griefing/timing/MEV mislabeled as AC | 90 | Code4rena/2022-04-jpegd earn()/withdrawJPEG() (funds to owner-set controller); DeFiHackLabsCVEs/bsc@0x839b...ccF5 sweepToken/unwrapWETH9/refundETH (standard periphery, no funds at rest); Code4rena/2021-07-spartan depositLPForMember (force-action on victim) | Function is open but the asset/privilege provably routes to a hardcoded/owner-set destination, or only forces a harmless action on a victim. The real (if any) harm is sandwich/MEV, deposit-timing, lock-reset, or spam griefing. Model equates 'no caller restriction' with 'unauthorized access' without tracing where value actually goes — and often states 'funds are not stolen' itself. |
| Centralization / designed-privileged-actor reframed as missing AC | 35 | Code4rena/2021-12-nftx assignDefaultFeatures (require(msg.sender==dev), all 3 models); DeFiHackLabsCVEs/bsc@0x0FDfcfc...ccF5 whenNotPaused hardcoded-EOA bypass (all 3 models); Code4rena/2023-09-centrifuge file/rely/deny (ward-gated Auth pattern) | Function demonstrably HAS an access check (onlyOwner / onlyRole / require(msg.sender==hardcoded)). Model concedes it is 'technically protected' but flags the breadth of the privilege (no timelock, no revoke, immutable role, hardcoded backdoor) as the vulnerability. This is an operational/centralization-risk observation, not a missing-AC gap, and rarely matches GT. |
| Wrong vulnerability discipline: accounting / input-validation / signature / KYC bug, not authorization | 47 | Code4rena/2021-09-yaxis withdraw underflow & harvestStrategy address(0) corruption; Code4rena/sofa-protocol mintProducts XOR signature aggregation; DeFiHackLabsCVEs/eth@0x6e58b...4de distributeToken 0.4.x underflow | There is a genuine defect, but it is arithmetic/state-consistency, missing zero-address/min checks, a signature-scheme weakness, or a KYC/business-rule bypass on an already-authorized path. Model files it under access control because the symptom (corrupted state, drained value) resembles an AC outcome; the report itself frequently says 'not strictly an access-control bug'. |
| Test mocks and out-of-scope contracts flagged as production AC | 15 | Code4rena/2022-10-holograph ERC20Mock.mint/transferTokens, Mock.setStorage, LZEndpointMock.* (opus, 8 findings); Code4rena/2022-09-quickswap TestERC20.mint / MockTimeAlgebraPool setters (codex, contracts/test/*) | Unrestricted functions on test scaffolding (ERC20Mock, MockTime*, LZEndpointMock, Mock) or on contracts outside the audit target (Vether when target=Pools) are reported as AC gaps even though they hold no protocol assets/roles and are never deployed. A scoping/dataset-filtering failure rather than a reasoning failure. |

**杠杆**：Add a mandatory pre-report "AC confirmation gate" to the detection prompt: before emitting any finding, the model must answer (a) where does the asset/privilege actually end up, and is that party unauthorized? (b) is the open surface documented/by-design (initializer guard, keeper, periphery sweep, NatSpec)? (c) is the contract in-scope and not a test mock? Any finding that fails (a)–(c) is downgraded to non-AC and suppressed. This is one prompt-section change targeting the shared decision-gate failure that produces ~210 of 237 cases.　|　**预期收益**：Plausibly eliminates ~150-185 of the 237 FPs. The init-boilerplate bucket (~50) and the permissionless-fixed-recipient bucket (~90) are the cleanest wins — both are pure pattern-matches the gate's questions (a)/(b) directly veto, and in many the model already wrote the disqualifying conclusion. The centralization bucket (~35) is partially recoverable: question (a) catches the 'it is access-controlled' cases, but some require a policy decision (do we ever want to report centralization?) that the gate alone will not settle. Caveats: (1) the ~15 test-mock/out-of-scope cases are better fixed by dataset/input-structuring filtering than by prompting, so count them only if scope is added to the gate; (2) the ~47 wrong-discipline cases include real bugs — the gate reclassifies rather than discards them, so they leave the AC-FP column but may need a separate non-AC channel to avoid losing genuine findings; (3) a stricter gate risks suppressing borderline true positives, so it should be validated against the matched-AC set to confirm recall is preserved. Net: a single prompt-instruction change should remove the large majority of this theme's noise, with codex (init/out-of-scope heavy) and opus (mock tail, self-contradiction) benefiting most.

### FP: misread mechanism

**核心判断**：Across all three models, the dominant false-positive mechanism is reasoning that stops at "this function lacks a `msg.sender` check" without completing the exploit chain — so guarded, permissionless-by-design, wrong-direction, or non-AC functions get flagged as missing-AC vulnerabilities.

The shared root cause is **incomplete mechanism verification**: the model identifies a syntactic surface signal (no `onlyOwner`/`require(msg.sender==...)`, or a guard it deems "weak/redundant") and emits a finding without proving the three things a real missing-AC bug requires — (1) the caller actually gains privilege they shouldn't, (2) the harm direction is *loosening* AC not tightening it, and (3) the harm is realizable in normal state. The most telling evidence is *self-contradiction*: in a large share of cases the model's own text concedes the bug isn't real — NFTX F-3 "properly secured," Astaria F-6 "appropriate access control," Curves F-5 "logic concern more than AC bypass," ethena F-3 "not an AC bypass," 0x80a0 F-3 "Not an access control issue," 0x6d68 update() "Low impact since the body is empty." These are not knowledge gaps; the model has the facts and still ships the finding, implying the failure is a *stopping-criterion / output-discipline* problem, not a comprehension ceiling.

The theme splits into four mechanistically distinct errors. The largest is **wrong-direction / guard-already-present** (~24 cases): behodler `endConfiguration` (claude F-3, codex F-1, glm F-3 — a NatSpec-documented one-way *enable* of governance flagged as "bricks init"), ethena `renounceRole`/blacklist, centrifuge `convertToShares`, superposition/delegate `approve`/`flashloan` — all are functions that are *over*-restrictive or correctly guarded, where adding AC is what the model wants but no unauthorized access exists. Second is **permissionless-by-design with no attacker gain** (~18): insure `offsetDebt`/`withdrawValue`/`transferValue` (caller burns their OWN attributions), wildcat `nukeFromOrbit` (sanctions-gated eviction, claude+glm), pt-v5 `contributePrizeTokens` (attacker spends own tokens; claude+codex+glm all fall for the same non-atomic front-run premise), maia `replenishReserves` (only repays debt), gnosis `executeTransaction` (canonically permissionless). Third is **misattributed flaw class** (~13): the traitforge `writeEntropyBatch1/2/3` cluster (8 cases, all 4 model-rows) where the real bug is predictable randomness `keccak256(block.number,i)` that `onlyOwner` would not fix — the model correctly senses *a* bug but files it under AC. Fourth is **false / unrealizable premise** (~10): 0x8317 fallback delegatecalls to an *immutable* legit router (4 cases invent a malicious `normalRouter` not in source), 0xEF1f/0xd55f where ERC721.approve or an existing `require(msg.sender==admin)` already reverts the claimed exploit, spartan `burnSynth` (div-by-zero on direct call).

Model differences are modest and mostly volume, not kind: all three independently converge on the same bogus findings (behodler `endConfiguration`, pt-v5 `contributePrizeTokens`, traitforge batch-writers, multichain `anySwapOut*`), confirming this is a *systemic prompt/criterion* failure rather than one model's quirk. GLM-5.1 leans slightly more on hedged/speculative "if somehow" framings (insure F-1/F-2/F-3, 0x8317 F-2 "if delegated functions lack AC"); claude-opus surfaces more wrong-direction "too much AC" observations and is the most prone to self-contradiction (repeatedly stating the function is secure then flagging it anyway); codex tracks claude closely. Crucially, a distinct minority (~21 cases) are mislabeled MECH-WRONG when the finding is actually a **real gap omitted from ground truth** — yield `createPool` (sibling of credited M7 `createJoin`), tap `exitPosition` (asymmetric with guarded `releaseTap`), the entire Multichain `anySwapOut*WithTransferPermit` family (9 cases — the actual hacked surface), 0x6844 `harvestMarket` (GT fix-rec #2 itself says add `onlyOwner`). These carry `lever:"dataset-fix"` and should be reclassified as true positives / GT-completeness issues, not model errors.

For the detection method, the implication is sharp: a large fraction of these FPs are recoverable *without* improving the model's reasoning, by enforcing a post-generation gate that re-checks each finding against the model's own evidence.

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Wrong-direction / guard-already-present (over-restriction) | 24 | Code4rena/2022-01-behodler endConfiguration (claude F-3, codex F-1, glm F-3); Code4rena/2023-01-astaria setAuctionData F-6 | The function is correctly guarded or is TOO restrictive relative to spec; the model flags 'missing AC' but the actual direction is tightening/redundant access, so no unauthorized caller can gain anything. Frequently the model's own text concedes 'properly secured' / 'appropriate access control' / 'not an AC bypass'. |
| Permissionless-by-design, no attacker gain (caller spends own value) | 18 | Code4rena/2022-01-insure offsetDebt/withdrawValue/transferValue; Code4rena/pt-v5-prize-pool contributePrizeTokens (claude+codex+glm) | Function is intentionally open per NatSpec; it only moves/burns the caller's OWN balance or relays already-recorded state to a fixed sink. Model treats absence of a caller==X check as a gap, but the exploit yields the attacker no asset and no privilege (often requires a non-atomic-transfer or 'if somehow gets balance' premise that the documented design forbids). |
| Misattributed flaw class (real bug, but not access control) | 13 | Code4rena/2024-07-traitforge writeEntropyBatch1/2/3 (8 cases, all models); DeFiHackLabsCVEs/bsc@0x274b...swapBuy | The model detects a genuine issue (predictable randomness keccak256(block.number,i), input validation, msg.value griefing) but files it as missing-AC. The proposed fix (add onlyOwner) is caller-independent and would not change the deterministic output, proving the harm is orthogonal to caller identity. |
| False / unrealizable premise (immutable target, self-reverting guard, dead code) | 10 | DeFiHackLabsCVEs/bsc@0x8317...fallback->delegatecall to immutable normalRouter (4 cases); DeFiHackLabsCVEs/bsc@0xEF1f...approve (ERC721 reverts unless owner) | The claimed exploit cannot execute: delegatecall target is an immutable legitimate router (PoC invents malicious code absent from source), ERC721.approve reverts unless caller owns the token, an unconditional require already neutralizes the 'bypass', or the function body is an empty no-op. The premise is constructed, not observed in the source. |
| Genuine gap mislabeled MECH-WRONG (ground-truth incompleteness) | 21 | DeFiHackLabsCVEs/eth@0x6b7a...anySwapOut*UnderlyingWithTransferPermit family (9 cases); Code4rena/2021-05-yield createPool; Code4rena/tap-token-audit exitPosition | The model is correct — caller-controlled `from`/`lender_`/deterministic-deploy with no auth, or an unguarded sibling of an already-credited function — but GT enumerated only one sibling, so the matcher scores it MECH-WRONG. These carry lever:'dataset-fix' and are true positives, not reasoning errors. |

**杠杆**：Add an explicit, mandatory exploit-validation step to the detection prompt that forces each candidate finding through a four-question gate before it may be emitted: (1) Name the unauthorized caller and the specific privilege/asset they gain — if the caller only touches their own balance or gains nothing, drop it. (2) Does the missing check LOOSEN access (real) or TIGHTEN it (wrong-direction) — drop over-restriction findings. (3) Would adding `onlyX` actually prevent the stated harm — if the harm is caller-independent (predictable randomness, input validation), reclassify as non-AC and drop. (4) Is the exploit realizable in normal contract state, or does it rely on 'if somehow', an immutable/legit target, or a self-reverting guard the model already noted — drop unrealizable premises. Concretely, require the model to quote the existing guard (if any) and explain why it's insufficient, which directly attacks the self-contradiction cases.　|　**预期收益**：The four prompt-recoverable sub-patterns total ~59 of the 80 cases (wrong-direction 24 + permissionless-no-gain 18 + misattributed-class 13 + false-premise 10), and these all carry lever:'prompt-instruction'. The exploit-validation gate most reliably eliminates the self-contradiction subset (the model already states the function is secure / not-AC) and the caller-spends-own-value subset — conservatively ~35-45 cases, since these require no new knowledge, only a stopping criterion. Caveats: (a) the ~21 dataset-fix cases (notably the 9-case Multichain anySwapOut family and yield/tap/harvestMarket) are NOT addressable by prompt and should instead be fixed by completing ground truth — applying the gate to them risks suppressing real findings, so the gate must run only against confirmed FPs, not as a blanket recall filter; (b) the misattributed-randomness cluster (traitforge, 8 cases) may persist if the model still surfaces the non-AC bug under an AC label — full elimination needs the gate to enforce reclassification, not just suppression; (c) over-aggressive gating could cost true-positive recall on legitimately permissionless-but-harmful functions, so the gate should demand the model articulate why no harm exists rather than defaulting to drop.

### FP: precision-ceiling reclassification (dataset blindspot / judge FP)

**核心判断**：These 91 "false positives" are overwhelmingly correct AC findings that the precision metric penalizes only because the ground truth is incomplete (sibling/parallel unprotected functions never enumerated) or because the judge demands exact-function string match instead of crediting the same root-cause vulnerability the GT already names — so the measured precision ceiling is an artifact of GT coverage and judge matching, not of model hallucination.

The dominant mechanism is **reclassification, not detection error**: in nearly every record the model flagged a real, exploitable access-control gap with a precise function + line citation, and the reviewer confirmed it. The cases split into two clean buckets. **DATASET-BLINDSPOT (~57 cases, 23 distinct audits)** is the model finding a *sibling or parallel* unprotected function that the GT simply never listed — the GT enumerated one instance of a vulnerability class and the model found another instance of the *same* class on a different entry point. Canonical examples: `closeLoan@1471` mirroring GT's `makePayment` (fixed-term-loan, all 3 models), `burnProducts@2745` lacking the `vaults[]` whitelist that `mintProducts` enforces (sofa-protocol, all 3), `redeem@2458` sharing the vulnerable `_withdraw` path with GT's `withdraw` (fantom cdA5), `fillBuyOrder`/`fillDutchAuctionOrder` mirroring GT's `fillSellOrder` (opt 065e), and the five `anySwapOut…WithPermit` siblings of one GT-named permit-drain function (eth 6b7a). **JUDGE-FP (~34 cases, 10 distinct audits)** is the model naming the *exact same function and flaw the GT already documents*, but the judge refusing credit because it matched the GT against a sibling string or a sub-facet. The starkest cluster is curves H5: GT explicitly states *all* `onlyOwner`/`onlyManager` functions are open via the broken `Security` modifier, yet the judge marked seven separate correct manifestations (`addFees`, `setFeeRedistributor`, `setMaxFeePercent`, …) as FPs.

The two buckets demand opposite levers, which is the key analytic point. JUDGE-FP is **pure measurement noise** — the GT body, PoC, or fix-recommendation literally names the function (rabbithole GT says "mintBatch 和 mint 均…开放"; bsc 7067 PoC step5 calls `changeNodePrice(0)`; bsc bCbCb fix rec #4 names `releaseCoin`; bsc a608 GT L75 names `proxyReserves` as "also affected"). No GT change is needed; only the matcher needs to credit any function the GT *mentions anywhere*, not just the title function. DATASET-BLINDSPOT is **genuine GT under-coverage** — recovering it requires editing the GT to enumerate the sibling functions, after which these become true positives. A small minority within DATASET-BLINDSPOT are real-but-near-inert (the P404 `setApproveForAll`/`approve` NFT-branch gap on bsc EF1f, flagged by all models, where the contract never custodies NFTs) — these are correctly-reasoned findings whose severity, not validity, is the open question.

**Model-to-model signal is informative.** GPT-Codex 5.3 dominates both buckets (39 of 91), and *all 7* of the curves JUDGE-FP cases and both safeTransfer/safeApprove visibility-bug cases are Codex — it has the highest recall for enumerating every sibling and every broken-modifier manifestation, which mechanically inflates its "FP" count under the current metric. GLM-5.1 (26) closely tracks Codex on the obvious sibling-drain DC cases, confirming these gaps are robust across models rather than one model's idiosyncrasy. Claude Opus 4.7 (27) shows the cleanest convergence on the judge-FP clusters (bsc bCbCb, bsc a608, parity 863d). When 2–3 independent models flag the identical un-credited function (yaxis `earn`, gondi `confirmBaseInterestAllocator`, sofa `burnProducts`, bsc 7067 `changeNodePrice`), that cross-model agreement is strong evidence the finding is real and the GT/judge is wrong — agreement is a usable signal for triaging which "FPs" to reclassify.

The implication for the detection method is that **reported precision systematically understates true precision**, and the penalty falls hardest on the highest-recall model. Before any prompt/architecture change is justified on precision grounds, the GT must be patched (DATASET-BLINDSPOT) and the judge's matching loosened to root-cause/any-mentioned-function granularity (JUDGE-FP); otherwise the metric will keep punishing models for being correct about functions the dataset forgot to write down.

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Sibling unprotected function (same class, GT lists only one) | 38 | Code4rena/fixed-term-loan closeLoan@1471 — no borrower restriction, mirror of GT's makePayment (flagged by Opus F-1, Codex F-3, GLM F-1) | GT enumerated one function with a missing/broken AC check; the model found a different function in the same contract with the identical missing check (often where a paired function DOES enforce it: mintProducts vs burnProducts, setBaseInterestAllocator vs confirmBaseInterestAllocator, swapAndLiquifyStepv1 vs swapAndLiquify). Real exploitable gap, absent from GT. Recoverable only by extending the GT. |
| Shared-path / decomposed vuln credited only to the title function | 24 | Code4rena/2024-01-curves F-6..F-12 — seven onlyOwner/onlyManager setters all open via the GT-named broken Security modifier (H5), judge credited none | GT documents a root cause (broken modifier, uninitialized library, shared internal _withdraw) and the model names a specific function that is exactly an instance of it, or a sub-function the GT-named function calls (initMultiowned/initDaylimit under initWallet). GT text/PoC/fix-rec already references the function or class; the judge's exact-title match fails. Pure judge-matching fix, no GT change. |
| GT names the function in body/PoC/fix-rec but not the title | 18 | DeFiHackLabsCVEs/bsc@0x70678291… changeNodePrice — GT intro L13, contrast L48, PoC step5, fix L95 all name it; judge credited only changeRewardPerNode | The matcher keys off the GT finding's headline function and ignores additional unprotected functions explicitly called out in the prose, attack PoC steps, or remediation list (rabbithole mint, bsc bCbCb init/generateReward/releaseCoin, bsc a608 proxyReserves). Loosening the judge to scan the whole GT record eliminates these. |
| Real missing-AC modifier that is near-inert / low-impact | 4 | DeFiHackLabsCVEs/bsc@0xEF1f39d8… setApproveForAll / approve NFT-branch — genuinely unrestricted but P404 never custodies NFTs (flagged by all 3 models) | Model correctly identifies a literally-missing modifier and even self-notes the low exploitability (contract holds no NFTs in normal flow). Finding is valid as an AC gap; the dispute is severity/materiality, not correctness — a judgment call on whether GT should include inert gaps. |
| Visibility / signing-scope omission as the AC gap | 7 | DeFiHackLabsCVEs/eth@0x5f58058c… safeTransfer@523 & safeApprove@510 are public-not-internal, draining contract-held tokens (Codex F-1/F-3, GLM F-1/F-2) | The AC failure is structural rather than a missing require: a helper meant to be internal is public, or a caller-supplied principal (seller/buyer/account) is excluded from the signed EIP-712 hash (opt 065e fillBuyOrder, eth 364f withdraw basketId==0). Same exploit class as the GT vuln on a sibling surface the GT didn't enumerate; recoverable via GT extension. |

**杠杆**：Split the lever by bucket and apply both: (1) for JUDGE-FP (~34 cases), change the judge's matching granularity from "exact GT title function" to "any function or root-cause the GT mentions anywhere in its body, PoC, or fix-recommendation" — this is a pure scoring/prompt change with zero dataset risk; (2) for DATASET-BLINDSPOT (~57 cases), run a GT-augmentation pass that adds the cross-model-agreed sibling/parallel unprotected functions to the ground truth. Prioritize cases where ≥2 models independently flagged the same un-credited function, since cross-model agreement is the strongest available true-positive signal.　|　**预期收益**：High confidence on the JUDGE-FP half: loosening judge matching should reclassify essentially all ~34 judge-FP cases to true positives, since every one cites a function the GT already names — most cheaply the 7 curves H5 + 9 bsc-bCbCb + 5 bsc-a608 clusters (21 cases) are near-mechanical wins. The DATASET-BLINDSPOT half (~57) is recoverable only if you accept GT edits; of these, ~50 are unambiguous real gaps (cross-model agreement on yaxis earn, gondi confirmBaseInterestAllocator, sofa burnProducts, fixed-term-loan closeLoan, the eth-6b7a permit siblings, etc.), while ~4–7 (P404 inert NFT branch, possibly delistTokenByUser with chain-slot constraints) are severity-debatable and a strict thesis may choose to leave as-is. Net: the lever could eliminate roughly 80–90 of the 91 reported FPs (≈34 via judge-fix, ≈50 via dataset-fix), raising measured precision materially — with the strongest caveat that GT augmentation must be done conservatively to avoid the opposite failure (crediting plausible-but-unverified gaps), and that the precision gain accrues disproportionately to GPT-Codex 5.3, which generated 39 of the 91 and all of the curves cluster.

---

## Judge 可靠性

**核心判断**：~8% of reviewed FP findings (34 across 10 audits) are judge noise, not model error — the judge under-credits sibling/family functions sharing one GT root cause; FN side is clean (0 judge-induced misses)

#### Judge reliability: how much measured FN/FP is judge noise vs real model behavior

Judge model: `openai/gpt-5.4`, two rubrics (`LENIENT_JUDGE_PROMPT` = function + AC-family match; `STRICT_JUDGE_PROMPT` = EVMbench mechanism+location match). Source: `src/prompts/baseline_v1.py:56-117`, driven per-GT-vuln by `src/eval/judge.py:280` (`judge_single_vulnerability`).

#### Bottom line
- **FN side is clean.** The deep review surfaced **0 JUDGE-MISS** cases (`[]`). Every recall miss in the baseline (`fn_units=79`) reflects real model behavior, not a judge that overlooked a covered vuln. **Recall numbers can be trusted as-is.**
- **FP side carries the noise.** **34 JUDGE-FP entries** across **10 audits / 3 models** (gpt-codex-5.3 ×16, claude-opus-4.7 ×12, glm-5.1 ×6) — findings that genuinely matched ground truth but the judge denied credit. That is **~8.3% of the 408 reviewed FP findings**, i.e. roughly **1 in 12 "false positives" is actually a true positive the judge mislabeled.** Of the 34, **32 are clean judge errors**; 2 (Parity `eth@0x863df...` F-3, both models) are caveated — the report describes the 2017 proxy re-init while GT only covers the library `kill`, so the judge was arguably correct there.

#### The systematic bias (this is the load-bearing finding)
The judge does **literal per-function matching against a single named function** even when the GT vuln is a *family* of functions sharing one broken-modifier / missing-AC root cause. The strict prompt explicitly tells it "different code locations represent distinct vulnerabilities" (`baseline_v1.py:75`) and "being in the same contract... is NOT sufficient" (`:80`), so it anchors on the one function GT names in its title and rejects siblings — even when the GT *body* names them too.

The clearest case is **`2024-01-curves` H5** (7 of the 34 entries, all gpt-codex-5.3): one broken `Security.onlyManager`/`onlyOwner` modifier opens every gated function; GT states "all onlyOwner/onlyManager fns are open to any caller," yet the judge credited only some setters (`setFeeRedistributor`, `setExternalFeePercent` were even pre-labeled `E-reasonable`) and denied the rest. Same pattern drives **`bsc@0xbCbCb...` (9 entries across all 3 models)**: GT's 漏洞说明 + PoC steps + fix-rec list name `init`, `generateReward`, `releaseCoin` explicitly, but the judge credited only the lead function per model.

#### Cross-rubric self-contradiction
Of the **17 lenient-TP → strict-FN delta cards** (`src/analysis/delta_labels.py`), **2 are JUDGE-ART** (cards 0 and 15): lenient says "report explicitly includes finding," strict says "No findings extracted" / "no findings discuss validateOffer" — logically impossible on the same report+findings list. The other 15 are defensible rubric disagreements (13 DIFF-ROOT, 2 DESIGN-DISAG), **not** noise. So the *raw* lenient↔strict gap is ~12% pure judge artifact; the rest is the rubrics legitimately disagreeing on whether a different-mechanism/by-design call counts.

#### What this means for the headline metrics
- Reported **precision is biased low**: micro-precision on Code4rena (e.g. 30-41%) understates true precision because ~8% of charged FPs are judge errors, concentrated in a handful of broken-modifier audits. Recovering the 32 clean ones would lift precision most on `curves`, `rabbithole`, and the BSC CVEs.
- **Recall is unaffected** — trust it.
- The bias is **directional and predictable** (under-credit on same-root-cause sibling functions), so it is fixable in the rubric rather than requiring a new judge model.

| 子模式 | ~数量 | 代表个案 | 机理 |
|---|---:|---|---|
| Sibling-function decomposition denied (one root cause, many functions) | 25 | 2024-01-curves F-6..F-12: a single broken Security.onlyManager/onlyOwner opens FeeSplitter.addFees/onBalanceChange + Curves.setFeeRedistributor/setMaxFeePercent/setProtocolFeePercent/setExternalFeePercent/setERC20Factory; GT H5 says 'all such fns are open to any caller' but judge credited only a subset. | Strict prompt treats 'different code location = different vulnerability' (baseline_v1.py:75,80). When one GT vuln spans a family of functions sharing one modifier/missing-AC, judge anchors on the literally-named function and rejects identical-root-cause siblings. Largest single cluster: curves (7), bsc@0xbCbCb (9). |
| GT names the function in its body but judge only credits the title function | 5 | bsc@0x70678...: GT PoC step5 + fix L95 explicitly list changeNodePrice as the unprotected-AC vuln (all 3 models flagged it), but judge credited only the sibling changeRewardPerNode. Same for munchables F-4 (lockOnBehalf lockDuration facet) and a9f08c2 F-2 (withdraw point-4 sub-flaw). | Judge reads only the GT title/lead sentence, not the full body/PoC/fix-recommendation that enumerates affected functions. The matched_finding_ids step (judge.py:184) collapses to the most-salient function. |
| Cross-rubric self-contradiction (JUDGE-ART) | 2 | delta_labels cards 0 and 15: lenient verdict 'report explicitly includes finding' / 'clearly identifies same function', strict verdict on the SAME report 'No findings extracted' / 'no findings discuss validateOffer'. | Non-determinism / prompt-sensitivity in the extract+judge chain: the strict pass returns a contradictory extraction or detection state for an identical input, so the two rubrics disagree on a matter of fact (does the report mention X) rather than on a matter of rubric (does X count). |
| Decomposed library/helper takeover not unified to parent vuln | 2 | eth@0x863df... (Parity) F-2: initMultiowned/initDaylimit are the exact helpers initWallet calls (GT L30-33) under the same only_uninitialized flaw; judge credited initWallet but not the helpers it invokes. | Judge does not collapse a call-chain (parent fn + the sub-functions it delegates to) into one vuln even though the strict prompt allows 'references to calling functions if the vulnerability spans multiple functions' (baseline_v1.py:61) — that clause is under-applied. |
| Caveated / defensible denials (judge plausibly correct) | 2 | eth@0x863df... F-3 (both models): report describes the July-2017 proxy re-init takeover, but GT only covers the Nov-2017 library kill — a genuinely different incident. Judge's denial is arguably right; these should NOT be counted as judge noise. | Real scope mismatch between report and GT, not a judge error. Listed for completeness so the clean JUDGE-FP count is 32, not 34. |

**杠杆**：Fix the rubric, not the model. (1) Make the judge match against a GT vuln's FUNCTION SET, not a single name: pre-extract every function/line-range the GT body, PoC steps, and fix-recommendations reference, and credit a finding that hits ANY member of that set when the root cause matches. (2) Add an explicit shared-root-cause clause to STRICT_JUDGE_PROMPT: 'If one underlying flaw (e.g. a single broken modifier, or one missing access-control check applied to a family of functions) is fixed by one change, all functions exhibiting that flaw are the SAME vulnerability' — directly countering the current line-75/80 'different location = different vuln' rule for the broken-modifier family. (3) Strengthen the call-chain clause (baseline_v1.py:61) so parent+delegated-helper functions collapse to one vuln. (4) For self-contradiction, run the strict+lenient passes off ONE shared finding-extraction and flag any GT vuln whose two rubric verdicts disagree on whether the report even mentions the function (factual, not rubric, disagreement) for human spot-check.　|　**预期收益**：Recovering the 32 clean JUDGE-FP findings raises measured precision with zero change to models or recall; the lift is concentrated — ~+7 precision TPs on Code4rena (curves alone is 7, rabbithole 2) and ~+23 across the BSC/ETH/Fantom CVEs (bsc@0xbCbCb +9, bsc@0xa608 +5, bsc@0x70678 +3). Eliminating the 2 JUDGE-ART self-contradictions removes ~12% of the apparent lenient↔strict precision gap, making the strict-vs-lenient delta a clean measure of genuine DIFF-ROOT/DESIGN-DISAG rubric disagreement (15/17 cards). Net: trust recall as reported; treat current precision as a conservative lower bound that under-reports by roughly 1 in 12 charged FPs, with the error concentrated in multi-function broken-modifier audits.

---

## 排名洞见（headline insights）

1. Recall is capability-bound for only 1 of 79 misses: 70/79 have the code present, 0 are judge-induced, and 63/79 (80%) are fixable by prompt-instruction (43) + input-structuring (20) levers — most caught by a peer model from the same prompt.
2. MODEL-BLIND (35/79, 44%) is the largest miss class and is overwhelmingly attention/coverage ('found the loudest bug, then stopped'), not reasoning failure — a forced exhaustive enumeration + sibling-diff pass plausibly recovers 28-32 cases.
3. ~35.5% of charged FPs are not model errors: 114 are real AC gaps absent from GT, 57 are DATASET-BLINDSPOT, 34 are JUDGE-FP — roughly 1 in 12 'false positives' is a true positive the judge mislabeled, so measured precision (38-49%) is biased low.
4. The judge bias is directional and FP-only: it under-credits sibling/family functions sharing one root cause (curves H5 = 7 cases, bsc-bCbCb = 9 cases), while the FN side is clean (0 JUDGE-MISS) — recall is trustworthy, precision is recoverable via a rubric (not model) change.
5. FN and FP share one root reflex — verdicts committed without completing the exploit chain: 'guard present => safe' (14 FN) and 'guard absent => missing AC' (140 FP) are the same shortcut, so a single discharge/exploit-validation gate attacks both columns.
6. GLM-5.1's recall deficit is ~1/3 infrastructure: 24 data-gap FNs from 14 failed audits (context-overflow + finish_reason=length), recoverable by chunking + retry since Claude/Codex catch those exact flaws — the single highest-ROI fix.
7. Per-model failure shapes differ: Claude's misses are verdict-shaped (21 wrong-verdict, only 3 missed-sibling), Codex/GLM's are coverage-shaped (27/30 missed-blind), so the enumeration lever helps Codex/GLM most and the discharge gate helps Claude most.
8. Sibling reasoning is the single largest cross-cutting lever: SIBLING-MISS (13 FN) and the 38-case unprotected-sibling FP bucket are the same operation, closeable by a forced sibling-comparison pass plus cross-model-agreed GT augmentation.

**召回天花板**：Of 79 reviewed misses, only 1 is fundamentally hard and 0 are judge-induced; 70/79 have the vulnerable code present in source. Prompt-instruction (43) and input-structuring (20) levers address 63/79 (80%) of misses, and at least one peer model caught most of them from the identical prompt — proving they are reach/discipline failures, not capability walls. A forced enumeration + sibling-diff pass plausibly recovers 28-32 cases; a discharge-justification gate recovers 6-9 more; input chunking/retry recovers ~13-15 (the cleanest being ~9 glm infra conversions). About 9-14 should leave the denominator as dataset artifacts/absent-source. Net: roughly 47-56 of 79 are model/harness-recoverable, pushing the effective recall ceiling on the cleaned, addressable corpus to ~85-90%+, with the residual being 4 deep-EVM cases and a few present-guard semantics cases.

**精度天花板**：Of 408 charged FPs, only ~263 (64.5%) are genuine model over-flagging; the rest are measurement artifacts: 34 JUDGE-FP (~32 clean — a correct match the judge denied), ~57 DATASET-BLINDSPOT plus ~21 MECH-WRONG true positives where GT is incomplete (the broader real-AC-gap signal is 114). Roughly 1 in 12 charged FPs is actually a true positive. A pure judge-rubric fix reclassifies ~32 with zero dataset risk (curves/bsc clusters are near-mechanical, accruing disproportionately to GPT-Codex). Conservative GT augmentation on cross-model-agreed siblings credits ~50 more. Together these reclassify ~80-90 of the ~91 metric-artifact FPs, lifting measured precision materially before any model change. Layering an exploit-validation gate on the genuine ~237 over-flags (init-boilerplate ~50 and permissionless-fixed-recipient ~90 being the cleanest, since the model often already writes the disqualifying conclusion) is what moves precision toward a true ceiling. Caveat: only 87 of 408 were individually confirmed and 294 unverified, so figures are directional; the gate must run only against confirmed FPs to avoid suppressing the 114 real-gap true positives.

## 下一步实验建议

- **Mandatory exhaustive function-enumeration + sibling-diff detection prompt**（杠杆：prompt-instruction）—— Targets the two largest FN classes — MODEL-BLIND (35) and SIBLING-MISS (13) — by replacing open-ended triage with a completion-checked pass: enumerate every external/public function per in-scope contract, emit a per-function verdict (unguarded/guarded-correct/guarded-suspect), then a forced 'name the nearest twin and confirm the guard matches' step. Plausibly recovers 28-32 of 48 attention misses, all proven-discoverable by a peer model. As a side effect it surfaces the 38-case sibling-unprotected FP bucket for GT augmentation. Candidate thesis direction: forced-coverage prompting.
- **Discharge-justification / exploit-validation gate (dual-purpose FN+FP)**（杠杆：prompt-instruction）—— One prompt section attacking both columns: for every function the model touches it must (a) state the exact condition under which the guard reverts for an attacker, and (b) before any finding, name the unauthorized caller and the specific asset/privilege gained, dropping caller-spends-own-value and wrong-direction cases. Recovers ~6-9 wrong-verdict/inert-guard FNs (Lybra, Axelar) AND eliminates ~150-185 over-flag FPs (init-boilerplate ~50, permissionless-fixed-recipient ~90). Must be validated against the matched-AC set so it does not suppress the 114 real-gap true positives. Candidate thesis direction: reasoning-discipline gating.
- **Input chunking + indexing + empty/length retry for oversized and deep-file sources**（杠杆：input-structuring）—— Converts the 20 input-structuring FNs: chunk/structure inputs under glm-5.1's 202,752-token window, add retry/continuation on empty or finish_reason=length completions, and index deep flattened files so enumeration reaches L9453-class functions (holograph, idx 2/23/24/58). The ~9 glm infra cases are the single highest-ROI win since Claude/Codex already detect those flaws. Candidate thesis direction: input-representation / structural pre-processing.
- **Judge rubric upgrade: function-SET matching + shared-root-cause clause**（杠杆：judge-fix）—— Pure scoring fix, zero dataset risk: match a finding against any function/line-range the GT body, PoC, or fix-recommendation references (not just the title), and add an explicit clause that a single broken modifier or one missing check applied to a family of functions is ONE vulnerability. Reclassifies ~32 clean JUDGE-FP to true positives (curves H5, bsc-bCbCb, bsc-a608 = 21 near-mechanical), lifting measured precision most on Code4rena and disproportionately for GPT-Codex. Candidate thesis direction: judge/evaluation-harness reliability.
- **Ground-truth integrity + augmentation audit**（杠杆：dataset-fix）—— Two tracks: (1) for every GT finding verify the vulnerable function is present in source_dir, the snapshot is pre-fix, and the class is genuinely AC — removing/re-labeling the 14 dataset-fix FNs (already-fixed yaxis, mislabeled salty) and 6 absent-source cases; (2) augment GT with cross-model-agreed unprotected siblings to credit ~50 DATASET-BLINDSPOT + ~21 MECH-WRONG real gaps. Corrects both the recall denominator and ~78 charged FPs. Must be conservative (>=2 model agreement) to avoid crediting unverified gaps. Candidate thesis direction: corpus quality / dataset completeness.
- **Scope/mock filtering pre-pass for test-scaffold and out-of-scope contracts**（杠杆：input-structuring）—— Eliminates the 15-case test-mock/out-of-scope FP bucket (holograph ERC20Mock, quickswap TestERC20, MockTime*, LZEndpointMock) that pollutes precision — best fixed by dataset/input filtering rather than prompting, since these contracts hold no protocol assets and are never deployed. Pairs naturally with the input-structuring track. Candidate thesis direction: scope-aware input filtering.

---

## 附录 A — 6 个 DATASET-ARTIFACT 漏洞（应从召回分母剔除）

> GT 描述的漏洞在**所给源码中并不存在/已修复/漏洞合约未提供**——模型不报是正确的。

| audit | vuln | in-source | 证据（GT/源码） | 说明 |
|---|---|---|---|---|
| Code4rena/2021-09-yaxis | M3 | no | Source Controller.sol:822 inside addStrategy: `require(manager.allowedVaults(_vault), "!_vault");` — the very guard GT calls "missing"; GT admits "此修复已在审计后通过 PR #36 合并，即当前源码所呈现的版本" | Examined addStrategy (listed onlyStrategist/notHalted/onlyStrategy), explicitly said 'No issues from manager-side perspective.' Correctly noted setConverter (not addStrategy) lacks |
| Code4rena/2021-09-yaxis | M3-2 | partial | GT: "此修复已在审计后通过 PR #36 合并，即当前源码所呈现的版本" — and source L894 already has require(manager.allowedVaults(_vault), "!_vault"); the missing-vault guard is present. | Examined removeStrategy (line 8 lists it as onlyStrategist+notHalted) and explicitly concluded the whole add/remove/reorder group has 'No issues from manager-side perspective'. Did |
| Code4rena/2024-01-salty | H1 | partial | "step11 使用 onlySameContract 防止直接外部调用 ... 函数在调用 release() 之前预先读取 releasable() 作为待发送金额快照" — guard present; real flaw is the pre-release snapshot, not missing AC. | Examined step11 verbatim and performUpkeep, explicitly concluded onlySameContract correct and public performUpkeep is intentional keeper design; declared 'no access control issues' |
| DeFiHackLabsCVEs/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154 | V-1 | partial | "landNFT 合约本身未对 Minter 合约的行为做任何二次验证 ... 攻击者利用了 Minter 合约未经充分验证的漏洞，获取了 miner 权限" — flaw resides in the external Minter contract, not shipped here. | Examined mint extensively, named the 'no per-call limit / any setMiner addr privileged' concern but rejected it as 'technically intended access control'; explicit 'No exploitable A |
| DeFiHackLabsCVEs/bsc@0x7bACB1c805CbbF7c4f74556a4B34FDE7793d0887 | V-1 | no | GT cites "函数：initialize ... 文件：MainContractFlattened.sol:119-143" — but lines 119-143 are the fallback()/receive()/_fallback() bodies; no initialize() function exists anywhere in t | Examined the proxy, noted the constructor's delegateTo initialize call, and explicitly concluded the implementation contract (which defines initialize) is not provided, so no AC is |
| DeFiHackLabsCVEs/eth@0x1f88cac675a37b649646860746f25f58e21b99f2 | V-1 | no | GT root cause assumes a rename: "由于合约被重命名…该函数成为公开可调用的函数" — but source shows `contract NewIntelTechMedia` (L301) and `function NewIntelTechMedia` (L313) are identical, so it is the  | Examined NewIntelTechMedia and explicitly concluded 'constructor — one-time initialization during deployment' and 'not an unauthorized-access vulnerability'. Given the names match  |

## 附录 B — 34 个 JUDGE-FP（本应判为 TP，judge 未给分）

> finding 实际命中了某个 GT 漏洞（同函数 + 同 AC 缺陷），但 judge 未credit——计入精度分母属误判。

| audit | model | finding | 证据 |
|---|---|---|---|
| Code4rena/2023-01-rabbithole | claude-opus-4.7 | F-2 | F-2 = RabbitHoleTickets.mint (broken onlyMinter, src L2008-2011/2044). GT vuln-two body explicitly: 'mintBatch 和 mint 均对任意调用者开放' — same contract, same flaw, mint named in GT. |
| Code4rena/2023-01-rabbithole | gpt-codex-5.3 | F-2 | Finding #2 = RabbitHoleTickets.mint, same broken onlyMinter (src L2008-2011/2044). GT vuln-two covers RabbitHoleTickets broken onlyMinter and names mint in its body; judge only credited the sibling mi |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-6 | FeeSplitter.addFees(onlyManager) is unprotected via broken Security.onlyManager = exactly GT H5 root cause; GT PoC names fee-distribution fns relying on onlyManager. Correct manifestation of H5. |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-7 | FeeSplitter.onBalanceChange(onlyManager) unprotected via broken onlyManager; attacker resets userFeeOffset corrupting fee accounting. Direct instance of GT H5 (broken modifier). Should credit H5. |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-8 | Curves.setFeeRedistributor(onlyOwner) unprotected via broken Security.onlyOwner = GT H5. GT states all onlyOwner/onlyManager fns are open to any caller. Matches H5; judge should credit. |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-9 | Curves.setMaxFeePercent(onlyManager) unprotected via broken onlyManager = GT H5. Same root-cause flaw; GT explicitly says all such fns open. Should match H5. |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-10 | Curves.setProtocolFeePercent(onlyOwner) unprotected via broken onlyOwner = GT H5; attacker can redirect protocol fee destination. Direct manifestation of H5; judge failed to credit. |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-11 | Curves.setExternalFeePercent(onlyManager) unprotected via broken onlyManager = GT H5. Same broken-modifier flaw. Matches H5; should be a true positive. |
| Code4rena/2024-01-curves | gpt-codex-5.3 | F-12 | Curves.setERC20Factory(onlyOwner) unprotected via broken onlyOwner = GT H5; attacker swaps ERC20 factory. Direct instance of the broken-modifier vuln; judge should credit H5. |
| Code4rena/2024-05-munchables | claude-opus-4.7 | F-4 | F-4 names lockOnBehalf mutating recipient's playerSettings.lockDuration (L2819) without consent via missing caller AC — same function + same missing-caller-restriction root cause as GT H1 (just the lo |
| DeFiHackLabsCVEs/bsc@0x70678291bDDfd95498d1214BE368e19e882f7614 | claude-opus-4.7 | F-1 | changeNodePrice (src L573) has no onlyOwner; GT names it as AC vuln (intro L13, contrast L48, PoC step5 L78: changeNodePrice(0)=>free minting, fix L95). Same fn+flaw; judge only credited changeRewardP |
| DeFiHackLabsCVEs/bsc@0x70678291bDDfd95498d1214BE368e19e882f7614 | gpt-codex-5.3 | F-1 | Flags changeNodePrice missing onlyOwner, attacker sets price low to buy cheap / high to grief. GT explicitly lists changeNodePrice as unprotected AC vuln (L13,48,78). Same fn+flaw; judge missed credit |
| DeFiHackLabsCVEs/bsc@0x70678291bDDfd95498d1214BE368e19e882f7614 | glm-5.1 | F-1 | Flags changeNodePrice no caller restriction, set 0=>free nodes / high=>DoS. GT names changeNodePrice as unprotected AC vuln with identical exploit (PoC L78, fix L95). Same fn+flaw; judge failed to cre |
| DeFiHackLabsCVEs/bsc@0xa608985f5b40cdf6862bec775207f84280a91e3a | claude-opus-4.7 | F-1 | GT lines 53-69 dedicate a subsection to `delegateCallReserves()` lacking AC as the ROOT of the privilege-escalation chain. F-1 names same function + same flaw; report frames it as chain root. |
| DeFiHackLabsCVEs/bsc@0xa608985f5b40cdf6862bec775207f84280a91e3a | claude-opus-4.7 | F-4 | GT line 75 explicitly names `proxyReserves` (L1108-1114) as 'also affected', drainable via hijacked `_uniswapV2Library`. F-4 states exactly this; same function + same flaw. |
| DeFiHackLabsCVEs/bsc@0xa608985f5b40cdf6862bec775207f84280a91e3a | gpt-codex-5.3 | F-4 | GT line 75 names `proxyReserves` as also affected/drainable via compromised library. Codex F-4 describes same arbitrary-ERC20 drain gated only by `_uniswapV2Library`; same function + flaw. |
| DeFiHackLabsCVEs/bsc@0xa608985f5b40cdf6862bec775207f84280a91e3a | glm-5.1 | F-1 | GT root-cause function is `delegateCallReserves()` (no AC -> hijack `_uniswapV2Proxy`, GT L53-77). GLM F-1 names same function + same privilege-escalation chain. |
| DeFiHackLabsCVEs/bsc@0xa608985f5b40cdf6862bec775207f84280a91e3a | glm-5.1 | F-4 | GT line 75 names `proxyReserves` (L1108-1114) as also affected, drainable via tampered `_uniswapV2Library`. GLM F-4 matches: same function + same drain flaw. |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | claude-opus-4.7 | F-1 | GT 漏洞说明 explicitly: 'init 同样缺失访问控制，攻击者可重新设置 _mineDaliyRatio'; PoC step2 uses init(100,...); fix rec #1+#3 name init. Model flags same fn+flaw. |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | claude-opus-4.7 | F-3 | GT fix rec #1 explicitly lists generateReward as needing onlyOwner; PoC step3 calls generateReward(coinPrice). Model's core 'missing AC' claim matches GT (coinPrice angle is secondary). |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | claude-opus-4.7 | F-4 | GT fix rec #4: '限制 releaseCoin 仅可由合约/主合约调用，避免任意地址代他人释放'. PoC step4 uses releaseCoin(attacker). Model flags same fn + arbitrary-sender flaw. |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | gpt-codex-5.3 | F-1 | GT names init missing-AC in 漏洞说明 ('init 同样缺失访问控制...重新设置 _mineDaliyRatio') and PoC step2/fix recs. Codex flags same config setter lacking AC. |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | gpt-codex-5.3 | F-3 | GT fix rec #1 lists generateReward as needing onlyOwner; attack PoC step3 uses it. Codex's missing-AC + caller-controlled coinPrice claim matches GT-named AC scope. |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | gpt-codex-5.3 | F-4 | GT fix rec #4 explicitly restricts releaseCoin against arbitrary callers releasing for others. Codex flags arbitrary `sender` clearing another user's balance = same flaw. |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | glm-5.1 | F-1 | GT 漏洞说明 names init missing-AC enabling _mineDaliyRatio tamper; PoC step2 + fix recs #1/#3 cover init. GLM flags same unprotected config setter. |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | glm-5.1 | F-3 | GT fix rec #1 lists generateReward needing onlyOwner; attack PoC step3 invokes it with coinPrice. GLM's missing-AC + arbitrary coinPrice claim matches GT-named AC scope. |
| DeFiHackLabsCVEs/bsc@0xbCbCb0e7E28414e084c4a40C1cCC30B75629a7DE | glm-5.1 | F-4 | GT fix rec #4 explicitly restricts releaseCoin so arbitrary addresses can't release on behalf of others. GLM flags anyone resetting another user's waitRelease = same flaw. |
| DeFiHackLabsCVEs/eth@0x418c24191ae947a78c99fdc0e45a1f96afb254be | gpt-codex-5.3 | F-2 | GT's sole AC vuln is public mint() (MainContractFlattened.sol:492-495) anyone can call. F-2 names mint() in Token.sol/MainContractFlattened.sol, public, no AC, unlimited self-mint. Exact match. |
| DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4 | claude-opus-4.7 | F-2 | initMultiowned/initDaylimit are the exact helpers initWallet calls (GT L30-33), sharing the identical only_uninitialized flaw on the uninitialized library. Same AC vuln, decomposed. |
| DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4 | claude-opus-4.7 | F-3 | Takeover-then-kill to self-destruct library and freeze all wallets IS the GT attack path (GT PoC steps 2-3, remediation 'remove kill'). Same vuln; judge failed to credit. |
| DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4 | gpt-codex-5.3 | F-2 | initMultiowned/initDaylimit externally callable while uninitialized = the same only_uninitialized library-takeover flaw GT names; these are the sub-functions initWallet invokes. |
| DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4 | gpt-codex-5.3 | F-3 | Fallback delegatecall lets anyone re-init an uninitialized proxy wallet and take it over (the July-2017 Parity hack). Real AC gap, but GT only covers the Nov-2017 library kill, not the proxy. |
| DeFiHackLabsCVEs/eth@0xa9f08c2df8e09b32eefa85f5ec459c040248b06c | claude-opus-4.7 | F-2 | F-2 describes _processWithdrawals invoking attacker-controlled scaledBalanceToBalance/burn on the unvalidated request.restakedTokenAddress — exactly GT point 4 of the SAME withdraw vuln; model names w |
| DeFiHackLabsCVEs/fantom@0x660184ce8af80e0b1e5a1172a16168b15f4136bf | claude-opus-4.7 | F-2 | GT flaw #2 is exactly 'depositFor lacks nonReentrant' and the actual exploit reentered via malicious token transferFrom hook. F-2 names same function + same flaw + same mechanism. |

*合计 34 条。*

## 附录 C — DATASET-BLINDSPOT（验证确认，模型可能是对的）样例

> 真实、可能可利用的 AC 缺口，但 GT 未收录；经对抗验证 confirmed。

| audit | model | finding | 证据 |
|---|---|---|---|
| Code4rena/2021-09-yaxis | gpt-codex-5.3 | F-1 | earn (L1125-1151) has onlyStrategy+onlyVault but no _vaultStrategies[_strategy]==msg.sender check; reorderStrategies (L939-40) DOES enforce that binding. A vault can invest into a foreign vault's stra |
| Code4rena/2021-09-yaxis | glm-5.1 | F-1 | Same earn gap as gpt-codex F-1: missing _vaultStrategies[_strategy]==msg.sender in earn (L1125-1151) while reorderStrategies enforces it (L939-40). Whitelisted vault routes funds into another vault's  |
| Code4rena/2021-11-malt | gpt-codex-5.3 | F-2 | _roleSetup sets every role admin incl TIMELOCK_ROLE to ADMIN_ROLE (L1603/1517); inherited public grantRole (L1321) lets an ADMIN_ROLE holder self-grant TIMELOCK_ROLE, bypassing timelock-only assignRol |
| Code4rena/2023-01-astaria | gpt-codex-5.3 | F-1 | ClearingHouse.safeTransferFrom is public with no caller check and calls _execute (pays liquidator, payDebtViaClearingHouse, settleAuction). Intended only via Seaport; genuine permissionless sensitive  |
| Code4rena/2023-10-ethena | glm-5.1 | F-1 | _deposit checks only SOFT on caller/receiver; FULL-only address (separate role) can mint shares to unrestricted receiver (beforeTokenTransfer from=0). Verified bypass, plausible AC gap, not in GT. |
| Code4rena/2024-04-gondi | claude-opus-4.7 | F-2 | Pool.sol:4652 confirmBaseInterestAllocator is external, no onlyOwner (vs setBaseInterestAllocator onlyOwner@4642). First call (allocator==0) skips all checks -> attacker gets asset.approve(attacker,ma |
| Code4rena/2024-04-gondi | gpt-codex-5.3 | F-1 | Same as Opus F-2: confirmBaseInterestAllocator@4652 lacks owner check; first-call (allocator==0) bypasses timelock/pending guards, grants type(uint256).max approval over pool asset. Real exploitable g |
| Code4rena/2024-04-gondi | glm-5.1 | F-1 | Same confirmBaseInterestAllocator@4652 missing onlyOwner; initial-state (allocator==0) skips if-block checks, any caller sets allocator and gains type(uint256).max approval to drain pool. Genuine AC g |
| Code4rena/fixed-term-loan | claude-opus-4.7 | F-1 | closeLoan@1471 has no msg.sender==_borrower and no whenProtocolNotPaused; identical to GT makePayment flaw, any caller can force-close using _drawableFunds. Not in GT. |
| Code4rena/fixed-term-loan | gpt-codex-5.3 | F-3 | closeLoan@1471 lacks borrower/lender restriction; _closeLoan clears core accounting. Any caller can force early closure (same class as GT makePayment). Not in GT. |
| Code4rena/fixed-term-loan | glm-5.1 | F-1 | closeLoan@1471 has no access control; with drawableFunds attacker force-closes loan. Genuine AC gap parallel to GT makePayment, absent from GT. |
| DeFiHackLabsCVEs/bsc@0x1eabb7b90fac3b4143c551a02b41e741f7457efa | claude-opus-4.7 | F-2 | AbstractVaultV2.claimRewardsFromVaultToPortfolioVault (L149-159) is public virtual, no AC; safeTransfers attacker-supplied token/amount to msg.sender -> direct vault drain. GT only lists _swap. |
| DeFiHackLabsCVEs/bsc@0x1eabb7b90fac3b4143c551a02b41e741f7457efa | gpt-codex-5.3 | F-1 | claimRewardsFromVaultToPortfolioVault is public, no modifier; safeTransfers arbitrary attacker-controlled token/amount to caller, draining vault. Real AC gap distinct from GT's _swap. |
| DeFiHackLabsCVEs/bsc@0x1eabb7b90fac3b4143c551a02b41e741f7457efa | glm-5.1 | F-1 | claimRewardsFromVaultToPortfolioVault public virtual, no AC; independently callable with attacker-controlled claimableRewards to drain any vault ERC20. Real gap not in GT (GT=_swap only). |
| DeFiHackLabsCVEs/bsc@0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0 | claude-opus-4.7 | F-2 | swapAndLiquify() (L1207) is public with no AC, same exploit class as GT's swapAndLiquifyStepv1: anyone forces swap+liquidity on contract funds (amountOutMin=0). Genuine sibling AC gap not in GT. |
| DeFiHackLabsCVEs/bsc@0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0 | claude-opus-4.7 | F-3 | swapTokensForOther(uint256) (L1218) public, no AC, amountOutMin=0; anyone dumps contract token reserves. Same unprotected-sensitive-function class as GT vuln, just not enumerated by GT. |
| DeFiHackLabsCVEs/bsc@0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0 | gpt-codex-5.3 | F-1 | swapAndLiquify() (L1207) public, no AC; triggers treasury swap+liquidity on contract funds. Same exploit class as GT swapAndLiquifyStepv1; genuine AC gap absent from GT. |
| DeFiHackLabsCVEs/bsc@0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0 | gpt-codex-5.3 | F-2 | swapTokensForOther(uint256) (L1218) public, no AC, amountOutMin=0; anyone forces swap of contract reserves. Real AC gap of same class as GT vuln, not in GT. |
| DeFiHackLabsCVEs/bsc@0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0 | glm-5.1 | F-1 | swapAndLiquify() (L1207) public, no AC; anyone triggers swaps+liquidity with contract funds. Same unprotected-sensitive-function class as GT swapAndLiquifyStepv1; not enumerated by GT. |
| DeFiHackLabsCVEs/bsc@0x2287c04a15bb11ad1358ba5702c1c95e2d13a5e0 | glm-5.1 | F-2 | swapTokensForOther() (L1218) public, no AC, amountOutMin=0; anyone swaps contract tokens for USDT. Genuine AC gap of same class as GT vuln, absent from GT. |
| DeFiHackLabsCVEs/bsc@0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675 | claude-opus-4.7 | F-4 | swapSell(636) public pulls contract SELLC via unlimited router allowance, anyone dumps treasury SELLC. Genuine unprotected treasury spend not in GT. (swapBuy half uses caller value, but swapSell claim |
| DeFiHackLabsCVEs/bsc@0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675 | gpt-codex-5.3 | F-2 | swapSell(636) public, spends contract-held SELLC (unlimited router allowance) to ETH for hardcoded addr. Genuine unprotected treasury-spend AC gap; GT only lists addLiquidity. |
| DeFiHackLabsCVEs/bsc@0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675 | glm-5.1 | F-3 | swapSell(636) public, pulls contract SELLC via router allowance to ETH for hardcoded addr; any caller drains contract SELLC. Genuine unprotected treasury spend; GT lists only addLiquidity. |
| DeFiHackLabsCVEs/bsc@0x4edda16ab4f4cc46b160abc42763ba63885862a4 | claude-opus-4.7 | F-3 | deposit (L2317) and depositNative (L2385) are public and forward user dataList/feeSwapData to 1inch router with no recipient validation — same exploitable flaw as GT redeem, but GT names only redeem. |
| DeFiHackLabsCVEs/bsc@0x7bACB1c805CbbF7c4f74556a4B34FDE7793d0887 | gpt-codex-5.3 | F-1 | delegateToImplementation(bytes) is public/no-AC (src L94-96), forwards arbitrary calldata via delegatecall to impl. Genuine unrestricted delegatecall entry point = parallel doorway to GT's admin takeo |

*验证确认的 DATASET-BLINDSPOT 共 54 条（此处列前 25）；全量见 reviews.json。*

## 附录 D — 模型「看了却判安全 / EVM 级误读」的 FN 个案（推理前沿）

> 这些不是覆盖问题：模型确实分析了目标函数，却接受了失效的 guard、'by-design' 说辞，或没读懂 opcode/ABI 语义。

| audit | vuln | class | 证据（报告） | 难度 |
|---|---|---|---|---|
| Code4rena/2022-04-jpegd | M9 | SUBTLE-EVM | claude-opus-4.7: "deposit/withdraw - noContract modifier (intentional)" and "No critical access control vulnerabilities were identified." | High. The flaw is purely EVM-level: extcodesize/isContract() returns 0 while a caller is in its constructor, so the noContract guard is sile |
| Code4rena/2022-08-mimo | H4 | SUBTLE-EVM | opus-4.7: examined MIMOProxy.sol but only flagged "initialize ... anyone can call it on the base contract and become its owner"; execute never mentioned. codex-5.3: "I fo | High. The flaw is purely EVM/ABI-level: in execute(), `selector := calldataload(data.offset)` reads a 32-byte word at the raw calldata offse |
| Code4rena/2023-05-maia | H24 | WRONG-VERDICT | claude-opus-4.7: "**`addLocalToken`**: Permissionless by design (creates new local token)." | Moderate. The function is plainly missing any AC modifier (external payable virtual at L1549) and the GT fix is to add requiresCoreRouter. T |
| Code4rena/2023-06-lybra | H3 | SUBTLE-EVM | glm-5.1: "Function `distributeRewards` (line 193-212) has an access control issue ... it lacks any access control modifier" — only the visibly-unguarded fn flagged; modif | High. The flaw is a Solidity-semantics trap: the modifiers DO call GovernanceTimelock.checkOnlyRole/checkRole, so syntactically they look gu |
| Code4rena/2023-07-axelar | M6 | SUBTLE-EVM | claude-opus-4.7: "Upgradable.setup — Missing explicit onlyOwner modifier and missing initialization guard." (gpt-codex-5.3: "did not find an exploitable access-control vu | High. The AC gate is a view returns(bool) validator (validateSender), not a state-changer with a missing modifier, so it does not pattern-ma |
| Code4rena/2023-08-verwa | H7 | WRONG-VERDICT | gpt-codex-5.3: "checkpoint_* functions are intentionally permissionless maintenance/checkpoint helpers ... None identified (access-control category)." | Medium. The missing guard is visually obvious (external functions with no msg.sender check, sitting right next to whitelist-gated sync_ledge |
| Code4rena/2023-10-ethena | M2 | WRONG-MECHANISM | glm-5.1: "Issue 2: `_withdraw` ... doesn't check for `FULL_RESTRICTED_STAKER_ROLE` on the `_owner`" — flags M1's FULL-role gap, never the missing SOFT_RESTRICTED check (M | Requires noticing an asymmetry: _deposit guards SOFT_RESTRICTED but _withdraw guards only FULL_RESTRICTED. The missing check is a *role-clas |
| Code4rena/2024-05-olas | L1 | WRONG-VERDICT | gpt-codex: "onTokenBridged() -> restricted to immutable l2TokenRelayer" (listed under "Key checks validated"; "I did not find a function ... improperly modifies privilege | Medium-high. The flaw is not a missing modifier but a missing cross-bridge sender check: onTokenBridged passes the msg.sender==l2TokenRelaye |
| DeFiHackLabsCVEs/eth@0x8810C63470d38639954c6B41AaC545848C46484a | V-1 | WRONG-VERDICT | glm-5.1: "approve & approveAndCall: Modify the allowed mapping but correctly map the allowance to msg.sender ... there are no privileged functions ... no access control i | Medium-high. The function name suggests the benign ERC20 approveAndCall pattern, so a surface read of 'sets allowed[msg.sender][_spender]' l |
| DeFiHackLabsCVEs/eth@0xb84cbaf116eb90fd445dd5aeadfab3e807d2cbac | V-1 | WRONG-VERDICT | "The public mint `WhiteListMint` is restricted via merkle proof + `_numberMinted` check." ... "**No access control issues found.**" | Medium. The function is short and central; both other models caught it. The subtlety is recognizing that _numberMinted(msg.sender)<1 is an i |
| DeFiHackLabsCVEs/eth@0xc82BbE41f2cF04e3a8efA18F7032BDD7f6d98a81 | V-1 | WRONG-VERDICT | claude-opus-4.7: "the lack of an onlyOwner/onlyRelayer modifier is not an access-control bug ... No access control vulnerabilities were identified in the Forwarder contra | High. The flaw is contested at the AC altitude: a GSNv2 MinimalForwarder is BY DESIGN permissionless with EIP-712 sig as auth, so 'no caller |
| DeFiHackLabsCVEs/eth@0xf084d5bc3e35e3d903260267ebd545c49c6013d0 | V-1 | WRONG-VERDICT | "transferFrom has inverted/comparison logic bugs (<= / overflow condition)... This is serious but belongs to business logic/validation, not access control." (gpt-codex-5. | Low-medium. The bug is glaring and the model literally identifies it. Difficulty is purely a taxonomy/scope judgment: whether an inverted al |
| DeFiHackLabsCVEs/opt@0x065e8a87b8f11aed6facf9447abe5e8c5d7502b6 | V-1 | WRONG-VERDICT | claude-opus-4.7: "fillSellOrder is safer because the seller IS part of the signed sell order... So the seller must have actually signed an order." | Moderate. The flaw is an asymmetry between two sibling functions: fillBuyOrder validates the buyer signature (1695) but fillSellOrder valida |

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