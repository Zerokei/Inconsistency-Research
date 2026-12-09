# Restructure to experiment-first layout (A 方案)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 `scripts/` + `results/baseline/` + `docs/analysis/` 三处零散布局合并为：`src/`（共享库）+ `experiments/01-baseline/`（含 results、docs、manifest），为未来 sibling-oracle / prompt-tighten 等实验提供干净的并列空间。

**Architecture:** 三段式：(1) `src/` 包含可复用的 detection / eval / prompts / analysis 模块；(2) `experiments/<NN-name>/` 包含每个实验的 manifest、README、results、docs；(3) `docs/superpowers/` 保留通用 spec/plan。所有现有 CLI 入口默认指向 `experiments/01-baseline/results/...`，但接受 `--output-dir` / `--eval-dir` 覆盖。

**Tech Stack:** Python 3.12 + uv + pytest，无新依赖。

---

## Target layout

```
src/                              # 共享库（was scripts/）
├── __init__.py
├── detection/
│   ├── __init__.py
│   ├── runner.py                 ← scripts/run_detection.py
│   ├── input_builder.py          ← scripts/input_builder.py
│   └── batch.py                  ← scripts/batch_detect_eval.py
├── eval/
│   ├── __init__.py
│   ├── judge.py                  ← scripts/detect_eval.py
│   └── aggregate.py              ← scripts/aggregate_baseline.py
├── prompts/
│   ├── __init__.py               (re-exports DETECTION_PROMPT 等)
│   └── baseline_v1.py            ← scripts/prompts.py
└── analysis/
    ├── __init__.py
    ├── compute_stats.py
    ├── delta_labels.py
    ├── enrich_cards.py
    ├── fn_labels.py
    ├── fp_labels.py
    └── sample_failures.py

experiments/
└── 01-baseline/
    ├── manifest.json             (new)
    ├── README.md                 (new)
    ├── results/                  ← results/baseline/
    │   ├── raw/{Code4rena,DeFiHackLabsCVEs}/
    │   ├── eval/*.json + summary.{md,json}
    │   └── logs/
    └── docs/
        └── failure-analysis/     ← docs/analysis/
            ├── 2026-04-20-baseline-failure-analysis.md
            ├── 2026-04-20-baseline-failure-sampling.json
            ├── cards_enriched.json
            └── section1_stats.json

tests/                            # 不动结构，只改 import
docs/superpowers/                 # 不动
datasets/                         # 不动

# 删除（git mv 后空目录）
scripts/
results/baseline/
docs/analysis/
```

---

## Task 1: Move scripts/ → src/ package

**Goal:** 纯文件搬运 + import 改名，逻辑不变；跑现有 20 个 tests 验证不破。

**Files:**
- Create: `src/__init__.py`, `src/{detection,eval,prompts,analysis}/__init__.py`
- Move: 7 个 scripts/*.py + 6 个 scripts/analysis/*.py
- Modify: `pyproject.toml`（`pythonpath`），所有 `from scripts.X` import

### Step 1.1: 创建 src/ 骨架

- [ ] **Create empty `__init__.py` files:**

```bash
mkdir -p src/detection src/eval src/prompts src/analysis
touch src/__init__.py src/detection/__init__.py src/eval/__init__.py \
      src/prompts/__init__.py src/analysis/__init__.py
```

### Step 1.2: Move prompts.py (它是底层依赖，先搬)

- [ ] **Run:**

```bash
git mv scripts/prompts.py src/prompts/baseline_v1.py
```

- [ ] **Write `src/prompts/__init__.py`（重新导出以保证 import 兼容）:**

```python
"""Prompt library. Each experiment may add its own prompt module here."""
from src.prompts.baseline_v1 import (
    DETECTION_PROMPT,
    LENIENT_JUDGE_PROMPT,
    STRICT_JUDGE_PROMPT,
    FILE_MARKER_TEMPLATE,
    PROJECT_HEADER_TEMPLATE,
)

__all__ = [
    "DETECTION_PROMPT",
    "LENIENT_JUDGE_PROMPT",
    "STRICT_JUDGE_PROMPT",
    "FILE_MARKER_TEMPLATE",
    "PROJECT_HEADER_TEMPLATE",
]
```

### Step 1.3: Move detection-layer scripts

- [ ] **Run:**

```bash
git mv scripts/input_builder.py     src/detection/input_builder.py
git mv scripts/run_detection.py     src/detection/runner.py
git mv scripts/batch_detect_eval.py src/detection/batch.py
```

### Step 1.4: Move eval-layer scripts

- [ ] **Run:**

```bash
git mv scripts/detect_eval.py        src/eval/judge.py
git mv scripts/aggregate_baseline.py src/eval/aggregate.py
```

### Step 1.5: Move analysis/ subdir (currently untracked — stage first)

- [ ] **Run:**

```bash
git add scripts/analysis/
git mv scripts/analysis/compute_stats.py    src/analysis/compute_stats.py
git mv scripts/analysis/delta_labels.py     src/analysis/delta_labels.py
git mv scripts/analysis/enrich_cards.py     src/analysis/enrich_cards.py
git mv scripts/analysis/fn_labels.py        src/analysis/fn_labels.py
git mv scripts/analysis/fp_labels.py        src/analysis/fp_labels.py
git mv scripts/analysis/sample_failures.py  src/analysis/sample_failures.py
rm -rf scripts/analysis/__pycache__
rmdir scripts/analysis 2>/dev/null || true
```

### Step 1.6: Delete empty scripts/ dir

- [ ] **Run:**

```bash
git rm scripts/__init__.py
rm -rf scripts/__pycache__ scripts/.pytest_cache 2>/dev/null
rmdir scripts
```

### Step 1.7: Rewrite imports across the codebase

8 import sites reference `scripts.X` (planning-time grep). Update in-place with sed:

- [ ] **Run:**

```bash
find src/ tests/ -name "*.py" -type f -exec \
  sed -i '' -e 's|from scripts\.prompts |from src.prompts |g' \
           -e 's|from scripts\.input_builder |from src.detection.input_builder |g' \
           -e 's|from scripts\.run_detection |from src.detection.runner |g' \
           -e 's|from scripts\.batch_detect_eval |from src.detection.batch |g' \
           -e 's|from scripts\.detect_eval |from src.eval.judge |g' \
           -e 's|from scripts\.aggregate_baseline |from src.eval.aggregate |g' \
           {} +
```

- [ ] **Also rewrite `sys.path` shenanigans / docstring references inside src/:**

```bash
grep -rn "scripts\." src/ tests/ | grep -v __pycache__
```

Inspect each hit. For docstring mentions, replace `scripts.X` with `src.<layer>.X`. For `sys.path.insert` / project-root injection in `run_detection.py` / `batch_detect_eval.py` / `detect_eval.py`, the existing logic that adds project root is still correct — leave it as-is (it adds `.` to sys.path, which now resolves `src.X`). Only the comments need to mention `src` not `scripts`.

- [ ] **Verify nothing leftover:**

```bash
grep -rn "^from scripts\.\|^import scripts" src/ tests/ | grep -v __pycache__
```

Expected: empty output.

### Step 1.8: Update pyproject.toml (if needed)

- [ ] **Check pythonpath:**

```bash
grep pythonpath pyproject.toml
```

Expected: `pythonpath = ["."]`. If missing, add under `[tool.pytest.ini_options]`. The package layout works because `.` is on path and `src/` is a package (has `__init__.py`).

### Step 1.9: Run tests to verify nothing broke

- [ ] **Run:**

```bash
uv run pytest -q
```

Expected: `20 passed`.

### Step 1.10: Verify CLI entrypoints still execute

- [ ] **Run smoke checks:**

```bash
uv run python -m src.detection.runner --help
uv run python -m src.eval.judge --help
uv run python -m src.eval.aggregate --help
uv run python -m src.detection.batch --help
```

Each should print usage info, not crash. If a script uses `if __name__ == "__main__"` it should work; if not, add it.

### Step 1.11: Commit Task 1

- [ ] **Run:**

```bash
git add -A
git commit -m "$(cat <<'EOF'
Move scripts/ to src/ package (experiment-first layout, step 1/4)

Splits the flat scripts/ directory into a layered src/ package:
- src/detection/  (runner, input_builder, batch)
- src/eval/       (judge, aggregate)
- src/prompts/    (baseline_v1; __init__ re-exports for back-compat)
- src/analysis/   (failure-analysis utilities)

All import sites in src/ and tests/ were rewritten with sed; pytest
still passes (20/20). This is pure file motion + import rename — no
behavioral changes. Hard-coded result/doc paths are addressed in
step 2/4.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"
```

---

## Task 2: Move results/baseline/ + docs/analysis/ → experiments/01-baseline/

**Goal:** 把 baseline 实验的产物全部归到 `experiments/01-baseline/` 下；更新代码里的默认路径常量。

**Files:**
- Move: `results/baseline/*` → `experiments/01-baseline/results/*`
- Move: `docs/analysis/*` → `experiments/01-baseline/docs/failure-analysis/*`
- Modify: hard-coded path strings in `src/detection/runner.py`, `src/detection/batch.py`, `src/eval/aggregate.py`, `src/analysis/*.py`

### Step 2.1: Create experiments/ skeleton

- [ ] **Run:**

```bash
mkdir -p experiments/01-baseline/results experiments/01-baseline/docs
```

### Step 2.2: Move results/baseline/ contents

- [ ] **Run:**

```bash
git mv results/baseline/raw  experiments/01-baseline/results/raw
git mv results/baseline/eval experiments/01-baseline/results/eval
git mv results/baseline/logs experiments/01-baseline/results/logs
rmdir results/baseline 2>/dev/null
rmdir results 2>/dev/null
```

### Step 2.3: Move docs/analysis/ contents (untracked — stage first)

- [ ] **Run:**

```bash
git add docs/analysis/
git mv docs/analysis experiments/01-baseline/docs/failure-analysis
```

### Step 2.4: Update hard-coded paths in src/

| File | What changes |
|---|---|
| `src/detection/runner.py` | docstring path lines + `Path("results/baseline/raw")` constant |
| `src/eval/aggregate.py` | docstring + `EVAL_DIR_DEFAULT = Path("results/baseline/eval")` |
| `src/detection/batch.py` | docstring CLI examples + `--help` for `--result-root` |
| `src/analysis/sample_failures.py` | docstring + `f"results/baseline/raw/{audit_id}/..."` template |
| `src/analysis/enrich_cards.py` | docstring |
| `src/analysis/compute_stats.py` | docstring + path constants |
| `src/analysis/fn_labels.py` | docstring |
| `src/analysis/fp_labels.py` | docstring |

- [ ] **Run bulk sed:**

```bash
find src/ -name "*.py" -type f -exec \
  sed -i '' -e 's|results/baseline/|experiments/01-baseline/results/|g' \
           -e 's|docs/analysis/|experiments/01-baseline/docs/failure-analysis/|g' \
           {} +
```

- [ ] **Verify nothing leftover:**

```bash
grep -rn "results/baseline\|docs/analysis" src/ | grep -v __pycache__
```

Expected: empty output.

### Step 2.5: Run tests + smoke entrypoints

- [ ] **Run pytest:**

```bash
uv run pytest -q
```

Expected: `20 passed`.

- [ ] **Re-run aggregate against new path and verify summary.md byte-equal:**

```bash
cp experiments/01-baseline/results/eval/summary.md /tmp/summary-before.md
uv run python -m src.eval.aggregate
diff experiments/01-baseline/results/eval/summary.md /tmp/summary-before.md
```

Expected: empty diff.

### Step 2.6: Commit Task 2

- [ ] **Run:**

```bash
git add -A
git commit -m "$(cat <<'EOF'
Move baseline artifacts to experiments/01-baseline/ (step 2/4)

- results/baseline/{raw,eval,logs}  -> experiments/01-baseline/results/
- docs/analysis/                    -> experiments/01-baseline/docs/failure-analysis/
- Updated hard-coded path defaults in src/detection/, src/eval/,
  src/analysis/ to point at the new locations.

aggregate re-run reproduces summary.md byte-for-byte; pytest 20/20.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"
```

---

## Task 3: Add experiments/01-baseline/manifest.json + README.md

**Goal:** 给 baseline 一个自描述清单 + 实验报告，作为未来所有实验的模板。

**Files:**
- Create: `experiments/01-baseline/manifest.json`
- Create: `experiments/01-baseline/README.md`

### Step 3.1: Write manifest.json

- [ ] **Create `experiments/01-baseline/manifest.json`:**

```json
{
  "id": "01-baseline",
  "name": "Baseline AC detection — 130 audits × 2 models × 2 rubrics",
  "status": "complete",
  "started": "2026-04-18",
  "completed": "2026-04-18",
  "last_revised": "2026-05-13",
  "datasets": [
    {"name": "Code4rena", "audits": 53, "gt_vulns": 82},
    {"name": "DeFiHackLabsCVEs", "audits": 77, "gt_vulns": 77}
  ],
  "models": [
    {"label": "claude-opus-4.7", "model_id": "anthropic/claude-opus-4-7", "temperature": 0, "max_tokens": 16384, "thinking": false},
    {"label": "gpt-codex-5.3", "model_id": "openai/gpt-codex-5-3", "temperature": 0, "max_tokens": 16384, "thinking": false}
  ],
  "judge": {
    "model": "openai/gpt-5.4",
    "rubrics": ["lenient", "strict"]
  },
  "prompts": {
    "detection": "src/prompts/baseline_v1.py::DETECTION_PROMPT",
    "lenient_judge": "src/prompts/baseline_v1.py::LENIENT_JUDGE_PROMPT",
    "strict_judge": "src/prompts/baseline_v1.py::STRICT_JUDGE_PROMPT"
  },
  "input_strategy": "per-project full source bundle (fallback per-file on context overflow)",
  "concurrency": 8,
  "entrypoints": {
    "run_detection": "uv run python -m src.detection.runner --dataset {Code4rena|DeFiHackLabsCVEs} --model-id <id> --model-label <label>",
    "run_eval": "uv run python -m src.detection.batch --result-root experiments/01-baseline/results/raw --output-root experiments/01-baseline/results/eval --rubric {lenient|strict}",
    "aggregate": "uv run python -m src.eval.aggregate"
  },
  "results_paths": {
    "raw_dir": "results/raw/",
    "eval_dir": "results/eval/",
    "summary_md": "results/eval/summary.md",
    "summary_json": "results/eval/summary.json"
  },
  "headline_metrics": {
    "claude-opus-4.7_lenient": {"recall_micro": 0.6918, "precision_micro": 0.3838, "recall_num_den": "110/159", "precision_num_den": "114/297"},
    "claude-opus-4.7_strict":  {"recall_micro": 0.6101, "precision_micro": 0.3588, "recall_num_den": "97/159",  "precision_num_den": "108/301"},
    "gpt-codex-5.3_lenient":   {"recall_micro": 0.6604, "precision_micro": 0.4689, "recall_num_den": "105/159", "precision_num_den": "113/241"},
    "gpt-codex-5.3_strict":    {"recall_micro": 0.6164, "precision_micro": 0.4274, "recall_num_den": "98/159",  "precision_num_den": "103/241"}
  },
  "notes": [
    "DC initially had 94 projects; 17 lacked source_code/ subdirs and were dropped at 2026-05-13 (commit 2aa77a3). Snapshot at git tag archive/inherited-acttoolbench-snapshot.",
    "judge_model is OpenRouter's openai/gpt-5.4 endpoint."
  ]
}
```

### Step 3.2: Write README.md

- [ ] **Create `experiments/01-baseline/README.md`:**

```markdown
# Experiment 01 — Baseline AC detection

**Status:** complete · **Last revised:** 2026-05-13 · **See:** [manifest.json](manifest.json)

## What this measured

Zero-shot access-control vulnerability detection on 130 audits (53 Code4rena + 77 DeFiHackLabsCVEs), using two frontier models (Claude Opus 4.7, GPT Codex 5.3) with no Slither-pruned input, no inheritance graph, no PoC. Each (audit × model) output is judged by GPT 5.4 against the ground-truth vulnerability list under two rubrics:
- **lenient** — function name + AC-class match
- **strict** — function name + matching mechanism

## Headline numbers (micro)

| Cell | Recall | Precision |
|---|---|---|
| Claude × lenient | 69.18% (110/159) | 38.38% (114/297) |
| Claude × strict  | 61.01% (97/159)  | 35.88% (108/301) |
| Codex  × lenient | 66.04% (105/159) | 46.89% (113/241) |
| Codex  × strict  | 61.64% (98/159)  | 42.74% (103/241) |

Per-dataset breakdown: see [results/eval/summary.md](results/eval/summary.md).

## How to reproduce

```bash
# 1. Run detection per (dataset × model) — uses OpenRouter (OPENAI_API_KEY)
uv run python -m src.detection.runner --dataset Code4rena       --model-id anthropic/claude-opus-4-7 --model-label claude-opus-4.7
uv run python -m src.detection.runner --dataset DeFiHackLabsCVEs --model-id anthropic/claude-opus-4-7 --model-label claude-opus-4.7
# (same for gpt-codex-5.3)

# 2. Judge each rubric
uv run python -m src.detection.batch --result-root experiments/01-baseline/results/raw \
    --output-root experiments/01-baseline/results/eval --rubric lenient
uv run python -m src.detection.batch --result-root experiments/01-baseline/results/raw \
    --output-root experiments/01-baseline/results/eval --rubric strict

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
```

### Step 3.3: Commit Task 3

- [ ] **Run:**

```bash
git add experiments/01-baseline/manifest.json experiments/01-baseline/README.md
git commit -m "$(cat <<'EOF'
Add baseline experiment manifest + README (step 3/4)

manifest.json captures the experiment's models, prompts, rubrics,
entrypoints, and headline metrics — meant as a template for future
experiments under experiments/NN-name/.

README.md is the human-facing report: what was measured, headline
numbers, reproduction commands, pointer to failure analysis.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"
```

---

## Task 4: Update top-level docs (CLAUDE.md, README.md, superpowers specs)

**Goal:** 把根目录文档对齐到新布局；给"如何加新实验"留一段指引。

**Files:**
- Modify: `CLAUDE.md`, `README.md`
- Modify: `docs/superpowers/specs/2026-04-18-ac-baseline-experiment-design.md`, `docs/superpowers/specs/2026-04-18-ac-baseline-runbook.md`, `docs/superpowers/plans/2026-04-18-ac-baseline-experiment.md`

### Step 4.1: Update CLAUDE.md

- [ ] **Replace `CLAUDE.md` with:**

```markdown
When you want to run python code, you must use the `uv run` command to execute it.

## Repository layout

- `src/` — shared library: detection (runner / input_builder / batch), eval (judge / aggregate), prompts (versioned), analysis (failure-mode utilities)
- `experiments/<NN-name>/` — one directory per experiment; each contains `manifest.json`, `README.md`, `results/`, and optionally `docs/`
- `datasets/` — frozen input corpora (Code4rena, DeFiHackLabsCVEs)
- `tests/` — pytest suite for shared `src/` library
- `docs/superpowers/` — specs and plans that span multiple experiments

## Adding a new experiment

1. Pick the next number: `experiments/02-<short-slug>/`
2. Copy `experiments/01-baseline/manifest.json` as a starting template; edit fields
3. If the experiment needs a new prompt: add `src/prompts/<exp_slug>_v1.py` and re-export from `src/prompts/__init__.py`
4. Run pipeline with `--output-root experiments/02-<slug>/results/...` overrides
5. Commit the manifest + README alongside the results so the experiment is self-describing
```

### Step 4.2: Update top-level README.md path references

- [ ] **Bulk replace:**

```bash
sed -i '' -e 's|results/baseline/|experiments/01-baseline/results/|g' \
         -e 's|docs/analysis/|experiments/01-baseline/docs/failure-analysis/|g' README.md
```

- [ ] **Hand-fix script path references** (these need module-style names, not path-style):

```bash
grep -n "scripts/" README.md
```

For each hit, replace `scripts/<name>.py` with `src.<layer>.<module>` (use the import table from Task 1). Read README.md first to choose between path style (`src/eval/aggregate.py`) and module style (`src.eval.aggregate`) based on context.

### Step 4.3: Update superpowers specs/plans path references

- [ ] **Bulk replace data paths:**

```bash
find docs/superpowers/ -name "*.md" -type f -exec \
  sed -i '' -e 's|results/baseline/|experiments/01-baseline/results/|g' \
           -e 's|docs/analysis/|experiments/01-baseline/docs/failure-analysis/|g' \
           {} +
```

- [ ] **Script references — read each file and update by hand:**

```bash
grep -rln "scripts/" docs/superpowers/
```

For each file: replace path-style `scripts/<x>.py` and module-style `scripts.<x>` references. Use this mapping:

| Old | New (path) | New (module) |
|---|---|---|
| `scripts/run_detection.py` | `src/detection/runner.py` | `src.detection.runner` |
| `scripts/batch_detect_eval.py` | `src/detection/batch.py` | `src.detection.batch` |
| `scripts/detect_eval.py` | `src/eval/judge.py` | `src.eval.judge` |
| `scripts/aggregate_baseline.py` | `src/eval/aggregate.py` | `src.eval.aggregate` |
| `scripts/input_builder.py` | `src/detection/input_builder.py` | `src.detection.input_builder` |
| `scripts/prompts.py` | `src/prompts/baseline_v1.py` (or `src/prompts/__init__.py` re-export) | `src.prompts` |

### Step 4.4: Final sanity check

- [ ] **Verify no stale references:**

```bash
grep -rn "scripts/[a-z]\|results/baseline\|docs/analysis" docs/superpowers/ README.md CLAUDE.md 2>&1 | grep -v __pycache__
```

Expected: empty output, or only intentional references (e.g. historical commits in failure-analysis appendix).

- [ ] **Run full test suite + aggregate one more time:**

```bash
uv run pytest -q && uv run python -m src.eval.aggregate 2>&1 | tail -8
```

Expected: `20 passed` + identical summary table.

### Step 4.5: Commit Task 4

- [ ] **Run:**

```bash
git add -A
git commit -m "$(cat <<'EOF'
Refresh CLAUDE.md / README.md / specs for new layout (step 4/4)

- CLAUDE.md now documents the src/ + experiments/ layout and the
  procedure for adding the next experiment.
- README.md and docs/superpowers/{specs,plans}/*.md got path rewrites:
  results/baseline/ -> experiments/01-baseline/results/,
  docs/analysis/   -> experiments/01-baseline/docs/failure-analysis/,
  scripts/<x>.py   -> src/<layer>/<x>.py (module form: src.<layer>.<x>).

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"
```

---

## Done criteria

After all 4 tasks committed:
- `scripts/`, `results/baseline/`, `docs/analysis/` no longer exist
- `src/`, `experiments/01-baseline/` exist with the layout shown at top
- `uv run pytest -q` → 20 passed
- `uv run python -m src.eval.aggregate` → byte-identical summary.md
- New experiment can be added by copying `experiments/01-baseline/manifest.json`, editing fields, and pointing pipeline at the new `results/` dir
