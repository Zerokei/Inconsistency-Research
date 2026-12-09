# AC Baseline — Runbook

**Spec:** `2026-04-18-ac-baseline-experiment-design.md`
**Plan:** `docs/superpowers/plans/2026-04-18-ac-baseline-experiment.md`

## Prereqs

- `OPENROUTER_API_KEY` set in `.env`.
- `uv sync` completed.

## Stage 1 — Smoke test (already covered in Task 7)

See plan Task 7.

## Stage 2 — Full detection run

Both models × both datasets. Run sequentially to bound cost exposure.

```bash
# Claude Opus 4.7 × Code4rena
uv run python src/detection/runner.py \
  --dataset Code4rena --model-label claude-opus-4.7 \
  --model-id anthropic/claude-opus-4.7 --concurrency 4

# Claude Opus 4.7 × DeFiHackLabsCVEs
uv run python src/detection/runner.py \
  --dataset DeFiHackLabsCVEs --model-label claude-opus-4.7 \
  --model-id anthropic/claude-opus-4.7 --concurrency 4

# GPT Codex 5.3 × Code4rena
uv run python src/detection/runner.py \
  --dataset Code4rena --model-label gpt-codex-5.3 \
  --model-id openai/gpt-5.3-codex --concurrency 4

# GPT Codex 5.3 × DeFiHackLabsCVEs
uv run python src/detection/runner.py \
  --dataset DeFiHackLabsCVEs --model-label gpt-codex-5.3 \
  --model-id openai/gpt-5.3-codex --concurrency 4
```

After each run, spot-check 5–10 outputs under `experiments/01-baseline/results/raw/<dataset>/*/` for refusals or empty outputs.

## Stage 3 — Full evaluation

2 models × 2 rubrics = 4 eval runs.

```bash
for model in claude-opus-4.7 gpt-codex-5.3; do
  for rubric in strict lenient; do
    uv run python src/detection/batch.py \
      --result-root experiments/01-baseline/results/raw \
      --dataset-root datasets \
      --model-label "$model" --rubric "$rubric" \
      --judge-model openai/gpt-5.4 \
      --output-json "experiments/01-baseline/results/eval/${model}_${rubric}.json"
  done
done
```

## Stage 4 — Aggregate

```bash
uv run python src/eval/aggregate.py
```

Read `experiments/01-baseline/results/eval/summary.md` for the Recall/Precision table.

## Rollback

Any stage can be re-run idempotently — outputs overwrite. To restart from scratch:

```bash
rm -rf results/baseline
```

Or to restore the pre-baseline inherited state:

```bash
git checkout archive/inherited-acttoolbench-snapshot
```
