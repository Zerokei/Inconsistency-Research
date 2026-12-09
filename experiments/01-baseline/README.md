# Experiment 01 — Baseline AC detection

**Status:** complete · **Last revised:** 2026-05-14 · **See:** [manifest.json](manifest.json)

## What this measured

Zero-shot access-control vulnerability detection on 130 audits (53 Code4rena + 77 DeFiHackLabsCVEs), using three frontier models (Claude Opus 4.7, GPT Codex 5.3, GLM-5.1) with no Slither-pruned input, no inheritance graph, no PoC. Each (audit × model) output is judged by GPT 5.4 against the ground-truth vulnerability list under two rubrics:

- **lenient** — function name + AC-class match
- **strict** — function name + matching mechanism

## Headline numbers (micro)

| Cell | Recall | Precision |
|---|---|---|
| Claude × lenient | 69.18% (110/159) | 38.38% (114/297) |
| Claude × strict  | 61.01% (97/159)  | 35.88% (108/301) |
| Codex  × lenient | 66.04% (105/159) | 46.89% (113/241) |
| Codex  × strict  | 61.64% (98/159)  | 42.74% (103/241) |
| GLM    × lenient | 57.86% (92/159)  | 49.21% (94/191)  |
| GLM    × strict  | 52.83% (84/159)  | 45.55% (87/191)  |

Per-dataset breakdown: see [results/eval/summary.md](results/eval/summary.md).

**GLM-5.1 observations:** Recall is ~10pp below Claude/Codex but precision is ~10pp above Claude and on par with Codex — GLM reports fewer but more reliable findings. 14/130 audits failed to produce any output (3 context-overflow at the 202K-token OpenRouter endpoint cap + 11 `finish_reason=length` where GLM exhausted `max_tokens=16384` on internal reasoning before emitting content); these count as full FN. With the same `max_tokens` budget as Claude/Codex this is part of GLM's real-world cost.

## Cross-model comparison (2026-05-14)

### Style snapshot (lenient)

| Model | Recall | Precision | F1 | Findings/audit | Notes |
|---|---|---|---|---|---|
| Claude Opus 4.7 | **69.18%** | 38.38% | 0.49 | 2.29 | Reports the most, ~60% of findings are noise |
| GPT Codex 5.3 | 66.04% | 46.89% | **0.55** | 1.85 | Balanced — best F1 |
| GLM-5.1 | 57.86% | **49.21%** | 0.53 | 1.47 | Reports the least, most reliable per-finding |

- **Recall king:** Claude (catches the most GT vulns)
- **Precision king:** GLM (each finding most likely to be a real bug)
- **Overall F1 king:** Codex
- **Total raw findings:** Claude 297 > Codex 241 > GLM 191 — Claude is the "report-everything" model; GLM is the "be sure first" model.

### Per-dataset split

**Code4rena (53 audits / 82 GT — small AC needles in large multi-contract repos)**

| Model × rubric | Recall | Precision |
|---|---|---|
| Claude × L | **51.22%** (42/82) | 34.13% (43/126) |
| Codex × L | 47.56% (39/82) | 39.64% (44/111) |
| GLM × L | 35.37% (29/82) | **41.10%** (30/73) |
| Claude × S | 42.68% (35/82) | 30.23% (39/129) |
| Codex × S | **43.90%** (36/82) | 36.94% (41/111) |
| GLM × S | 32.93% (27/82) | **38.36%** (28/73) |

GLM lags ~15pp on C4 recall because 11/14 of its completion failures land here (large bundled source pushes input over 200K tokens or exhausts the reasoning budget).

**DeFiHackLabsCVEs (77 audits / 77 GT — one obvious AC root-cause per project)**

| Model × rubric | Recall | Precision |
|---|---|---|
| Claude × L | **88.31%** (68/77) | 41.52% (71/171) |
| Codex × L | 85.71% (66/77) | 53.08% (69/130) |
| GLM × L | 81.82% (63/77) | **54.24%** (64/118) |
| Claude × S | **80.52%** (62/77) | 40.12% (69/172) |
| Codex × S | **80.52%** (62/77) | 47.69% (62/130) |
| GLM × S | 74.03% (57/77) | **50.00%** (59/118) |

DC is easy mode — recall converges to 80-88% across all three models. The interesting gap is precision: Codex/GLM produce ~70 fewer FPs than Claude on DC, reflecting Claude's tendency to over-classify generic risk patterns as AC issues (B-non-AC 35% in the failure analysis).

### Lenient → strict drop

| Model | ΔRecall (L→S) | ΔPrecision (L→S) |
|---|---|---|
| Claude | -8.17pp | -2.50pp |
| Codex | -4.40pp | -4.15pp |
| GLM | -5.03pp | -3.66pp |

Claude takes the biggest strict hit on recall — it finds the right function but describes the wrong mechanism more often (DIFF-ROOT dominates its lenient → strict delta cases).

### Fair-test estimate for GLM

If the 14 completion-failure audits are excluded (≈17 GT vulns), and GLM's recall on the other 116 audits is recomputed:

| GLM cell | OK-only Recall | vs Claude on same subset |
|---|---|---|
| lenient (92/142) | **64.8%** | ~5pp below Claude/Codex |
| strict (84/142) | **59.2%** | ~2pp below Claude/Codex |

So roughly half of GLM's headline recall gap is the completion problem rather than model competence. The fair-test view is reported here for context; the headline numbers above (counting the 14 failures as full FN) are the right number to cite when comparing models at equal `max_tokens` budgets, since input-length sensitivity is a real deployment cost.

### Practical takeaway

- **Bulk discovery / red-teaming → Claude**: cast the widest net, tolerate noise.
- **PR-grade audit feedback → Codex or GLM**: each finding is more likely real; reviewers don't drown in B-non-AC false alarms.
- **Cost-sensitive Chinese-domain deployment → GLM**: precision matches Codex, output volume is half, but expect ~10% audits to time out on large multi-contract repos at default budgets.

## How to reproduce

```bash
# 1. Run detection per (dataset × model) — uses OpenRouter (OPENROUTER_API_KEY)
uv run python -m src.detection.runner --dataset Code4rena       --model-id anthropic/claude-opus-4-7 --model-label claude-opus-4.7
uv run python -m src.detection.runner --dataset DeFiHackLabsCVEs --model-id anthropic/claude-opus-4-7 --model-label claude-opus-4.7
# (repeat for openai/gpt-codex-5-3 → label gpt-codex-5.3, and z-ai/glm-5.1 → label glm-5.1)

# 2. Judge each rubric per model
uv run python -m src.detection.batch --result-root experiments/01-baseline/results/raw \
    --dataset-root datasets --model-label <model-label> --rubric lenient \
    --output-json experiments/01-baseline/results/eval/<model-label>_lenient.json
# (same for --rubric strict)

# 3. Aggregate
uv run python -m src.eval.aggregate
```

## Failure analysis

A 157-card manual study of FN / FP / Delta failure modes lives under [docs/failure-analysis/](docs/failure-analysis/). Headline findings:

- C4 recall is gated by **B-sibling 39%** (论文核心靶) + A-attention 33%
- Claude precision is gated by **B-non-AC 35%** (concept confusion)
- Codex precision is gated by **A-init 30%** template + E-reasonable 55% (GT sparsity)

See [docs/failure-analysis/2026-04-20-baseline-failure-analysis.md](docs/failure-analysis/2026-04-20-baseline-failure-analysis.md) §5.2 for the seven improvement candidates that future experiments may target.

## Caveats

- DC originally had 94 projects; 17 lacked source code and were dropped 2026-05-13 (commit `2aa77a3`). Snapshot preserved at git tag `archive/inherited-acttoolbench-snapshot`.
- Judge is itself an LLM (GPT 5.4); 2/17 lenient→strict deltas are judge-art rather than model failures.
- The failure-analysis numbers above were computed against Claude + Codex only (pre-GLM). GLM-5.1's FP/FN distribution has not yet been manually classified.
- 2026-05-14: `src/detection/runner.py` now treats empty content (`finish_reason=length` with no text) as a retry-able error, and `src/eval/judge.py` now retries on `APIConnectionError` / `APITimeoutError`. These changes prevent silent data loss and proxy-blip crashes; they do not affect the Claude/Codex numbers above (those were re-aggregated and produce identical results).
