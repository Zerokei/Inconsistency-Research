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